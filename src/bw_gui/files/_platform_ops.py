"""Platform primitives of ``bw_gui.files``; with ``_platform_share`` the only modules that talk to Win32/ctypes.

Moved up from Blattwerk ``app/core/migration/fs_ops.py`` (bw-gui plan 4.1a, F13) and
Blattwerk ``app/storage/file_lock_probe_adapter.py``. Reading with delete sharing and
the POSIX replace live in ``_platform_share``. Every other ``files`` module calls these
functions; app code never does (``FILE_SERVICE_CONTRACT.md``, "Platform isolation").

Rules kept from the migration:

* **Never overwrite.** :func:`rename_no_replace` raises ``FileExistsError`` if the target
  exists (Windows ``os.rename``; POSIX ``link`` + ``unlink``, not atomic).
* **Metadata explicitly.** Times and attributes are set on purpose, never through the
  side effects of a copy API. Times are stored in 100-ns ticks on NTFS (spike 2026-12-10).
* **Own kernel32 binding.** ``ctypes.windll.kernel32`` is shared by the whole process;
  setting ``restype`` there would change it for every other caller. This module binds its
  own ``WinDLL`` instance once (:func:`_kernel32`).

Everything here raises plain ``OSError``; translating to ``FileServiceError`` is the job of
``errors.to_file_service_error`` in the calling module.
"""

from __future__ import annotations

import os
import stat
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

IS_WINDOWS = sys.platform == "win32"

FILE_ATTRIBUTE_READONLY = 0x1
FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
FILE_ATTRIBUTE_ARCHIVE = 0x20
FILE_ATTRIBUTE_NORMAL = 0x80
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
TRANSFERRED_ATTRIBUTES = FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM | FILE_ATTRIBUTE_ARCHIVE

_DELETE_ACCESS = 0x00010000
_FILE_WRITE_ATTRIBUTES = 0x100
_SHARE_ALL = 0x7
_OPEN_EXISTING = 3
_FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
_ERROR_FILE_NOT_FOUND = 2
_ERROR_PATH_NOT_FOUND = 3
_ERROR_ACCESS_DENIED = 5
_SHARING_ERRORS = frozenset({32, 33})  # ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION
_FILETIME_EPOCH_OFFSET = 116444736000000000  # 1601-01-01 to 1970-01-01 in 100-ns ticks

AccessFailure = Literal["readonly", "locked", "denied"]


@lru_cache(maxsize=1)
def _kernel32():
    """Bind ``kernel32`` once with explicit signatures (Windows only, own instance)."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.SetFileAttributesW.restype = wintypes.BOOL
    kernel32.SetFileTime.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.LPVOID, wintypes.LPVOID]
    kernel32.SetFileTime.restype = wintypes.BOOL
    kernel32.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.SetFileInformationByHandle.restype = wintypes.BOOL
    return kernel32


def _invalid_handle() -> int:
    from ctypes import wintypes

    return wintypes.HANDLE(-1).value


def rename_no_replace(src: Path, dst: Path) -> None:
    """Rename *src* to *dst* without ever overwriting an existing *dst*.

    Raises:
        FileExistsError: *dst* exists; both files stay unchanged.
    """
    if IS_WINDOWS:
        os.rename(src, dst)  # raises FileExistsError (183) instead of replacing
        return
    os.link(src, dst)  # raises FileExistsError if dst exists
    os.unlink(src)


def write_new_file(path: Path, data: bytes) -> os.stat_result:
    """Create *path* exclusively, write *data*, ``fsync`` it and return its ``stat``.

    Raises:
        FileExistsError: *path* already exists; it stays unchanged.
    """
    with open(path, "xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    return os.stat(path)


def fsync_file(path: Path) -> None:
    """Force an existing file's content to disk."""
    with open(path, "rb+") as handle:
        os.fsync(handle.fileno())


def same_inode(path_a: Path, path_b: Path) -> bool:
    """Whether both paths name the same file (only with a reliable inode/file ID)."""
    stat_a, stat_b = os.stat(path_a), os.stat(path_b)
    return stat_a.st_ino != 0 and (stat_a.st_dev, stat_a.st_ino) == (stat_b.st_dev, stat_b.st_ino)


def file_attributes(stat_result: os.stat_result) -> int:
    """Windows file attributes of a ``stat`` result (POSIX: ``0``)."""
    return int(getattr(stat_result, "st_file_attributes", 0) or 0)


def is_link_or_reparse(path: Path) -> bool:
    """Symlink, junction or other reparse point (never entered or migrated)."""
    result = os.lstat(path)
    return stat.S_ISLNK(result.st_mode) or bool(file_attributes(result) & FILE_ATTRIBUTE_REPARSE_POINT)


def is_hidden(path: Path, stat_result: os.stat_result) -> bool:
    """Hidden = name starts with ``.`` or the Windows attribute HIDDEN/SYSTEM is set."""
    return Path(path).name.startswith(".") or bool(
        file_attributes(stat_result) & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM)
    )


def set_windows_attributes(path: Path, attributes: int) -> bool:
    """Carry HIDDEN/SYSTEM/ARCHIVE of *attributes* over to *path*; READONLY stays untouched.

    Returns:
        ``True`` on success or when there is nothing to do (POSIX); ``False`` if Windows
        refused the change.
    """
    if not IS_WINDOWS:
        return True
    current = file_attributes(os.stat(path))
    wanted = (current & ~TRANSFERRED_ATTRIBUTES) | (attributes & TRANSFERRED_ATTRIBUTES)
    wanted &= ~FILE_ATTRIBUTE_REPARSE_POINT
    if wanted == current:
        return True
    return bool(_kernel32().SetFileAttributesW(str(path), wanted or FILE_ATTRIBUTE_NORMAL))


def set_hidden(path: Path, hidden: bool) -> bool:
    """Set or clear the Windows HIDDEN attribute of *path*, keeping all other attributes.

    POSIX has no such attribute (hidden there means a leading dot); the call is a
    successful no-op.

    Returns:
        ``True`` on success, ``False`` if Windows refused the change.
    """
    if not IS_WINDOWS:
        return True
    current = file_attributes(os.stat(path)) & TRANSFERRED_ATTRIBUTES
    wanted = current | FILE_ATTRIBUTE_HIDDEN if hidden else current & ~FILE_ATTRIBUTE_HIDDEN
    return set_windows_attributes(path, wanted)


def is_readonly(path: Path) -> bool:
    """Whether *path* is write-protected (Windows READONLY attribute or no write bit)."""
    return not (os.stat(path).st_mode & stat.S_IWRITE)


def readonly_state(path: Path) -> bool | None:
    """Like :func:`is_readonly`, but ``None`` when *path* cannot be checked (e.g. missing)."""
    try:
        return is_readonly(path)
    except OSError:
        return None


def set_readonly(path: Path, readonly: bool) -> None:
    """Set or clear the write protection of *path* explicitly."""
    mode = os.stat(path).st_mode
    os.chmod(path, (mode & ~stat.S_IWRITE) if readonly else (mode | stat.S_IWRITE))


def set_times(path: Path, atime_ns: int, mtime_ns: int) -> None:
    """Set access and modification time in nanoseconds (NTFS keeps whole 100-ns ticks)."""
    os.utime(path, ns=(int(atime_ns), int(mtime_ns)))


def birthtime_ns(stat_result: os.stat_result) -> int | None:
    """Creation time if available (``st_birthtime_ns``; Windows fallback ``st_ctime_ns``)."""
    value = getattr(stat_result, "st_birthtime_ns", None)
    if value is not None:
        return int(value)
    return int(stat_result.st_ctime_ns) if IS_WINDOWS else None


def set_creation_time(path: Path, creation_ns: int | None) -> bool:
    """Set the creation time of *path* (best effort, Windows only).

    Returns:
        ``True`` on success and for ``None`` (nothing to do); ``False`` if the time could
        not be set (POSIX, or Windows refused).
    """
    if creation_ns is None or not IS_WINDOWS:
        return creation_ns is None
    import ctypes
    from ctypes import wintypes

    kernel32 = _kernel32()
    handle = kernel32.CreateFileW(
        str(path), _FILE_WRITE_ATTRIBUTES, _SHARE_ALL, None, _OPEN_EXISTING, _FILE_FLAG_BACKUP_SEMANTICS, None
    )
    if handle in (None, _invalid_handle()):
        return False
    try:
        ticks = int(creation_ns) // 100 + _FILETIME_EPOCH_OFFSET
        filetime = wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        return bool(kernel32.SetFileTime(handle, ctypes.byref(filetime), None, None))
    finally:
        kernel32.CloseHandle(handle)


def is_locked(path: Path) -> bool:
    """Whether *path* exists and another handle keeps it from being replaced right now.

    Windows: an open with ``DELETE`` access and full sharing, closed at once. It fails
    exactly when a handle without delete sharing exists (share mode R or RW: a viewer,
    Python's ``open()``) - the same cases in which ``_platform_share.replace_file``
    (POSIX rename) fails; a reader with delete sharing (``files.read_*``) is no lock
    (spike 2026-12-22). Until then the probe opened exclusively, matching classic
    ``os.replace``, which RWD readers block as well (Blattwerk spike 2026-10-27). A
    missing file is never locked. Other systems replace open files, so nothing is
    ever locked.

    GRENZE: An existing file the user may not delete (ACL) also counts as locked. On a
    file system without POSIX rename an RWD reader blocks the replace but is no lock
    here (``_platform_share``).
    """
    if not IS_WINDOWS:
        return False
    import ctypes

    kernel32 = _kernel32()
    handle = kernel32.CreateFileW(str(path), _DELETE_ACCESS, _SHARE_ALL, None, _OPEN_EXISTING, 0, None)
    if handle == _invalid_handle():
        return ctypes.get_last_error() not in {_ERROR_FILE_NOT_FOUND, _ERROR_PATH_NOT_FOUND}
    kernel32.CloseHandle(handle)
    return False


def lock_first_byte(handle) -> bool:
    """Try to take the OS byte lock on the first byte of the open file *handle*.

    Windows ``msvcrt.locking`` (non-blocking), elsewhere ``fcntl.flock``. The operating
    system releases the lock when the process ends, so a crashed process never leaves
    a held lock behind.

    Returns:
        ``True`` if the lock is now held, ``False`` if another process holds it.
    """
    try:
        if IS_WINDOWS:
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def unlock_first_byte(handle) -> None:
    """Release the byte lock taken by :func:`lock_first_byte`."""
    if IS_WINDOWS:
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def is_lock_error(error: OSError) -> bool:
    """Whether *error* is one of the Windows codes a lock on the target produces (5/32/33).

    These are the codes Blattwerk's export retries on. WinError 5 is ambiguous (also a
    read-only target or missing rights); :func:`access_failure` resolves it.
    """
    return getattr(error, "winerror", None) in _SHARING_ERRORS | {_ERROR_ACCESS_DENIED}


def access_failure(error: OSError, path: Path) -> AccessFailure | None:
    """Classify an access error raised for *path*.

    Returns:
        ``"readonly"`` if *path* is write-protected (checked first: WinError 5 looks the
        same for a read-only and an open file, spike 2026-12-10); ``"locked"`` for a
        sharing/lock violation or when :func:`is_locked` confirms another handle;
        ``"denied"`` for any other access error; ``None`` if *error* is no access error
        at all.
    """
    if not (isinstance(error, PermissionError) or is_lock_error(error)):
        return None
    if readonly_state(path) is True:
        return "readonly"
    if getattr(error, "winerror", None) in _SHARING_ERRORS or is_locked(path):
        return "locked"
    return "denied"
