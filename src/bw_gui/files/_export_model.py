"""Result model and input rules of ``files.export`` (``FILE_SERVICE_CONTRACT.md``, "Exports").

Kept apart from the service so each stays readable: the frozen result types, the
binding ``status`` truth table (Rev. 7), and the two input checks that raise
``ValueError`` before anything is written (batch names, ``expected_errors``).
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Literal

from .errors import ExportFailedError, FileServiceError

Stage = Literal["preflight", "write", "commit"]
Category = Literal["file_service", "io", "declared_format"]
SkipReason = Literal[
    "exists_refused", "preflight_conflict", "preflight_failed", "duplicate_name", "batch_rejected",
    "stopped_after_failure",
]
Status = Literal["success", "partial", "failed", "nothing_written"]
PostAction = Literal["open_document", "reveal", "open_folder"]


class Container(Enum):
    """What one artifact is: a single file, or a ZIP holding the content."""

    FILE = "file"
    ZIP = "zip"


class OnItemFailure(Enum):
    """Batch strategy after a failed item: go on, or skip the rest."""

    CONTINUE = "continue"
    STOP = "stop"


@dataclass(frozen=True)
class ExportArtifact:
    """A committed file. ``path`` is where it was **published** (maybe "Name (neu).pdf")."""

    path: Path
    kind: str
    container: Container


@dataclass(frozen=True)
class ExportFailure:
    """An expected failure for *target* in *stage*, classified by *category*."""

    target: Path
    stage: Stage
    category: Category
    error: Exception


@dataclass(frozen=True)
class ExportSkipped:
    """*target* was deliberately not written (a domain result, never an error)."""

    target: Path
    reason: SkipReason


@dataclass(frozen=True)
class PostExportOutcome:
    """What happened after the export: the action run, or why none ran.

    ``skipped_reason`` is ``"no_artifact"``, ``"not_pdf"``, ``"setting_off"`` or
    ``"disabled"``; ``error`` holds a failure of the action itself.
    """

    action: PostAction | None
    target: Path | None
    skipped_reason: str | None = None
    error: FileServiceError | None = None


@dataclass(frozen=True)
class ExportResult:
    """Everything one export produced."""

    artifacts: tuple[ExportArtifact, ...] = ()
    failures: tuple[ExportFailure, ...] = ()
    skipped: tuple[ExportSkipped, ...] = ()
    post_export: PostExportOutcome | None = None

    @property
    def status(self) -> Status:
        """Binding truth table (Rev. 7): only skipped and nothing failed is ``nothing_written``.

        ``success`` ⇔ a>0, f=0, s=0; ``partial`` ⇔ a>0 and (f>0 or s>0);
        ``failed`` ⇔ a=0, f>0; ``nothing_written`` ⇔ a=0, f=0.
        """
        if self.artifacts:
            return "partial" if self.failures or self.skipped else "success"
        return "failed" if self.failures else "nothing_written"

    def raise_on_failure(self) -> None:
        """Raise ``ExportFailedError`` (chained to the first failure) if anything failed."""
        if not self.failures:
            return
        first = self.failures[0]
        raise ExportFailedError(
            f"Export von „{first.target.name}“ fehlgeschlagen: {first.error}", path=first.target
        ) from first.error


@dataclass(frozen=True)
class BatchItem:
    """One file of a batch: its *name* in the batch folder and its *writer*.

    *name* is a file name (``"Anna.pdf"``) or one subfolder plus file name
    (``"Anna/Anna.pdf"``, one folder per person); see :func:`check_batch_name`.
    """

    name: str
    writer: Callable[[Path], None] = field(repr=False)


@dataclass(frozen=True)
class BroadExpectedError:
    """Declare a builtin exception as an expected format error -- only with a reason.

    For libraries that report bad content as e.g. ``ValueError``. The reason is logged
    whenever an error is classified through it.
    """

    error_class: type[Exception]
    reason: str


ExpectedError = type[Exception] | BroadExpectedError

_WIN_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?$", re.IGNORECASE)
_WIN_FORBIDDEN = set('<>:"|?*')


def check_batch_name(name: str) -> None:
    """Raise ``ValueError`` unless *name* is a file name or one subfolder plus file name.

    ``/`` and ``\\`` both separate the subfolder; at most one subfolder (``"Anna/Anna.pdf"``),
    no drive, not absolute. Each part must be a plain name (consumers clean data names):
    not empty, not ``.``/``..``, no NUL; on Windows also no device name (``CON``, ``COM1``
    ... with any suffix), none of ``<>:"|?*`` and no trailing dot or space.
    """
    parts = name.replace("\\", "/").split("/")
    problem = None
    if Path(name).is_absolute() or Path(name).drive:
        problem = "absolute or with a drive"
    elif len(parts) > 2:
        problem = "more than one subfolder"
    else:
        problem = next((found for found in map(_name_part_problem, parts) if found), None)
    if problem:
        raise ValueError(f"invalid batch file name {name!r}: {problem}")


def _name_part_problem(part: str) -> str | None:
    """Why *part* (folder or file name of a batch name) is not allowed, or ``None``."""
    if not part or part in {".", ".."} or "\0" in part:
        return "empty part, '.', '..' or NUL"
    if sys.platform == "win32":
        if _WIN_RESERVED.match(part):
            return "Windows device name"
        if _WIN_FORBIDDEN & set(part) or any(ord(char) < 32 for char in part):
            return "forbidden character"
        if part.endswith((".", " ")):
            return "trailing dot or space"
    return None


def check_expected_errors(expected: Iterable[ExpectedError]) -> tuple[ExpectedError, ...]:
    """Validate *expected* (misuse protection) and return it as a tuple.

    Rejected (``ValueError``): ``BaseException``/``Exception`` themselves, builtins
    (unless wrapped in :class:`BroadExpectedError` with a reason), and subclasses of
    ``OSError``/``FileServiceError`` (those are classified automatically, never declared).
    """
    checked = []
    for entry in expected:
        broad = isinstance(entry, BroadExpectedError)
        cls = entry.error_class if broad else entry
        if not isinstance(cls, type) or not issubclass(cls, Exception) or cls is Exception:
            raise ValueError(f"expected_errors: {cls!r} is not a specific exception class")
        if issubclass(cls, (OSError, FileServiceError)):
            raise ValueError(f"expected_errors: {cls.__name__} is classified automatically")
        if broad and not entry.reason.strip():
            raise ValueError(f"expected_errors: BroadExpectedError({cls.__name__}) needs a reason")
        if cls.__module__ == "builtins" and not broad:
            raise ValueError(f"expected_errors: builtin {cls.__name__} needs BroadExpectedError(..., reason=...)")
        checked.append(entry)
    return tuple(checked)
