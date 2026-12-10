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

import os
import shutil
from pathlib import Path

from . import _cleanup, _platform_ops
from .errors import to_file_service_error
from .write import OnExisting, ensure_parent, publish_temp, temp_name_for

__all__ = ["copy_file", "delete_file", "delete_tree", "ensure_dir", "move"]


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
    """Delete the file *path*.

    Raises:
        FileServiceError: ``FileMissingError`` (unless *missing_ok*), locked, read-only ...
    """
    try:
        os.remove(path)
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


def move(src: Path, dst: Path, *, on_existing: OnExisting = OnExisting.REFUSE) -> None:
    """Move or rename the file or folder *src* to *dst* (same drive).

    Args:
        src: What to move.
        dst: The new path (its folder is created if missing).
        on_existing: ``REFUSE`` (default) never overwrites; ``REPLACE`` replaces a file.

    Raises:
        FileServiceError: ``FileMissingError`` for *src*, ``FileAlreadyExistsError`` for
            *dst* with ``REFUSE``, locks, write protection, another drive ...
    """
    src, dst = Path(src), Path(dst)
    ensure_parent(dst)
    try:
        if on_existing is OnExisting.REPLACE:
            os.replace(src, dst)
        elif src.is_dir() and not _platform_ops.IS_WINDOWS:
            if os.path.lexists(dst):
                raise FileExistsError(17, "exists", str(dst))
            os.rename(src, dst)
        else:
            _platform_ops.rename_no_replace(src, dst)
    except FileNotFoundError as error:
        raise to_file_service_error(error, src if not src.exists() else dst) from error
    except OSError as error:
        raise to_file_service_error(error, dst) from error


def copy_file(
    src: Path, dst: Path, *, on_existing: OnExisting = OnExisting.REFUSE, preserve_mode: bool = False
) -> None:
    """Copy the file *src* to *dst* atomically, keeping its access and modification time.

    Order: content into the hidden temp next to *dst* → ``fsync`` → times
    (``atime``/``mtime`` in ns) → publish. With *preserve_mode* the mode bits (Windows:
    write protection) are applied to the published copy last: a write-protected temp
    could neither be synced nor cleaned up. No ACLs, no creation time.

    Raises:
        FileServiceError: *src* unreadable, *dst* exists with ``REFUSE``, locks ...
    """
    src, dst = Path(src), Path(dst)
    ensure_parent(dst)
    temp = temp_name_for(dst)
    try:
        try:
            shutil.copyfile(src, temp)
            source_stat = os.stat(src)
            _platform_ops.fsync_file(temp)
            _platform_ops.set_times(temp, source_stat.st_atime_ns, source_stat.st_mtime_ns)
        except OSError as error:
            raise to_file_service_error(error, src if not src.exists() else dst) from error
        publish_temp(temp, dst, on_existing, sync=False)
    except BaseException as failure:
        _cleanup.remove_file(temp, failure=failure)
        raise
    if preserve_mode:
        try:
            shutil.copymode(src, dst)
        except OSError as error:
            raise to_file_service_error(error, dst) from error
