"""Error classes of ``bw_gui.files`` and the one translation from ``OSError``.

``FILE_SERVICE_CONTRACT.md``, "Errors": everything ``files`` raises for a file-system
problem is a :class:`FileServiceError`. It does **not** inherit from ``OSError`` -- an
``except OSError`` in app code cannot swallow it by accident -- and it keeps the original
``OSError`` as ``__cause__``. Each error names the file in a German message the app can
show as it is.

:func:`to_file_service_error` is the only place that maps ``OSError`` to these classes.
A read-only file and a file open in another program both give WinError 5 on Windows
(spike 2026-12-10), so the two are told apart by the file's write protection, not by
the error code.
"""

from __future__ import annotations

from pathlib import Path

from . import _platform_ops

__all__ = [
    "ExportFailedError",
    "ExternalOpenError",
    "FileAccessError",
    "FileAlreadyExistsError",
    "FileLockedError",
    "FileMissingError",
    "FileParseError",
    "FileReadOnlyError",
    "FileServiceError",
    "to_file_service_error",
]


class FileServiceError(Exception):
    """Base of every file-system error raised by ``bw_gui.files``.

    Attributes:
        path: The file or folder concerned (``None`` if there is none).
    """

    def __init__(self, message: str, *, path: Path | str | None = None) -> None:
        """Store *message* (German, for the user) and *path*.

        Args:
            message: Text the app may show unchanged; it names the file.
            path: The file or folder concerned.
        """
        super().__init__(message)
        self.path = Path(path) if path is not None else None


class FileMissingError(FileServiceError):
    """The file or folder does not exist."""


class FileAlreadyExistsError(FileServiceError):
    """The target exists and the operation was told never to overwrite (``REFUSE``)."""


class FileAccessError(FileServiceError):
    """Access was refused (permissions, write protection, a lock)."""


class FileLockedError(FileAccessError):
    """The file is open in another program and cannot be replaced right now."""


class FileReadOnlyError(FileAccessError):
    """The file is write-protected; ``bw_gui.files`` never lifts the protection silently."""


class FileParseError(FileServiceError):
    """The file was read, but its content is not valid for the expected format."""


class ExportFailedError(FileServiceError):
    """An export could not be published to its target."""


class ExternalOpenError(FileServiceError):
    """Opening a file or folder in another program failed."""


class ExternalProgramError(FileServiceError):
    """Another program (``files.process.run_program``) could not be started."""


class ProgramTimeoutError(ExternalProgramError):
    """Another program did not finish in time and was stopped."""


def _quoted(path: Path) -> str:
    return f"„{path.name or path}“"


def to_file_service_error(error: OSError, path: Path | str) -> FileServiceError:
    """Translate *error* raised for *path* into the matching :class:`FileServiceError`.

    The caller raises the result ``from error`` so the ``OSError`` stays the cause.

    Args:
        error: The ``OSError`` raised by the operating system.
        path: The file the operation was about (shown in the message).

    Returns:
        ``FileMissingError`` for a missing file, ``FileAlreadyExistsError`` for an
        existing one (never-overwrite operations); for access errors (classified by
        ``_platform_ops.access_failure``) ``FileReadOnlyError`` when *path* is
        write-protected, ``FileLockedError`` when another program holds it, otherwise
        ``FileAccessError``; any other ``OSError`` becomes a plain ``FileServiceError``.

    Example:
        >>> to_file_service_error(FileNotFoundError(2, "x"), "fehlt.pdf").__class__.__name__
        'FileMissingError'
    """
    target = Path(path)
    if isinstance(error, FileNotFoundError):
        return FileMissingError(f"Die Datei {_quoted(target)} wurde nicht gefunden.", path=target)
    if isinstance(error, FileExistsError):
        return FileAlreadyExistsError(f"Die Datei {_quoted(target)} gibt es schon.", path=target)
    failure = _platform_ops.access_failure(error, target)
    if failure == "readonly":
        return FileReadOnlyError(f"Die Datei {_quoted(target)} ist schreibgeschützt.", path=target)
    if failure == "locked":
        return FileLockedError(f"Die Datei {_quoted(target)} ist noch in einem anderen Programm geöffnet.", path=target)
    if failure == "denied":
        return FileAccessError(f"Kein Zugriff auf {_quoted(target)}.", path=target)
    return FileServiceError(f"Dateifehler bei {_quoted(target)}: {error.strerror or error}", path=target)
