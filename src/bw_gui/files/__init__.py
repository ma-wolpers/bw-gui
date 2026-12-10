"""``bw_gui.files``: the one file-system layer of all bw-gui apps (Prinzip F).

Tk-free: no module here imports ``tkinter`` or a Tk-bound bw-gui package, so the layer
works in worker threads, CLIs and without a display (``tests/test_files_tk_free.py``).
Contract: ``docs/FILE_SERVICE_CONTRACT.md``.

BAUSTELLE: Queries, operations, assets, the app context, external opening and exports
follow in bw-gui plan steps 4.1c-4.1f.
"""

from __future__ import annotations

from .errors import (
    ExportFailedError,
    ExternalOpenError,
    FileAccessError,
    FileAlreadyExistsError,
    FileLockedError,
    FileMissingError,
    FileParseError,
    FileReadOnlyError,
    FileServiceError,
    to_file_service_error,
)
from .paths import AppPaths
from .read import (
    read_bytes,
    read_json,
    read_json_or_default,
    read_or_default,
    read_parsed,
    read_text,
    read_text_or_default,
)
from .temp import scratch_dir, scratch_file
from .write import (
    OnExisting,
    atomic_output_path,
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_text,
    open_append_stream,
)

__all__ = [
    "AppPaths",
    "ExportFailedError",
    "ExternalOpenError",
    "FileAccessError",
    "FileAlreadyExistsError",
    "FileLockedError",
    "FileMissingError",
    "FileParseError",
    "FileReadOnlyError",
    "FileServiceError",
    "OnExisting",
    "atomic_output_path",
    "atomic_write_bytes",
    "atomic_write_json",
    "atomic_write_text",
    "open_append_stream",
    "read_bytes",
    "read_json",
    "read_json_or_default",
    "read_or_default",
    "read_parsed",
    "read_text",
    "read_text_or_default",
    "scratch_dir",
    "scratch_file",
    "to_file_service_error",
]
