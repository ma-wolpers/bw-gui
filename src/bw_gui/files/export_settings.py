"""Export settings of every PDF app: keys, values, defaults and normalization (Tk-free).

Decision 48 of the bw-gui plan: the export settings follow the pattern of the text
field font (``bw_gui.dialogs.text_font_settings``). This module is the single source of
keys, values and defaults; ``bw_gui.dialogs.export_settings`` (4.1g) builds the settings
fields from it. Apps store the raw values in their own store (``None`` = not set) and
call ``files.context.apply_export_settings`` at start and after a settings commit.

Defaults (decisions 44/46): PDFs open after the export; a locked target **blocks** the
export with a warning (``"error"``). Writing "Name (neu).pdf" instead is a different
file than the one asked for and happens only after the user explicitly chose
``"alternate_name"``. Blattwerk's key ``export_locked_target_policy`` and its values are
kept, so a stored choice stays valid without migration.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

__all__ = [
    "DEFAULT_LOCKED_TARGET_POLICY",
    "DEFAULT_OPEN_AFTER_EXPORT",
    "LOCKED_TARGET_POLICIES",
    "LOCKED_TARGET_POLICY_KEY",
    "LOCK_POLICY_ALTERNATE",
    "LOCK_POLICY_ERROR",
    "OPEN_AFTER_EXPORT_KEY",
    "PDF_KIND",
    "ExportSettings",
    "export_settings_from",
    "export_settings_required",
    "normalize_export_settings",
]

PDF_KIND = "pdf"
"""The export kind the settings are about: only a PDF is opened afterwards, and only an app
declaring it offers the fields (and with them the choice of the locked-target behaviour)."""

OPEN_AFTER_EXPORT_KEY = "export_open_after"
LOCKED_TARGET_POLICY_KEY = "export_locked_target_policy"

LOCK_POLICY_ERROR = "error"
LOCK_POLICY_ALTERNATE = "alternate_name"
LOCKED_TARGET_POLICIES = (LOCK_POLICY_ERROR, LOCK_POLICY_ALTERNATE)

DEFAULT_OPEN_AFTER_EXPORT = True
DEFAULT_LOCKED_TARGET_POLICY = LOCK_POLICY_ERROR


def export_settings_required(export_kinds: Iterable[str]) -> bool:
    """Whether an app with *export_kinds* must offer the export settings fields.

    The one rule behind three places: ``testing.check_export_settings_offered`` (the app
    offers both fields), ``ExportService`` (only a PDF is opened afterwards) and
    ``dialogs.export_feedback.export_error_text`` (a locked target points to the setting
    only where the user can find it). An app without PDF export keeps the defaults, so
    a locked target always blocks there.

    Example:
        >>> export_settings_required({"png"}), export_settings_required(["csv", "pdf"])
        (False, True)
    """
    return PDF_KIND in set(export_kinds)


@dataclass(frozen=True)
class ExportSettings:
    """Immutable snapshot of the export settings; an export reads it once at its start.

    Attributes:
        open_after_export: Open a written PDF (or its folder) afterwards.
        locked_target_policy: ``"error"`` (block with a warning) or ``"alternate_name"``.
    """

    open_after_export: bool = DEFAULT_OPEN_AFTER_EXPORT
    locked_target_policy: str = DEFAULT_LOCKED_TARGET_POLICY

    def __post_init__(self) -> None:
        """Reject an unknown policy (normalize raw values with :func:`export_settings_from`)."""
        if self.locked_target_policy not in LOCKED_TARGET_POLICIES:
            raise ValueError(f"unknown locked_target_policy: {self.locked_target_policy!r}")


def normalize_export_settings(raw: Mapping[str, object] | None) -> dict[str, object]:
    """Turn stored raw values into both keys with valid values.

    Args:
        raw: Any mapping holding :data:`OPEN_AFTER_EXPORT_KEY` and
            :data:`LOCKED_TARGET_POLICY_KEY` (other keys are ignored). A missing key,
            ``None``, a non-``bool`` "open" value or an unknown policy gives the default;
            ``None`` for the whole mapping is allowed.

    Returns:
        ``{OPEN_AFTER_EXPORT_KEY: bool, LOCKED_TARGET_POLICY_KEY: str}``, ready as
        ``initial_values`` of the settings dialog.

    Example:
        >>> normalize_export_settings({"export_locked_target_policy": "kaputt"})
        {'export_open_after': True, 'export_locked_target_policy': 'error'}
    """
    values = raw or {}
    open_after = values.get(OPEN_AFTER_EXPORT_KEY)
    policy = values.get(LOCKED_TARGET_POLICY_KEY)
    return {
        OPEN_AFTER_EXPORT_KEY: open_after if isinstance(open_after, bool) else DEFAULT_OPEN_AFTER_EXPORT,
        LOCKED_TARGET_POLICY_KEY: policy if policy in LOCKED_TARGET_POLICIES else DEFAULT_LOCKED_TARGET_POLICY,
    }


def export_settings_from(raw: Mapping[str, object] | None) -> ExportSettings:
    """The :class:`ExportSettings` snapshot for the raw values *raw* (normalized first)."""
    values = normalize_export_settings(raw)
    return ExportSettings(
        open_after_export=bool(values[OPEN_AFTER_EXPORT_KEY]),
        locked_target_policy=str(values[LOCKED_TARGET_POLICY_KEY]),
    )
