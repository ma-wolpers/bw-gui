"""The app context of ``bw_gui.files``: who the app is and its current export settings.

``configure_app`` is called once in the app's composition root, before any worker
thread starts (``FILE_SERVICE_CONTRACT.md``, "App context"). Reading and writing files
needs no context; only exports and their follow-up actions (open the PDF, show the
folder) do.

Export settings are an immutable snapshot (``ExportSettings``). Only
:func:`apply_export_settings` swaps it, as a whole, so an export that read the snapshot
at its start never sees half of a change. The app's own settings store stays the only
source of the raw values; nothing here persists anything.

GRENZE: One context per process (single-process assumption, as in every bw-gui app).
Several apps in one process (``bw_gui.hosting.ModuleHost``) share it by turns: the host
saves the context of the module it hides (:func:`context_state`) and restores the one
of the module it shows (:func:`restore_context_state`), so the context follows the
active module (``MODULE_HOST_CONTRACT.md``, invariant 4).
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .export_settings import ExportSettings, export_settings_from

__all__ = [
    "AppContext",
    "ContextState",
    "ExternalOpener",
    "app_context",
    "apply_export_settings",
    "configure_app",
    "context_state",
    "current_export_settings",
    "reset_app_context",
    "restore_context_state",
]


class ExternalOpener(Protocol):
    """Opens files and folders in other programs (``files._external_open``; tests record)."""

    def open_document(self, path: Path) -> None:
        """Open *path* with the program the system assigns to it."""

    def open_folder(self, path: Path) -> None:
        """Show the folder *path* in the file manager."""

    def reveal(self, path: Path) -> None:
        """Show the folder of *path* in the file manager with *path* selected."""


@dataclass(frozen=True)
class AppContext:
    """Identity of the running app for the file layer.

    Attributes:
        app_id: Short app name (log and message prefix), e.g. ``"Kursplaner"``.
        export_kinds: Content kinds the app exports (``"pdf"``, ``"csv"``, ``"png"`` ...);
            ``"pdf"`` obliges the app to offer the export settings fields.
        external_opener: Replaces the system opener (tests); ``None`` = system.
    """

    app_id: str
    export_kinds: frozenset[str]
    external_opener: ExternalOpener | None = None


_LOCK = threading.Lock()
_context: AppContext | None = None
_settings: ExportSettings = ExportSettings()


def configure_app(
    app_id: str, export_kinds: Iterable[str], *, external_opener: ExternalOpener | None = None
) -> AppContext:
    """Set the app context (composition root, before workers start); returns it.

    A second call replaces the context (an app that rebuilds its window, tests). The
    export settings are left as they are.

    Raises:
        ValueError: *app_id* is empty or a kind is not a non-empty lower-case string.
    """
    global _context
    if not app_id or not app_id.strip():
        raise ValueError("app_id must be a non-empty string")
    kinds = frozenset(export_kinds)
    bad = sorted(repr(kind) for kind in kinds if not isinstance(kind, str) or not kind or kind != kind.lower())
    if bad:
        raise ValueError(f"export kinds must be non-empty lower-case strings: {', '.join(bad)}")
    context = AppContext(app_id=app_id.strip(), export_kinds=kinds, external_opener=external_opener)
    with _LOCK:
        _context = context
    return context


def app_context() -> AppContext:
    """The configured context.

    Raises:
        RuntimeError: ``configure_app`` was not called (a wiring error of the app).
    """
    context = _context
    if context is None:
        raise RuntimeError("bw_gui.files: configure_app() was not called in the composition root")
    return context


def apply_export_settings(raw: Mapping[str, object] | None) -> ExportSettings:
    """Normalize the stored raw values *raw* and swap the snapshot; returns the new one.

    Call at start and after every settings commit. Safe from any thread.
    """
    global _settings
    settings = export_settings_from(raw)
    with _LOCK:
        _settings = settings
    return settings


def current_export_settings() -> ExportSettings:
    """The current snapshot (defaults until :func:`apply_export_settings` ran)."""
    return _settings


@dataclass(frozen=True)
class ContextState:
    """Saved app context plus export settings snapshot (see :func:`context_state`).

    Attributes:
        app: The configured context, ``None`` if ``configure_app`` was not called.
        settings: The export settings snapshot at the time of saving.
    """

    app: AppContext | None
    settings: ExportSettings


def context_state() -> ContextState:
    """Save the current context and settings as one value (for a host switching modules)."""
    with _LOCK:
        return ContextState(_context, _settings)


def restore_context_state(state: ContextState) -> None:
    """Make *state* current again, context and settings in one step (counterpart of :func:`context_state`).

    An export that already read its snapshot keeps it; only later reads see *state*.
    """
    global _context, _settings
    with _LOCK:
        _context, _settings = state.app, state.settings


def reset_app_context() -> None:
    """Forget context and settings (test isolation only; apps never call this)."""
    global _context, _settings
    with _LOCK:
        _context = None
        _settings = ExportSettings()
