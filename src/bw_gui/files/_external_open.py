"""Opening files and folders in other programs (``FILE_SERVICE_CONTRACT.md``, "External opening").

Three actions, one entry each:

* :func:`open_with_default_app` -- the program the system assigns (PDF viewer ...).
* :func:`open_folder` -- the folder in the file manager.
* :func:`reveal_in_file_manager` -- the folder with the file selected.

Spike 2026-12-10 (Windows 11):

* ``os.startfile`` returns after ~350 ms without waiting for the viewer; nothing blocks.
* Explorer's selection works only as the command line ``explorer /select,"<path>"``.
  Passed as an argument list (``["explorer", "/select,<path>"]``) Explorer opens
  "Documents" without a selection for paths with spaces or brackets. Explorer exits
  with code 1 even on success, so its exit code is ignored (the process is not waited
  for at all).

All three go through the app's ``ExternalOpener`` (``configure_app(...,
external_opener=...)``); without one, :class:`SystemOpener` is used. Tests replace it
with ``bw_gui.testing.external_open.RecordingOpener``; the autouse safety net in the
same module makes any test that would reach :class:`SystemOpener` fail instead of
opening a real window.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import context
from .errors import ExternalOpenError, FileMissingError, FileServiceError

__all__ = ["SystemOpener", "open_folder", "open_with_default_app", "reveal_command", "reveal_in_file_manager"]


def reveal_command(path: Path) -> str:
    """The Windows command line that shows *path* selected in Explorer (spike-verified form)."""
    return f'explorer /select,"{Path(path)}"'


def _launch(arguments: list[str] | str) -> None:
    """Start a helper program without waiting (its exit code is never read)."""
    subprocess.Popen(arguments, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _open_with_system(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 -- the one place that opens with the default app
    elif sys.platform == "darwin":
        _launch(["open", str(path)])
    else:
        _launch(["xdg-open", str(path)])


class SystemOpener:
    """The real ``ExternalOpener`` of the operating system."""

    def open_document(self, path: Path) -> None:
        """Open *path* with the program the system assigns to its type."""
        _open_with_system(path)

    def open_folder(self, path: Path) -> None:
        """Show the folder *path* in the file manager."""
        _open_with_system(path)

    def reveal(self, path: Path) -> None:
        """Show the folder of *path* with *path* selected (other systems: just the folder)."""
        if sys.platform == "win32":
            _launch(reveal_command(path))
        elif sys.platform == "darwin":
            _launch(["open", "-R", str(path)])
        else:
            _launch(["xdg-open", str(Path(path).parent)])


def _system_opener() -> SystemOpener:
    """The fallback opener (replaced by the test safety net)."""
    return SystemOpener()


def _current_opener():
    try:
        configured = context.app_context().external_opener
    except RuntimeError:
        configured = None
    return configured if configured is not None else _system_opener()


def _run(action: str, path: Path, *, folder: bool) -> None:
    path = Path(path)
    if not (path.is_dir() if folder else path.exists()):
        kind = "Der Ordner" if folder else "Die Datei"
        raise FileMissingError(f"{kind} „{path.name or path}“ wurde nicht gefunden.", path=path)
    try:
        getattr(_current_opener(), action)(path)
    except FileServiceError:
        raise
    except OSError as error:
        raise ExternalOpenError(
            f"„{path.name or path}“ konnte nicht geöffnet werden: {error.strerror or error}", path=path
        ) from error


def open_with_default_app(path: Path) -> None:
    """Open the existing file *path* with its default program; returns at once.

    Raises:
        FileMissingError: *path* does not exist.
        ExternalOpenError: The system could not start a program for it.
    """
    _run("open_document", path, folder=False)


def open_folder(path: Path) -> None:
    """Show the existing folder *path* in the file manager.

    Raises:
        FileMissingError: The folder does not exist.
        ExternalOpenError: The file manager could not be started.
    """
    _run("open_folder", path, folder=True)


def reveal_in_file_manager(path: Path) -> None:
    """Show the folder of the existing file *path* with the file selected.

    Raises:
        FileMissingError: *path* does not exist.
        ExternalOpenError: The file manager could not be started.
    """
    _run("reveal", path, folder=False)
