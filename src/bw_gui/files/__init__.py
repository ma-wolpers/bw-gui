"""``bw_gui.files``: the one file-system layer of all bw-gui apps (Prinzip F).

Tk-free: no module here imports ``tkinter`` or a Tk-bound bw-gui package, so the layer
works in worker threads, CLIs and without a display (``tests/test_files_tk_free.py``).
Contract: ``docs/FILE_SERVICE_CONTRACT.md``.

"""

from __future__ import annotations

from .context import (
    AppContext,
    ExternalOpener,
    app_context,
    apply_export_settings,
    configure_app,
    current_export_settings,
)
from .errors import (
    ExportFailedError,
    ExternalOpenError,
    ExternalProgramError,
    FileAccessError,
    FileAlreadyExistsError,
    FileLockedError,
    FileMissingError,
    FileParseError,
    FileReadOnlyError,
    FileServiceError,
    ProgramTimeoutError,
    to_file_service_error,
)
from . import query
from ._external_open import open_folder, open_with_default_app, reveal_in_file_manager
from ._export_model import (
    BatchItem,
    BroadExpectedError,
    Container,
    ExportArtifact,
    ExportFailure,
    ExportResult,
    ExportSkipped,
    OnItemFailure,
    PostExportOutcome,
)
from .assets import AssetRoot
from .export import ExportService
from .export_settings import ExportSettings, normalize_export_settings
from .locks import ProcessLock, held_elsewhere, remove_stale, try_acquire
from .logs import rotating_handler
from .metadata import (
    FileStatus,
    create_new_file,
    file_status,
    flush_file,
    set_creation_time,
    set_times,
    transfer_attributes,
)
from .ops import copy_file, delete_empty_dir, delete_file, delete_tree, ensure_dir, move, set_hidden, set_readonly
from .paths import AppPaths
from .process import ProgramResult, run_program
from .query import Entry, file_entry, find_files, list_entries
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
    bytes_writer,
    open_append_stream,
)

__all__ = [
    "AppContext",
    "AppPaths",
    "AssetRoot",
    "BatchItem",
    "BroadExpectedError",
    "Container",
    "Entry",
    "ExportArtifact",
    "ExportFailedError",
    "ExportFailure",
    "ExportResult",
    "ExportService",
    "ExportSettings",
    "ExportSkipped",
    "ExternalOpenError",
    "ExternalProgramError",
    "ExternalOpener",
    "FileAccessError",
    "FileAlreadyExistsError",
    "FileLockedError",
    "FileMissingError",
    "FileParseError",
    "FileReadOnlyError",
    "FileServiceError",
    "FileStatus",
    "OnExisting",
    "OnItemFailure",
    "PostExportOutcome",
    "ProcessLock",
    "ProgramResult",
    "ProgramTimeoutError",
    "app_context",
    "apply_export_settings",
    "atomic_output_path",
    "atomic_write_bytes",
    "atomic_write_json",
    "atomic_write_text",
    "bytes_writer",
    "configure_app",
    "copy_file",
    "create_new_file",
    "current_export_settings",
    "delete_empty_dir",
    "delete_file",
    "delete_tree",
    "ensure_dir",
    "file_entry",
    "file_status",
    "find_files",
    "flush_file",
    "held_elsewhere",
    "list_entries",
    "move",
    "normalize_export_settings",
    "open_append_stream",
    "open_folder",
    "open_with_default_app",
    "query",
    "read_bytes",
    "read_json",
    "read_json_or_default",
    "read_or_default",
    "read_parsed",
    "read_text",
    "read_text_or_default",
    "remove_stale",
    "reveal_in_file_manager",
    "rotating_handler",
    "run_program",
    "scratch_dir",
    "scratch_file",
    "set_creation_time",
    "set_hidden",
    "set_readonly",
    "set_times",
    "to_file_service_error",
    "transfer_attributes",
    "try_acquire",
]
