"""Questions about the file system: does it exist, what is in a folder, how big, how old.

Stage B of Prinzip F (bw-gui plan 4.3) routes every ``exists``/``is_*``/``stat``/
``iterdir``/``glob``/``walk`` of app code through here. Two rules make it cheaper
and more robust than the raw calls (speed check S3):

* :func:`list_entries` uses ``os.scandir``. On Windows the directory listing already
  carries size, times and attributes, so there is no extra ``stat`` per file.
* Prefer "read or default" (``files.read``) over "exists, then read": between the check
  and the read the file may vanish; the read itself is the reliable check.

Pure path arithmetic (``Path / name``, ``with_suffix``, ``absolute``, ``home``) is no file
system access and stays in app code.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import _platform_ops
from .errors import to_file_service_error

__all__ = ["Entry", "exists", "file_entry", "find_files", "is_dir", "is_file", "list_entries"]


@dataclass(frozen=True)
class Entry:
    """One file or folder with what a listing knows about it.

    Attributes:
        path: Full path.
        is_dir: Folder (links are not followed).
        size: Size in bytes (``0`` for folders).
        mtime_ns: Last modification in nanoseconds.
        hidden: Leading dot or the Windows HIDDEN/SYSTEM attribute.
    """

    path: Path
    is_dir: bool
    size: int
    mtime_ns: int
    hidden: bool

    @property
    def name(self) -> str:
        """The file or folder name."""
        return self.path.name


def exists(path: Path) -> bool:
    """Whether *path* exists (file or folder). Prefer reading with a default over this."""
    return Path(path).exists()


def is_file(path: Path) -> bool:
    """Whether *path* is an existing file."""
    return Path(path).is_file()


def is_dir(path: Path) -> bool:
    """Whether *path* is an existing folder."""
    return Path(path).is_dir()


def _entry(path: Path, result: os.stat_result, is_folder: bool) -> Entry:
    return Entry(
        path=path,
        is_dir=is_folder,
        size=0 if is_folder else result.st_size,
        mtime_ns=result.st_mtime_ns,
        hidden=_platform_ops.is_hidden(path, result),
    )


def file_entry(path: Path) -> Entry | None:
    """The :class:`Entry` of *path*, or ``None`` if it does not exist.

    Raises:
        FileServiceError: *path* exists but cannot be examined.
    """
    path = Path(path)
    try:
        result = os.stat(path)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise to_file_service_error(error, path) from error
    return _entry(path, result, os.path.isdir(path))


def list_entries(folder: Path, *, include_hidden: bool = True) -> list[Entry]:
    """The entries of *folder*, sorted by name (case-insensitive).

    Args:
        folder: The folder to list.
        include_hidden: ``False`` leaves out dot names and hidden/system files.

    Raises:
        FileServiceError: *folder* is missing (``FileMissingError``) or not readable.
    """
    folder = Path(folder)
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


def find_files(folder: Path, pattern: str = "*", *, recursive: bool = False) -> list[Path]:
    """Files in *folder* whose name matches *pattern* (``fnmatch`` style), sorted.

    Args:
        folder: Where to search; a missing folder gives an empty list.
        pattern: Name pattern, e.g. ``"*.pdf"``.
        recursive: Also search all sub-folders.

    Raises:
        FileServiceError: *folder* exists but cannot be read.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    try:
        found = folder.rglob(pattern) if recursive else folder.glob(pattern)
        return sorted(path for path in found if path.is_file())
    except OSError as error:
        raise to_file_service_error(error, folder) from error
