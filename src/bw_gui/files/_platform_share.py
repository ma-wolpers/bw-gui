"""Platform primitives for reading and replacing while others hold the file (second half of the platform layer).

``_platform_ops`` holds the other primitives; together they are the only modules that
talk to Win32/ctypes (``FILE_SERVICE_CONTRACT.md``, "Platform isolation"). Measured on
Windows 11, NTFS (spike 2026-12-22, ``docs/FILE_SERVICE_CONTRACT.md``, "Spike results"):

* Python's ``open()`` shares a file for reading and writing but **not for deleting**.
  While any Python program reads a file, ``os.replace``/``os.rename``/``os.remove`` on
  it fail (WinError 5/32). :func:`open_for_reading` opens with ``FILE_SHARE_DELETE``
  as well: a reader never blocks a writer; it keeps reading the old content.
* Classic ``os.replace`` (``MoveFileEx``) still refuses to replace a target open with
  delete sharing (WinError 5). :func:`replace_file` therefore renames with POSIX
  semantics (``FileRenameInfoEx`` + ``REPLACE_IF_EXISTS | POSIX_SEMANTICS``): atomic
  like ``os.replace``, but an open reader with delete sharing does not block it. A
  reader without delete sharing (another program) still blocks it (WinError 32); a
  write-protected target still fails (WinError 5). Cost ≈ +0.6 ms per replace.
* File systems without POSIX rename (FAT/exFAT, some network shares) answer with
  "invalid parameter"/"not supported"; then :func:`replace_file` falls back to
  ``os.replace``.

GRENZE: On such a file system a reader with delete sharing blocks the replace again
(WinError 5, reported as access denied, not retried as a lock).

Everything here raises plain ``OSError``; translating is the caller's job.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import BinaryIO

from . import _platform_ops

_GENERIC_READ = 0x80000000
_DELETE_ACCESS = 0x00010000
_SHARE_ALL = 0x7
_OPEN_EXISTING = 3
_FILE_ATTRIBUTE_NORMAL = 0x80
_FILE_FLAG_SEQUENTIAL_SCAN = 0x08000000
_FILE_RENAME_INFO_EX = 22
_REPLACE_IF_EXISTS = 0x1
_POSIX_SEMANTICS = 0x2
_NO_POSIX_RENAME = frozenset({1, 50, 87})  # ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED, ERROR_INVALID_PARAMETER


def _error_for(code: int, path: Path) -> OSError:
    """The ``OSError`` for Win32 error *code*, shaped like Python's own (subclass, ``winerror``, filename)."""
    import ctypes

    return OSError(0, ctypes.FormatError(code), str(path), code)


def _open_handle(path: Path, access: int, flags: int) -> int:
    """``CreateFileW`` with full sharing on an existing file; raises ``OSError`` on failure."""
    import ctypes

    handle = _platform_ops._kernel32().CreateFileW(str(path), access, _SHARE_ALL, None, _OPEN_EXISTING, flags, None)
    if handle == _platform_ops._invalid_handle():
        raise _error_for(ctypes.get_last_error(), path)
    return handle


def open_for_reading(path: Path) -> BinaryIO:
    """Open *path* for binary reading so others may still replace, rename or delete it.

    Windows: ``CreateFileW`` with read, write **and delete** sharing, wrapped as a
    normal file object (the caller closes it, best in a ``with`` block). Elsewhere
    plain ``open(path, "rb")`` -- POSIX never blocks writers through a reader.

    Raises:
        OSError: As ``open`` would (``FileNotFoundError``, ``PermissionError`` for a folder ...).
    """
    if not _platform_ops.IS_WINDOWS:
        return open(path, "rb")
    import msvcrt

    handle = _open_handle(path, _GENERIC_READ, _FILE_ATTRIBUTE_NORMAL | _FILE_FLAG_SEQUENTIAL_SCAN)
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        _platform_ops._kernel32().CloseHandle(handle)
        raise
    return os.fdopen(descriptor, "rb")


def read_file(path: Path) -> bytes:
    """The whole content of *path*, read through :func:`open_for_reading`."""
    with open_for_reading(path) as handle:
        return handle.read()


def replace_file(src: Path, dst: Path) -> None:
    """Rename the file *src* to *dst*, replacing *dst* atomically (POSIX semantics on Windows).

    Folders and non-Windows systems use ``os.replace``. On Windows the file is renamed
    through its own handle with ``FileRenameInfoEx``; a file system without POSIX
    rename falls back to ``os.replace`` (module docstring).

    Raises:
        OSError: *src* missing, *dst* write-protected or held without delete sharing,
            another drive ...
    """
    if not _platform_ops.IS_WINDOWS or Path(src).is_dir():
        os.replace(src, dst)
        return
    code = _posix_rename(Path(src), Path(dst))
    if code in _NO_POSIX_RENAME:
        os.replace(src, dst)
    elif code:
        raise _error_for(code, Path(dst))


def _posix_rename(src: Path, dst: Path) -> int:
    """Rename *src* over *dst* with ``FileRenameInfoEx`` (POSIX semantics); ``0`` or the Win32 error code.

    Raises:
        OSError: *src* cannot be opened for the rename (missing, locked without delete sharing).
    """
    import ctypes
    from ctypes import wintypes

    name = os.path.abspath(dst).encode("utf-16-le")

    class _RenameInfo(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("RootDirectory", wintypes.HANDLE),
            ("FileNameLength", wintypes.DWORD),
            ("FileName", ctypes.c_byte * (len(name) + 2)),
        ]

    info = _RenameInfo(_REPLACE_IF_EXISTS | _POSIX_SEMANTICS, None, len(name))
    ctypes.memmove(info.FileName, name, len(name))
    kernel32 = _platform_ops._kernel32()
    handle = _open_handle(src, _DELETE_ACCESS, 0)
    try:
        if kernel32.SetFileInformationByHandle(handle, _FILE_RENAME_INFO_EX, ctypes.byref(info), ctypes.sizeof(info)):
            return 0
        return ctypes.get_last_error() or 1
    finally:
        kernel32.CloseHandle(handle)
