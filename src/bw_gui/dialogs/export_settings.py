"""Ready-made settings fields for the export settings of every PDF app (decision 48).

Same pattern as ``text_font_settings``: keys, values and defaults live only in
``bw_gui.files.export_settings`` (Tk-free); this module adds the visible part --
labels, option labels and the one-sentence explanation of each option. An app only

1. adds :func:`export_settings_fields` to one of its settings sections (where it already
   offers the text field font),
2. stores both values under :data:`OPEN_AFTER_EXPORT_KEY` / :data:`LOCKED_TARGET_POLICY_KEY`
   in its own settings store -- raw values, ``None`` meaning "not set",
3. passes :func:`normalize_export_settings` of the stored values as ``initial_values``
   and calls :func:`apply_export_settings` at start and after a commit.

Neither field is ``live_apply``: an export reads the settings snapshot once at its start
(``FILE_SERVICE_CONTRACT.md``, "App context and export settings"), so applying on commit
is enough. ``testing.check_export_settings_offered`` checks step 1 for every app that
declares the ``"pdf"`` export kind.
"""

from __future__ import annotations

from bw_gui.files.context import apply_export_settings
from bw_gui.files.export_settings import (
    DEFAULT_LOCKED_TARGET_POLICY,
    DEFAULT_OPEN_AFTER_EXPORT,
    LOCK_POLICY_ALTERNATE,
    LOCK_POLICY_ERROR,
    LOCKED_TARGET_POLICIES,
    LOCKED_TARGET_POLICY_KEY,
    OPEN_AFTER_EXPORT_KEY,
    normalize_export_settings,
)

from ._settings_spec import SettingsFieldSpec

__all__ = [
    "DEFAULT_LOCKED_TARGET_LABEL",
    "DEFAULT_OPEN_AFTER_EXPORT_LABEL",
    "LOCKED_TARGET_POLICY_KEY",
    "LOCKED_TARGET_POLICY_LABELS",
    "OPEN_AFTER_EXPORT_KEY",
    "apply_export_settings",
    "export_settings_fields",
    "locked_target_policy_label",
    "normalize_export_settings",
]

DEFAULT_OPEN_AFTER_EXPORT_LABEL = "PDFs nach dem Export automatisch öffnen"
DEFAULT_LOCKED_TARGET_LABEL = "Gesperrte Zieldatei"

# Option labels and explanations, in the order of LOCKED_TARGET_POLICIES.
LOCKED_TARGET_POLICY_LABELS: dict[str, str] = {
    LOCK_POLICY_ERROR: "Fehler melden",
    LOCK_POLICY_ALTERNATE: "Als ‚Name (neu)‘ speichern",
}
_LOCKED_TARGET_POLICY_HINTS: dict[str, str] = {
    LOCK_POLICY_ERROR: (
        "Ist die Zieldatei noch in einem anderen Programm geöffnet, bricht der Export mit einer "
        "Warnung ab; es wird nichts geschrieben."
    ),
    LOCK_POLICY_ALTERNATE: (
        "Ist die Zieldatei noch in einem anderen Programm geöffnet, wird die neue Datei daneben "
        "als „Name (neu)“ gespeichert; die geöffnete bleibt unverändert."
    ),
}


def locked_target_policy_label(policy: str) -> str:
    """The visible label of *policy* (``"error"`` → „Fehler melden“); unknown → the raw value.

    Used by the field below and by ``export_feedback`` so a warning names the option
    exactly as the settings dialog shows it.
    """
    return LOCKED_TARGET_POLICY_LABELS.get(policy, policy)


def export_settings_fields(
    *,
    open_label: str = DEFAULT_OPEN_AFTER_EXPORT_LABEL,
    lock_label: str = DEFAULT_LOCKED_TARGET_LABEL,
) -> tuple[SettingsFieldSpec, SettingsFieldSpec]:
    """The two export settings fields: open after export (switch) and locked target (choice).

    Args:
        open_label: Label of the switch; an app exporting more than PDFs may keep it,
            the setting only ever affects PDF exports (contract, "Exports").
        lock_label: Label of the choice. ``export_feedback`` texts take the same
            label, so an app that renames it passes it there too.

    Returns:
        ``(open_field, lock_field)``: a ``bool`` field (default on) and an ``enum`` over
        ``"error"``/``"alternate_name"`` with labels and per-option hints (default
        ``"error"``, decision 46). Neither is ``live_apply``.

    Example:
        >>> open_field, lock_field = export_settings_fields()
        >>> lock_field.enum_label("alternate_name")
        'Als ‚Name (neu)‘ speichern'
    """
    return (
        SettingsFieldSpec(
            key=OPEN_AFTER_EXPORT_KEY,
            label=open_label,
            field_type="bool",
            default=DEFAULT_OPEN_AFTER_EXPORT,
        ),
        SettingsFieldSpec(
            key=LOCKED_TARGET_POLICY_KEY,
            label=lock_label,
            field_type="enum",
            default=DEFAULT_LOCKED_TARGET_POLICY,
            enum_values=LOCKED_TARGET_POLICIES,
            enum_labels=tuple(LOCKED_TARGET_POLICY_LABELS[value] for value in LOCKED_TARGET_POLICIES),
            enum_hints=tuple(_LOCKED_TARGET_POLICY_HINTS[value] for value in LOCKED_TARGET_POLICIES),
        ),
    )
