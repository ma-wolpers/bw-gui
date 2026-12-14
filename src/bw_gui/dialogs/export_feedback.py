"""German user texts around an export, shared by every app using ``files.export``.

The file service already words its errors for the user (each names the file). This
module adds what only the UI side knows:

* :func:`export_error_text` -- the message for a failed export; a locked target with
  the setting „Fehler melden“ also says how to get past it (close the file, or -- in
  an app that offers the field -- choose the other option in the settings; 44/46).
* :func:`published_elsewhere_text` -- the notice that the file went to „Name (neu)“
  because the target was open. Writing another file than asked for is never silent,
  even after the user chose it.
* :func:`post_export_error_text` -- the file was written, but opening it failed.

All functions are pure (no Tk), so apps can test their wording without a window.
"""

from __future__ import annotations

from pathlib import Path

from bw_gui.files import FileLockedError, FileServiceError, PostExportOutcome, app_context, current_export_settings
from bw_gui.files.export_settings import LOCK_POLICY_ALTERNATE, LOCK_POLICY_ERROR, export_settings_required

from .export_settings import DEFAULT_LOCKED_TARGET_LABEL, locked_target_policy_label

__all__ = [
    "export_error_text",
    "post_export_error_text",
    "published_elsewhere_text",
]


def export_error_text(
    error: BaseException,
    *,
    lock_label: str = DEFAULT_LOCKED_TARGET_LABEL,
    policy: str | None = None,
    setting_offered: bool | None = None,
) -> str:
    """The message for an export that failed with *error*.

    Args:
        error: The exception from ``prepare_target``/``export_*`` or
            ``ExportResult.raise_on_failure`` (its ``__cause__`` is looked at too).
        lock_label: Label of the locked-target field as the app shows it
            (``export_settings_fields(lock_label=...)``).
        policy: The locked-target setting in force; ``None`` reads the current
            snapshot. Only with ``"error"`` does the text point to the other option --
            with ``"alternate_name"`` every alternate name was locked as well.
        setting_offered: Whether the app offers the locked-target field; ``None``
            derives it from the configured app (``export_settings_required`` of its
            export kinds). Without the field (e.g. an app exporting only PNG) the text
            only says to close the file -- it never points to a setting that is not there.

    Returns:
        The file service's own message for a ``FileServiceError``; for a locked target
        plus the way out. Any other exception gives a generic sentence with its text.

    Raises:
        RuntimeError: *setting_offered* is ``None`` and ``configure_app`` was not called.

    Example:
        >>> from bw_gui.files.errors import FileLockedError
        >>> locked = FileLockedError("Die Datei „a.pdf“ ist noch geöffnet.")
        >>> print(export_error_text(locked, policy="error", setting_offered=True))
        Die Datei „a.pdf“ ist noch geöffnet.
        Schließe sie und exportiere erneut, oder stelle in den Einstellungen „Gesperrte Zieldatei“ auf „Als ‚Name (neu)‘ speichern“.
        >>> print(export_error_text(locked, policy="error", setting_offered=False))
        Die Datei „a.pdf“ ist noch geöffnet.
        Schließe sie und exportiere erneut.
    """
    locked = _locked_error(error)
    if locked is not None:
        active = policy if policy is not None else current_export_settings().locked_target_policy
        if setting_offered is None:
            setting_offered = export_settings_required(app_context().export_kinds)
        if active == LOCK_POLICY_ERROR and not setting_offered:
            return f"{locked}\nSchließe sie und exportiere erneut."
        if active == LOCK_POLICY_ERROR:
            other = locked_target_policy_label(LOCK_POLICY_ALTERNATE)
            return (
                f"{locked}\nSchließe sie und exportiere erneut, oder stelle in den Einstellungen "
                f"„{lock_label}“ auf „{other}“."
            )
        return f"{locked}\nAuch die Ausweichnamen sind gesperrt. Schließe die Datei und exportiere erneut."
    if isinstance(error, FileServiceError):
        return str(error)
    return f"Der Export ist fehlgeschlagen: {error}"


def published_elsewhere_text(requested: Path | str, published: Path | str) -> str | None:
    """The notice for a file written under another name than *requested*, else ``None``.

    Args:
        requested: The target the user asked for.
        published: ``ExportArtifact.path`` (where the service actually wrote).

    Returns:
        ``None`` if both are the same file; otherwise a sentence naming both, e.g.
        „„Blatt.pdf“ war geöffnet. Gespeichert als „Blatt (neu).pdf“.“
    """
    requested_path, published_path = Path(requested), Path(published)
    if requested_path == published_path:
        return None
    return f"„{requested_path.name}“ war geöffnet. Gespeichert als „{published_path.name}“."


def post_export_error_text(outcome: PostExportOutcome | None) -> str | None:
    """The message for a post-export action (open/reveal) that failed, else ``None``.

    The export itself succeeded in that case; the text says so, so nobody exports twice.

    Args:
        outcome: ``ExportResult.post_export``.

    Returns:
        ``None`` without an outcome or without an error; else e.g. „Gespeichert, aber
        nicht geöffnet: <Meldung des Öffners>“.
    """
    if outcome is None or outcome.error is None:
        return None
    return f"Gespeichert, aber nicht geöffnet: {outcome.error}"


def _locked_error(error: BaseException) -> FileLockedError | None:
    """*error* or its direct ``__cause__`` if it is a ``FileLockedError`` (``raise_on_failure`` chains)."""
    for candidate in (error, error.__cause__):
        if isinstance(candidate, FileLockedError):
            return candidate
    return None
