"""File identity and metadata: one ``stat`` as data, exclusive create, times and attributes.

For apps that must reproduce a file exactly or recognise it again: Blattwerk's file-type
migration (crash-safe, never overwrites, checks identity before every step) moves and
rewrites user documents and carries their times and attributes over. Everyday code needs
none of this; it reads, writes atomically and lists (``read``, ``write``, ``query``).

All functions here call the primitives in ``_platform_ops`` (moved up from Blattwerk's
migration, plan 4.1a) and translate ``OSError`` to :class:`~bw_gui.files.FileServiceError`
(``errors.to_file_service_error``). Never-overwrite renaming is :func:`bw_gui.files.move`
with the default ``REFUSE``.

GRENZE: Creation time and attributes exist on Windows only. On POSIX
:func:`set_creation_time` returns ``False``, :func:`transfer_attributes` does nothing and
:attr:`FileStatus.attributes` is ``0``.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from . import _platform_ops
from .errors import to_file_service_error

FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x40000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x400000
CLOUD_PLACEHOLDER_ATTRIBUTES = FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
"""Windows attributes of a file whose content is not on the disk (OneDrive "online only")."""


@dataclass(frozen=True)
class FileStatus:
    """What one ``stat`` says about a file or folder.

    Attributes:
        path: The path asked about.
        size: Size in bytes.
        mtime_ns: Last modification in nanoseconds (NTFS: whole 100-ns ticks).
        atime_ns: Last access in nanoseconds; reading may change it.
        birthtime_ns: Creation time, ``None`` where the system has none (POSIX).
        dev: Device number; with *ino* the identity of the file.
        ino: Inode or Windows file ID; ``0`` means unknown (no reliable identity).
        attributes: Windows file attributes (``0`` on POSIX).
        readonly: Write-protected (Windows READONLY attribute or no write bit).
        is_dir: A folder (links followed only when asked, see :func:`file_status`).
        is_link_or_reparse: Symlink, junction or other reparse point (``False`` when the
            status was taken through the link).
    """

    path: Path
    size: int
    mtime_ns: int
    atime_ns: int
    birthtime_ns: int | None
    dev: int
    ino: int
    attributes: int
    readonly: bool
    is_dir: bool
    is_link_or_reparse: bool

    @property
    def hidden(self) -> bool:
        """Leading dot in the name or the Windows attribute HIDDEN/SYSTEM."""
        return self.path.name.startswith(".") or bool(
            self.attributes & (_platform_ops.FILE_ATTRIBUTE_HIDDEN | _platform_ops.FILE_ATTRIBUTE_SYSTEM)
        )

    @property
    def is_cloud_placeholder(self) -> bool:
        """Content not on the disk; reading would download it (:data:`CLOUD_PLACEHOLDER_ATTRIBUTES`)."""
        return bool(self.attributes & CLOUD_PLACEHOLDER_ATTRIBUTES)

    def same_file_as(self, other: "FileStatus") -> bool:
        """Whether both name the same file; only with a known file ID (``ino != 0``)."""
        return self.ino != 0 and (self.dev, self.ino) == (other.dev, other.ino)


def _status(path: Path, result: os.stat_result) -> FileStatus:
    """A :class:`FileStatus` from an ``os.stat_result``."""
    attributes = _platform_ops.file_attributes(result)
    return FileStatus(
        path=path,
        size=result.st_size,
        mtime_ns=result.st_mtime_ns,
        atime_ns=result.st_atime_ns,
        birthtime_ns=_platform_ops.birthtime_ns(result),
        dev=result.st_dev,
        ino=result.st_ino,
        attributes=attributes,
        readonly=not (result.st_mode & stat.S_IWRITE),
        is_dir=stat.S_ISDIR(result.st_mode),
        is_link_or_reparse=stat.S_ISLNK(result.st_mode) or bool(attributes & _platform_ops.FILE_ATTRIBUTE_REPARSE_POINT),
    )


def file_status(path: Path, *, follow_links: bool = True) -> FileStatus:
    """One ``stat`` of *path* as data.

    Args:
        path: File or folder.
        follow_links: ``False`` describes a link itself (``lstat``), so
            :attr:`FileStatus.is_link_or_reparse` can be true.

    Raises:
        FileServiceError: ``FileMissingError`` if *path* does not exist, otherwise the
            matching subclass.
    """
    path = Path(path)
    try:
        result = os.stat(path) if follow_links else os.lstat(path)
    except OSError as error:
        raise to_file_service_error(error, path) from error
    return _status(path, result)


def create_new_file(path: Path, data: bytes) -> FileStatus:
    """Create *path* exclusively, write *data*, ``fsync`` and return its status.

    Unlike :func:`~bw_gui.files.atomic_write_bytes` there is no temp file: the file
    appears under its final name. A crash can leave a shorter file; callers that need to
    tell this apart compare the content with what they wanted to write.

    Raises:
        FileServiceError: ``FileAlreadyExistsError`` if *path* exists (it stays unchanged);
            the folder must exist.
    """
    path = Path(path)
    try:
        return _status(path, _platform_ops.write_new_file(path, data))
    except OSError as error:
        raise to_file_service_error(error, path) from error


def flush_file(path: Path) -> None:
    """Force the content of the existing file *path* onto the disk (``fsync``).

    Raises:
        FileServiceError: The file could not be opened.
    """
    path = Path(path)
    try:
        _platform_ops.fsync_file(path)
    except OSError as error:
        raise to_file_service_error(error, path) from error


def set_times(path: Path, *, atime_ns: int, mtime_ns: int) -> None:
    """Set access and modification time of *path* in nanoseconds (NTFS keeps 100-ns ticks).

    Raises:
        FileServiceError: The times could not be set.
    """
    path = Path(path)
    try:
        _platform_ops.set_times(path, atime_ns, mtime_ns)
    except OSError as error:
        raise to_file_service_error(error, path) from error


def set_creation_time(path: Path, creation_ns: int | None) -> bool:
    """Set the creation time of *path* (best effort, Windows only).

    Returns:
        ``True`` on success and for ``None`` (nothing to do); ``False`` if it could not be
        set (POSIX, or Windows refused). Never raises for a refusal: a creation time is
        nice to keep, never worth failing an operation for.
    """
    return _platform_ops.set_creation_time(Path(path), creation_ns)


def transfer_attributes(path: Path, attributes: int) -> bool:
    """Carry HIDDEN, SYSTEM and ARCHIVE of *attributes* over to *path*.

    READONLY stays untouched (use :func:`~bw_gui.files.set_readonly` on purpose).

    Returns:
        ``True`` on success or when there is nothing to do (POSIX); ``False`` if Windows
        refused.

    Raises:
        FileServiceError: *path* could not be examined (e.g. missing).
    """
    path = Path(path)
    try:
        return _platform_ops.set_windows_attributes(path, attributes)
    except OSError as error:
        raise to_file_service_error(error, path) from error
