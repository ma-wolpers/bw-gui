"""File operations: create folders, delete, move, copy.

Built on the ``_platform_ops`` primitives (``FILE_SERVICE_CONTRACT.md``, "Operations").
No operation overwrites silently: ``move`` and ``copy_file`` default to ``REFUSE``
and raise ``FileAlreadyExistsError``; ``REPLACE`` must be asked for.

Domain transactions (Korrektor's ``pdf_replacement`` with hash guards and undo) stay in
the apps and use these operations; ``files`` has no transaction abstraction.

GRENZE: ``move`` renames, so source and target must be on the same drive.
GRENZE: On POSIX, moving a folder with ``REFUSE`` checks the target before the rename
(``rename`` would replace an empty folder); the gap between check and rename is not
closed there. Windows refuses atomically.
"""

from __future__ import annotations

import errno
import os
import shutil
import stat
from pathlib import Path

from . import _cleanup, _platform_ops, _platform_share
from ._lock_retry import retry_while_locked
from .errors import to_file_service_error
from .write import OnExisting, ensure_parent, publish_temp, temp_name_for

__all__ = [
    "copy_file",
    "delete_empty_dir",
    "delete_file",
    "delete_tree",
    "ensure_dir",
    "move",
    "set_hidden",
    "set_readonly",
]


def ensure_dir(path: Path) -> Path:
    """Create the folder *path* with its parents if missing; return it.

    Raises:
        FileServiceError: It could not be created (e.g. a file has that name).
    """
    path = Path(path)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise to_file_service_error(error, path) from error
    return path


def delete_file(path: Path, *, missing_ok: bool = False) -> None:
    """Delete the file *path*; a short lock is retried (``_lock_retry``).

    Raises:
        FileServiceError: ``FileMissingError`` (unless *missing_ok*), locked, read-only ...
    """
    try:
        retry_while_locked(lambda: os.remove(path), Path(path))
    except FileNotFoundError as error:
        if not missing_ok:
            raise to_file_service_error(error, path) from error
    except OSError as error:
        raise to_file_service_error(error, path) from error


def delete_tree(path: Path, *, missing_ok: bool = False) -> None:
    """Delete the folder *path* with everything in it. Links inside are not followed.

    Raises:
        FileServiceError: ``FileMissingError`` (unless *missing_ok*) or a part could not
            be deleted (then the rest may be gone already).
    """
    path = Path(path)
    if not os.path.lexists(path):
        if missing_ok:
            return
        raise to_file_service_error(FileNotFoundError(2, "not found", str(path)), path)
    try:
        shutil.rmtree(path)
    except OSError as error:
        raise to_file_service_error(error, Path(getattr(error, "filename", None) or path)) from error


def delete_empty_dir(path: Path, *, missing_ok: bool = False) -> bool:
    """Remove the folder *path* only if it is empty; return whether it was removed.

    For "clean up the folders I created" after a rollback or a move: a folder that
    still holds anything (a leftover file, a file someone else put there) stays, and
    the call returns ``False`` instead of raising, because that is an expected outcome,
    not a failure. Unlike :func:`delete_tree` it never deletes content.

    Args:
        path: The folder.
        missing_ok: ``True`` returns ``False`` for a missing folder instead of raising.

    Returns:
        ``True`` if the folder was removed, ``False`` if it was not empty (or missing
        with *missing_ok*).

    Raises:
        FileServiceError: ``FileMissingError`` (unless *missing_ok*), the folder is in
            use (e.g. another program's working folder), no access, or *path* is a file.

    Example:
        >>> delete_empty_dir(Path("Bio 10b"))  # doctest: +SKIP
        False
    """
    path = Path(path)
    try:
        os.rmdir(path)
    except FileNotFoundError as error:
        if missing_ok:
            return False
        raise to_file_service_error(error, path) from error
    except OSError as error:
        if error.errno in (errno.ENOTEMPTY, errno.EEXIST):
            return False
        raise to_file_service_error(error, path) from error
    return True


def move(src: Path, dst: Path, *, on_existing: OnExisting = OnExisting.REFUSE) -> None:
    """Move or rename the file or folder *src* to *dst* (same drive).

    Args:
        src: What to move.
        dst: The new path (its folder is created if missing).
        on_existing: ``REFUSE`` (default) never overwrites; ``REPLACE`` replaces a file
            atomically (``_platform_share.replace_file``).

    A short lock is retried (``_lock_retry``).

    Raises:
        FileServiceError: ``FileMissingError`` for *src*, ``FileAlreadyExistsError`` for
            *dst* with ``REFUSE``, locks, write protection, another drive ...
    """
    src, dst = Path(src), Path(dst)
    ensure_parent(dst)
    try:
        retry_while_locked(lambda: _move_once(src, dst, on_existing), dst)
    except FileNotFoundError as error:
        raise to_file_service_error(error, src if not src.exists() else dst) from error
    except OSError as error:
        raise to_file_service_error(error, dst) from error


def _move_once(src: Path, dst: Path, on_existing: OnExisting) -> None:
    """One attempt of `move` (plain ``OSError``)."""
    if on_existing is OnExisting.REPLACE:
        _platform_share.replace_file(src, dst)
    elif src.is_dir() and not _platform_ops.IS_WINDOWS:
        if os.path.lexists(dst):
            raise FileExistsError(17, "exists", str(dst))
        os.rename(src, dst)
    else:
        _platform_ops.rename_no_replace(src, dst)


def copy_file(src: Path, dst: Path, *, on_existing: OnExisting, preserve_metadata: bool = True) -> None:
    """Copy the file *src* to *dst* atomically (Rev. 7 contract, metadata before publish).

    Order: content into the hidden temp next to *dst* → ``fsync`` → metadata on the
    **temp** → publish. *src* is read with delete sharing (``_platform_share``), so
    copying never blocks replacing or moving *src* meanwhile. Nothing is applied to *dst* after publishing, so the new file
    never shows an intermediate state.

    Args:
        src: The file to copy.
        dst: The copy (its folder is created if missing).
        on_existing: Required -- ``REFUSE`` or ``REPLACE``; there is no default.
        preserve_metadata: ``True`` (default) takes exactly the mode bits (Windows: the
            write protection) and ``atime``/``mtime`` in ns from *src*, explicitly via
            ``os.utime``/``os.chmod``; also when replacing, the old target's metadata
            is not kept. ``False``: content only, default rights, time = now. Never
            copied: ACLs, owner, creation time, extended attributes, alternate streams.

    Raises:
        FileServiceError: *src* unreadable, *dst* exists with ``REFUSE``, locks ...
    """
    src, dst = Path(src), Path(dst)
    ensure_parent(dst)
    temp = temp_name_for(dst)
    try:
        try:
            with _platform_share.open_for_reading(src) as source_file, open(temp, "xb") as temp_file:
                shutil.copyfileobj(source_file, temp_file, 1024 * 1024)
            _platform_ops.fsync_file(temp)
            if preserve_metadata:
                source = os.stat(src)
                os.utime(temp, ns=(source.st_atime_ns, source.st_mtime_ns))
                os.chmod(temp, stat.S_IMODE(source.st_mode))
        except OSError as error:
            raise to_file_service_error(error, src if not src.exists() else dst) from error
        publish_temp(temp, dst, on_existing, sync=False)
    except BaseException as failure:
        _cleanup.remove_file(temp, failure=failure, clear_readonly=True)
        raise


def set_hidden(path: Path, hidden: bool = True) -> bool:
    """Set or clear the Windows HIDDEN attribute of *path*; all other attributes stay.

    An atomic replace does **not** keep the attribute (the new file is visible), so an
    app that keeps a hidden file sets it again after each save (Namenfit's progress
    logs). On POSIX there is no such attribute; the call is a successful no-op.

    Returns:
        ``True`` on success, ``False`` if Windows refused the change.

    Raises:
        FileServiceError: *path* could not be checked (missing, no access ...).
    """
    try:
        return _platform_ops.set_hidden(Path(path), hidden)
    except OSError as error:
        raise to_file_service_error(error, path) from error


def set_readonly(path: Path, readonly: bool) -> None:
    """Set or lift the write protection of *path* -- only as an explicit app decision.

    ``files`` itself never lifts a protection (``FileReadOnlyError`` instead). An app
    may decide to do so for a file it owns, e.g. Namenfit for its hidden progress log;
    the call then shows that decision in the app's code.

    Raises:
        FileServiceError: The attribute could not be changed (missing, no access ...).
    """
    try:
        _platform_ops.set_readonly(Path(path), readonly)
    except OSError as error:
        raise to_file_service_error(error, path) from error
