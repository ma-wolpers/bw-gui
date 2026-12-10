"""Process locks: crash-safe mutual exclusion between processes (moved from Blattwerk).

The OS byte lock of Blattwerk ``app/bootstrap/process_locks.py`` (``msvcrt.locking`` /
``fcntl.flock``; the system frees it when the process ends, so a crash never leaves a
held lock). The *protocol* on top -- app instance vs. migration, "register first, then
check the other side" -- is Blattwerk domain logic and stays there; it uses these
functions (bw-gui plan B4).

A lock file is only a carrier; its content is irrelevant. Lock files of ended
processes stay on disk until someone removes them (:func:`remove_stale`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from . import _platform_ops
from .errors import FileServiceError, to_file_service_error
from .ops import delete_file
from .write import ensure_parent

__all__ = ["ProcessLock", "held_elsewhere", "remove_stale", "try_acquire"]


@dataclass
class ProcessLock:
    """A held process lock; :meth:`release` frees it (idempotent)."""

    path: Path
    _handle: BinaryIO | None = field(repr=False, default=None)

    @property
    def held(self) -> bool:
        """Whether this lock is still held."""
        return self._handle is not None

    def release(self) -> None:
        """Free the lock and close the file; a second call does nothing."""
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            _platform_ops.unlock_first_byte(handle)
        finally:
            handle.close()


def try_acquire(path: Path) -> ProcessLock | None:
    """Take the lock *path* (folder and file are created) or return ``None`` if held elsewhere.

    Raises:
        FileServiceError: The lock file cannot be created or opened.
    """
    path = Path(path)
    ensure_parent(path)
    try:
        handle = open(path, "a+b")
    except OSError as error:
        raise to_file_service_error(error, path) from error
    if not _platform_ops.lock_first_byte(handle):
        handle.close()
        return None
    return ProcessLock(path, handle)


def held_elsewhere(path: Path) -> bool:
    """Whether another process holds the lock *path* right now (a missing file: no)."""
    path = Path(path)
    if not path.exists():
        return False
    lock = try_acquire(path)
    if lock is None:
        return True
    lock.release()
    return False


def remove_stale(path: Path) -> bool:
    """Delete the lock file *path* if no process holds it.

    Returns:
        ``True`` if it is gone now, ``False`` if it is held or could not be deleted.
    """
    if held_elsewhere(path):
        return False
    try:
        delete_file(path, missing_ok=True)
    except FileServiceError:
        return False
    return True
