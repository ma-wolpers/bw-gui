"""Questions about the file system: does it exist, what is in a folder, how big, how old.

Stage B of Prinzip F (bw-gui plan 4.3) routes every ``exists``/``is_*``/``stat``/
``iterdir``/``glob``/``walk`` of app code through here. Two rules make it cheaper
and more robust than the raw calls (speed check S3):

* :func:`list_entries` uses ``os.scandir``. On Windows the directory listing already
  carries size, times and attributes, so there is no extra ``stat`` per file.
* Prefer "read or default" (``files.read``) over "exists, then read": between the check
  and the read the file may vanish; the read itself is the reliable check.

Pure path arithmetic (``Path / name``, ``with_suffix``, ``absolute``, ``home``) is no file
system access and stays in app code. ``Path.resolve()`` asks the disk (links, real
spelling) and goes through :func:`real_path`.

**An empty string is no path.** ``os.path.exists("")`` is ``False``, but ``Path("")``
is the current folder, so ``Path("").is_dir()`` is ``True``. Settings and dialogs often
hand over ``""``; every function here treats it as "nothing there" (or rejects it
where an answer would be a guess). A ``Path`` object cannot be checked: ``Path("")``
already equals ``Path(".")``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import _platform_ops
from .errors import FileMissingError, to_file_service_error

__all__ = ["Entry", "exists", "file_entry", "find_files", "is_dir", "is_file", "list_entries", "real_path", "same_file"]


@dataclass(frozen=True)
class Entry:
    """One file or folder with what a listing knows about it.

    Attributes:
        path: Full path.
        is_dir: Folder (links are not followed).
        size: Size in bytes (``0`` for folders).
        mtime_ns: Last modification in nanoseconds.
        hidden: Leading dot or the Windows HIDDEN/SYSTEM attribute.
        ctime_ns: ``st_ctime_ns``: on Windows the creation time, on POSIX the last metadata
            change. Only an extra change signal for caches (a file replaced by a copy with
            the same time and size); never a creation date to show.
    """

    path: Path
    is_dir: bool
    size: int
    mtime_ns: int
    hidden: bool
    ctime_ns: int = 0

    @property
    def name(self) -> str:
        """The file or folder name."""
        return self.path.name


def _given(path: Path | str) -> Path | None:
    """*path* as a ``Path``, or ``None`` for an empty string (see the module docstring)."""
    if isinstance(path, str) and not path:
        return None
    return Path(path)


def exists(path: Path | str) -> bool:
    """Whether *path* exists (file or folder); ``False`` for ``""``. Prefer reading with a default."""
    given = _given(path)
    return given is not None and given.exists()


def is_file(path: Path | str) -> bool:
    """Whether *path* is an existing file; ``False`` for ``""``."""
    given = _given(path)
    return given is not None and given.is_file()


def is_dir(path: Path | str) -> bool:
    """Whether *path* is an existing folder; ``False`` for ``""`` (not the current folder)."""
    given = _given(path)
    return given is not None and given.is_dir()


def real_path(path: Path | str) -> Path:
    """The absolute path with links followed and the real spelling of existing parts.

    The file-system question behind ``Path.resolve()`` (not strict): parts that do not
    exist (yet) are kept as given. Use it where two spellings of one file must compare
    equal, e.g. "already loaded?" or "inside that folder?". A plain absolute path without
    asking the disk is ``Path.absolute()`` (path arithmetic, allowed in app code).

    Args:
        path: The path to normalise.

    Raises:
        ValueError: *path* is ``""``; resolving it would silently mean the current folder.
        FileServiceError: the path cannot be examined.

    Example:
        >>> real_path("a/../b") == Path("b").absolute()
        True
    """
    given = _given(path)
    if given is None:
        raise ValueError("real_path braucht einen Pfad, nicht den leeren Text.")
    try:
        return given.resolve()
    except OSError as error:
        raise to_file_service_error(error, given) from error


def same_file(first: Path | str, second: Path | str) -> bool:
    """Whether both paths name the same existing file or folder (``os.path.samefile``).

    Compares the objects, not the spellings: upper/lower case, a mapped drive or a link
    cannot hide a match. Use it before overwriting ("is the target one of my sources?")
    or for a case-only rename.

    Returns:
        ``False`` if either path is missing or ``""``.

    Raises:
        FileServiceError: a path exists but cannot be examined (callers decide what
            "unknown" means for them).
    """
    first_path, second_path = _given(first), _given(second)
    if first_path is None or second_path is None:
        return False
    try:
        return os.path.samefile(first_path, second_path)
    except FileNotFoundError:
        return False
    except OSError as error:
        raise to_file_service_error(error, first_path) from error


def _entry(path: Path, result: os.stat_result, is_folder: bool) -> Entry:
    return Entry(
        path=path,
        is_dir=is_folder,
        size=0 if is_folder else result.st_size,
        mtime_ns=result.st_mtime_ns,
        hidden=_platform_ops.is_hidden(path, result),
        ctime_ns=result.st_ctime_ns,
    )


def file_entry(path: Path | str) -> Entry | None:
    """The :class:`Entry` of *path*, or ``None`` if it does not exist (or is ``""``).

    Raises:
        FileServiceError: *path* exists but cannot be examined.
    """
    path = _given(path)
    if path is None:
        return None
    try:
        result = os.stat(path)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise to_file_service_error(error, path) from error
    return _entry(path, result, os.path.isdir(path))


def list_entries(folder: Path | str, *, include_hidden: bool = True) -> list[Entry]:
    """The entries of *folder*, sorted by name (case-insensitive).

    Args:
        folder: The folder to list.
        include_hidden: ``False`` leaves out dot names and hidden/system files.

    Raises:
        FileServiceError: *folder* is missing or ``""`` (``FileMissingError``) or not readable.
    """
    given = _given(folder)
    if given is None:
        raise FileMissingError("Kein Ordner angegeben.", path=None)
    folder = given
    entries = []
    try:
        with os.scandir(folder) as listing:
            for item in listing:
                try:
                    result = item.stat(follow_symlinks=False)
                    is_folder = item.is_dir(follow_symlinks=False)
                except FileNotFoundError:
                    continue  # vanished while listing
                entries.append(_entry(Path(item.path), result, is_folder))
    except OSError as error:
        raise to_file_service_error(error, folder) from error
    if not include_hidden:
        entries = [entry for entry in entries if not entry.hidden]
    return sorted(entries, key=lambda entry: entry.name.casefold())


def find_files(folder: Path | str, pattern: str = "*", *, recursive: bool = False) -> list[Path]:
    """Files in *folder* whose name matches *pattern* (``fnmatch`` style), sorted.

    Args:
        folder: Where to search; a missing folder (or ``""``) gives an empty list.
        pattern: Name pattern, e.g. ``"*.pdf"``.
        recursive: Also search all sub-folders.

    Raises:
        FileServiceError: *folder* exists but cannot be read.
    """
    folder = _given(folder)
    if folder is None or not folder.is_dir():
        return []
    try:
        found = folder.rglob(pattern) if recursive else folder.glob(pattern)
        return sorted(path for path in found if path.is_file())
    except OSError as error:
        raise to_file_service_error(error, folder) from error
