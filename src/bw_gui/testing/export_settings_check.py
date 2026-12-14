"""Check for consumer apps: every PDF-exporting app offers both export settings (decision 48).

The export settings are built-in fields (``bw_gui.dialogs.export_settings``); each app
adds them to its own settings dialog. This check keeps an app from declaring the
``"pdf"`` export kind without letting the user switch auto-open off or choose the
locked-target behaviour::

    from bw_gui.testing.export_settings_check import check_export_settings_offered
    assert check_export_settings_offered(build_settings_spec(), EXPORT_KINDS) == []

Tk-free: it only compares keys, so it needs no settings window.
"""

from __future__ import annotations

from collections.abc import Iterable

from bw_gui.files.export_settings import LOCKED_TARGET_POLICY_KEY, OPEN_AFTER_EXPORT_KEY, export_settings_required

__all__ = ["EXPORT_SETTINGS_KEYS", "check_export_settings_offered"]

EXPORT_SETTINGS_KEYS = (OPEN_AFTER_EXPORT_KEY, LOCKED_TARGET_POLICY_KEY)


def check_export_settings_offered(fields: object, export_kinds: Iterable[str]) -> list[str]:
    """The export settings keys a PDF app does not offer (empty list = fine).

    Args:
        fields: The app's settings: a ``SettingsDialogSpec`` (anything with
            ``.sections[*].fields[*].key``) or an iterable of field keys.
        export_kinds: The kinds the app passes to ``configure_app``.

    Returns:
        ``[]`` if ``"pdf"`` is not among *export_kinds* or both keys are offered;
        otherwise the missing keys in a fixed order (open-after first).
    """
    if not export_settings_required(export_kinds):
        return []
    offered = set(_field_keys(fields))
    return [key for key in EXPORT_SETTINGS_KEYS if key not in offered]


def _field_keys(fields: object) -> Iterable[str]:
    """Keys of a settings spec (``.sections``) or the strings of a plain iterable."""
    sections = getattr(fields, "sections", None)
    if sections is not None:
        return [field.key for section in sections for field in section.fields]
    return [str(key) for key in fields]  # type: ignore[union-attr]
