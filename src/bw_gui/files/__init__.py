"""``bw_gui.files``: the one file-system layer of all bw-gui apps (Prinzip F).

Tk-free: no module here imports ``tkinter`` or a Tk-bound bw-gui package, so the layer
works in worker threads, CLIs and without a display (``tests/test_files_tk_free.py``).
Contract: ``docs/FILE_SERVICE_CONTRACT.md``.

BAUSTELLE: Paths, reading, writing, temp files, queries, operations, assets, the app
context, external opening and exports follow in bw-gui plan steps 4.1b-4.1f.
"""

from __future__ import annotations

from .errors import (
    ExportFailedError,
    ExternalOpenError,
    FileAccessError,
    FileLockedError,
    FileMissingError,
    FileParseError,
    FileReadOnlyError,
    FileServiceError,
    to_file_service_error,
)

__all__ = [
    "ExportFailedError",
    "ExternalOpenError",
    "FileAccessError",
    "FileLockedError",
    "FileMissingError",
    "FileParseError",
    "FileReadOnlyError",
    "FileServiceError",
    "to_file_service_error",
]
