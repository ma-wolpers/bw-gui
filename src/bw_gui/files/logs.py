"""Log files: the one way an app opens a rotating log file (contract F2).

Exception class 2 of Prinzip F stays untouched: entry scripts and ``bw_libs`` may write
their bootstrap error log without ``bw_gui`` (it may be the thing that failed to import).
Every log an app configures once ``bw_gui`` is importable comes from here.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .errors import to_file_service_error
from .write import ensure_parent

__all__ = ["rotating_handler"]


def rotating_handler(
    path: Path, *, max_bytes: int = 1_500_000, backup_count: int = 5, encoding: str = "utf-8"
) -> logging.Handler:
    """A size-rotating file handler for *path*; its folder is created.

    Args:
        path: The log file.
        max_bytes: Rotate once the file reaches this size.
        backup_count: How many rotated files (``.1`` ... ``.n``) to keep.
        encoding: Text encoding.

    Raises:
        FileServiceError: Folder or file could not be created or opened.
    """
    path = Path(path)
    ensure_parent(path)
    try:
        return RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backup_count, encoding=encoding)
    except OSError as error:
        raise to_file_service_error(error, path) from error
