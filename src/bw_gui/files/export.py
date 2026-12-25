"""``ExportService``: every export of every app, single file or batch (Rev. 7 contract + F13).

One item runs through one pipeline (``_export_one``), whether alone or in a batch:

1. **Before rendering** the target is resolved against the locked-target setting
   (``prepare_target``): a file open in another program blocks with ``FileLockedError``
   under ``"error"`` (default) or moves to "Name (neu).pdf" under ``"alternate_name"``.
2. The writer renders into the hidden temp next to the target.
3. Publishing retries a lock that appears during the build (``publish_temp`` through
   ``_lock_retry``: 4 × 0.25 s, Blattwerk's values, now for every write); then, only
   under ``"alternate_name"``, the alternate names.

Errors become results, not exceptions: ``FileServiceError`` → ``file_service``,
``OSError`` → ``io``, a declared ``expected_errors`` class → ``declared_format``. A
``REFUSE`` conflict at commit is ``ExportSkipped("exists_refused")``. Everything else is a
programming error: the item is rolled back and the exception propagates (in a batch
with a note naming the item). The settings snapshot is read once per export.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from . import _cleanup, _external_open, _platform_ops, context, query
from ._export_model import (
    BatchItem,
    BroadExpectedError,
    Container,
    ExpectedError,
    ExportArtifact,
    ExportFailure,
    ExportResult,
    ExportSkipped,
    OnItemFailure,
    PostExportOutcome,
    check_batch_name,
    check_expected_errors,
)
from .errors import FileAlreadyExistsError, FileLockedError, FileServiceError
from .ops import delete_empty_dir
from .export_settings import LOCK_POLICY_ALTERNATE, PDF_KIND, ExportSettings
from .write import OnExisting, ensure_parent, publish_temp, temp_name_for

LOGGER = logging.getLogger("bw_gui.files")
ALTERNATE_NAME_MARK = "neu"
MAX_ALTERNATE_NAMES = 50
_ALTERNATE_MARK = re.compile(rf" \({ALTERNATE_NAME_MARK}(?: \d+)?\)$")

Outcome = ExportArtifact | ExportFailure | ExportSkipped


def alternate_target_names(target: Path) -> list[Path]:
    """``Name (neu).pdf``, ``Name (neu 2).pdf`` ... up to ``MAX_ALTERNATE_NAMES``.

    An existing ``(neu)``/``(neu n)`` mark is stripped first, so an already redirected
    path never becomes ``Name (neu) (neu).pdf`` (Blattwerk ``export_path_guardrails``).

    Example:
        >>> [p.name for p in alternate_target_names(Path("A (neu).pdf"))[:2]]
        ['A (neu).pdf', 'A (neu 2).pdf']
    """
    stem = _ALTERNATE_MARK.sub("", target.stem)
    names = [f"{stem} ({ALTERNATE_NAME_MARK}){target.suffix}"]
    names += [f"{stem} ({ALTERNATE_NAME_MARK} {n}){target.suffix}" for n in range(2, MAX_ALTERNATE_NAMES + 1)]
    return [target.with_name(name) for name in names]


class ExportService:
    """Exports for one app context (``configure_app``); safe to create per export."""

    def __init__(self, app: context.AppContext | None = None, *, is_locked: Callable[[Path], bool] | None = None):
        """Bind the app context (default: the configured one) and the lock probe.

        Args:
            app: The app context; ``None`` uses ``context.app_context()``.
            is_locked: Lock probe (tests); default ``_platform_ops.is_locked``.
        """
        self.app = app or context.app_context()
        self._is_locked = is_locked or _platform_ops.is_locked

    # --- single file ------------------------------------------------------------------

    def prepare_target(self, target: Path, settings: ExportSettings | None = None) -> Path:
        """Resolve *target* against the locked-target setting, before anything is rendered.

        Raises:
            FileLockedError: Locked and the setting is ``"error"``, or no alternate is free.
        """
        target = Path(target)
        settings = settings or context.current_export_settings()
        if not self._is_locked(target):
            return target
        if settings.locked_target_policy == LOCK_POLICY_ALTERNATE:
            for candidate in alternate_target_names(target):
                if not self._is_locked(candidate):
                    return candidate
        raise FileLockedError(f"Die Datei „{target.name}“ ist noch in einem anderen Programm geöffnet.", path=target)

    def export_file(
        self,
        kind: str,
        target: Path,
        writer: Callable[[Path], None],
        *,
        on_existing: OnExisting,
        container: Container = Container.FILE,
        post_action: bool = True,
        expected_errors: Iterable[ExpectedError] = (),
    ) -> ExportResult:
        """Export one file: ``writer(temp_path)`` renders, the service publishes.

        Args:
            kind: Content kind; must be one of the app's ``export_kinds``.
            target: The file the user asked for.
            writer: Writes the complete file to the path it is given.
            on_existing: ``REPLACE`` or ``REFUSE`` (required).
            container: ``FILE`` or ``ZIP`` (a ZIP holding *kind* content).
            post_action: ``False`` never opens anything afterwards.
            expected_errors: Exceptions of *writer* that mean "bad content".

        Raises:
            ValueError: Undeclared *kind* or misused *expected_errors*.
        """
        expected = self._check(kind, expected_errors)
        settings = context.current_export_settings()
        outcome = self._export_one(kind, Path(target), writer, container, on_existing, settings, expected)
        result = _result([outcome])
        action = "reveal" if container is Container.ZIP else "open_document"
        return _with_post(result, self._post(result, kind, settings, post_action, action, None))

    def post_action_for(self, artifact: ExportArtifact) -> PostExportOutcome:
        """Run the post-export action for *artifact*, by the same rules as ``export_file``.

        For an app that publishes with ``post_action=False`` inside a larger operation
        and only afterwards knows whether the user asked for exactly this file. Blattwerk:
        its core publishes every export, but only the GUI's single export opens the PDF;
        a multi-export that renders into a temp folder must not open anything.

        Reads the settings snapshot now (``current_export_settings``); ``FILE`` opens the
        document, ``ZIP`` reveals it, only for ``kind == "pdf"`` and with the setting on.

        Args:
            artifact: What ``export_file`` returned (``result.artifacts[0]``).

        Returns:
            The outcome, as in ``ExportResult.post_export``; a failing opener is its
            ``error``, never raised.
        """
        settings = context.current_export_settings()
        action = "reveal" if artifact.container is Container.ZIP else "open_document"
        return self._post(_result([artifact]), artifact.kind, settings, True, action, None)

    # --- batch ------------------------------------------------------------------------

    def export_batch(
        self,
        kind: str,
        target_dir: Path,
        items: Sequence[BatchItem],
        *,
        on_existing: OnExisting,
        on_item_failure: OnItemFailure,
        preflight: bool = False,
        post_action: bool = True,
        expected_errors: Iterable[ExpectedError] = (),
    ) -> ExportResult:
        """Export several files into *target_dir*; each item is atomic, there is no batch rollback.

        Names are checked first (``ValueError``), duplicates always (then nothing is
        written), the targets optionally (*preflight*: existence and access, no writing).
        An item name may carry one subfolder (``"Anna/Anna.pdf"``); the service creates
        it and removes the subfolders it created itself again if they stay empty (an item
        failed or was skipped). *post_action* opens *target_dir*, not a subfolder.

        Raises:
            ValueError: Undeclared *kind*, misused *expected_errors*, or a bad item name.
        """
        expected = self._check(kind, expected_errors)
        for item in items:
            check_batch_name(item.name)
        settings = context.current_export_settings()
        target_dir = Path(target_dir)
        targets = [target_dir / item.name for item in items]
        new_folders = _new_subfolders(target_dir, targets)
        outcomes = _duplicates(targets) or (self._preflight(targets, on_existing, settings) if preflight else None)
        if outcomes is None:
            outcomes = []
            stopped = False
            for item, target in zip(items, targets):
                if stopped:
                    outcomes.append(ExportSkipped(target, "stopped_after_failure"))
                    continue
                try:
                    outcome = self._export_one(kind, target, item.writer, Container.FILE, on_existing, settings, expected)
                except BaseException as error:
                    error.add_note(f"Export-Stapel: Element „{item.name}“")
                    raise
                outcomes.append(outcome)
                stopped = isinstance(outcome, ExportFailure) and on_item_failure is OnItemFailure.STOP
            _remove_empty_folders(new_folders)
        result = _result(outcomes)
        return _with_post(result, self._post(result, kind, settings, post_action, "open_folder", target_dir))

    # --- internals --------------------------------------------------------------------

    def _check(self, kind: str, expected_errors: Iterable[ExpectedError]) -> tuple[ExpectedError, ...]:
        if kind not in self.app.export_kinds:
            raise ValueError(f"export kind {kind!r} is not declared in configure_app({self.app.app_id!r}, ...)")
        return check_expected_errors(expected_errors)

    def _export_one(self, kind, target, writer, container, on_existing, settings, expected) -> Outcome:
        try:
            resolved = self.prepare_target(target, settings) if on_existing is OnExisting.REPLACE else target
            ensure_parent(resolved)
        except FileServiceError as error:
            return ExportFailure(target, "preflight", "file_service", error)
        temp = temp_name_for(resolved)
        stage = "write"
        try:
            writer(temp)
            stage = "commit"
            published = self._publish(temp, resolved, on_existing, settings)
        except BaseException as error:
            _cleanup.remove_file(temp, failure=error, clear_readonly=True)
            if isinstance(error, FileAlreadyExistsError):
                return ExportSkipped(target, "exists_refused")
            category = _classify(error, expected)
            if category is None:
                raise
            return ExportFailure(target, stage, category, error)
        return ExportArtifact(published, kind, container)

    def _publish(self, temp: Path, target: Path, on_existing: OnExisting, settings: ExportSettings) -> Path:
        candidates = [target]
        if on_existing is OnExisting.REPLACE and settings.locked_target_policy == LOCK_POLICY_ALTERNATE:
            candidates += [c for c in alternate_target_names(target) if c != target]
        for candidate in candidates:
            try:
                publish_temp(temp, candidate, on_existing)  # retries a short lock itself
                return candidate
            except FileLockedError as locked:
                last = locked
        raise last

    def _preflight(self, targets: list[Path], on_existing: OnExisting, settings: ExportSettings):
        existing = []
        for target in targets:
            try:
                present = query.file_entry(target) is not None
                if present and on_existing is OnExisting.REPLACE:
                    self.prepare_target(target, settings)
            except FileServiceError as error:
                failure = ExportFailure(target, "preflight", "file_service", error)
                return [failure] + [ExportSkipped(t, "preflight_failed") for t in targets]
            if present:
                existing.append(target)
        if existing and on_existing is OnExisting.REFUSE:
            return [ExportSkipped(t, "exists_refused" if t in existing else "preflight_conflict") for t in targets]
        return None

    def _post(self, result, kind, settings, enabled, action, folder) -> PostExportOutcome:
        target = folder if action == "open_folder" else (result.artifacts[0].path if result.artifacts else None)
        reason = (
            "disabled" if not enabled
            else "no_artifact" if not result.artifacts
            else "not_pdf" if kind != PDF_KIND
            else "setting_off" if not settings.open_after_export
            else None
        )
        if reason:
            return PostExportOutcome(None, None, skipped_reason=reason)
        run = {
            "open_document": _external_open.open_with_default_app,
            "reveal": _external_open.reveal_in_file_manager,
            "open_folder": _external_open.open_folder,
        }[action]
        try:
            run(target)
        except FileServiceError as error:
            return PostExportOutcome(action, target, error=error)
        return PostExportOutcome(action, target)


def _classify(error: BaseException, expected: tuple[ExpectedError, ...]):
    """``file_service`` > ``io`` > ``declared_format``; ``None`` = programming error."""
    if isinstance(error, FileServiceError):
        return "file_service"
    if isinstance(error, OSError):
        return "io"
    for entry in expected:
        cls = entry.error_class if isinstance(entry, BroadExpectedError) else entry
        if isinstance(error, cls):
            if isinstance(entry, BroadExpectedError):
                LOGGER.warning("Export: %s als Formatfehler gewertet (%s)", type(error).__name__, entry.reason)
            return "declared_format"
    return None


def _new_subfolders(target_dir: Path, targets: list[Path]) -> list[Path]:
    """Subfolders of *target_dir* the batch will create (they do not exist yet), in item order."""
    folders = dict.fromkeys(t.parent for t in targets if t.parent != target_dir)
    return [folder for folder in folders if query.file_entry(folder) is None]


def _remove_empty_folders(folders: list[Path]) -> None:
    """Remove the batch's own subfolders that stayed empty; a folder with content stays, errors are logged."""
    for folder in folders:
        try:
            delete_empty_dir(folder, missing_ok=True)
        except FileServiceError as error:
            LOGGER.warning("Export: leerer Unterordner %s nicht entfernt: %s", folder, error)


def _duplicates(targets: list[Path]):
    """All-skipped outcomes if two targets collide (win32: case-insensitive), else ``None``.

    Compares the whole path below the batch folder, so ``10a/Anna.pdf`` and
    ``10b/Anna.pdf`` are different targets.
    """
    key = (lambda p: str(p).casefold()) if sys.platform == "win32" else (lambda p: str(p))
    counts: dict[str, int] = {}
    for target in targets:
        counts[key(target)] = counts.get(key(target), 0) + 1
    if all(count == 1 for count in counts.values()):
        return None
    return [ExportSkipped(t, "duplicate_name" if counts[key(t)] > 1 else "batch_rejected") for t in targets]


def _result(outcomes: Sequence[Outcome]) -> ExportResult:
    return ExportResult(
        artifacts=tuple(o for o in outcomes if isinstance(o, ExportArtifact)),
        failures=tuple(o for o in outcomes if isinstance(o, ExportFailure)),
        skipped=tuple(o for o in outcomes if isinstance(o, ExportSkipped)),
    )


def _with_post(result: ExportResult, post: PostExportOutcome) -> ExportResult:
    return ExportResult(result.artifacts, result.failures, result.skipped, post)
