"""The settings section „Löschfristen“ (``docs/RETENTION_CONTRACT.md``).

Only the visible part: keys, labels and explanations. The rule and the default values
belong to the package that decides when data is due; the app passes them in.
"""

from __future__ import annotations

from collections.abc import Mapping

from ._settings_spec import SettingsFieldSpec, SettingsSectionSpec

__all__ = [
    "RETENTION_GRACE_WEEKS_KEY",
    "RETENTION_KEYS",
    "RETENTION_NOTICE_DAYS_KEY",
    "RETENTION_REMAINDER_KEY",
    "RETENTION_REMAINDERS",
    "RETENTION_SECTION_KEY",
    "RETENTION_SECTION_LABEL",
    "RETENTION_YEAR_END_KEY",
    "retention_settings_section",
]

RETENTION_SECTION_KEY = "retention"
RETENTION_SECTION_LABEL = "Löschfristen"
RETENTION_YEAR_END_KEY = "retention_year_end"
RETENTION_GRACE_WEEKS_KEY = "retention_grace_weeks"
RETENTION_NOTICE_DAYS_KEY = "retention_notice_days"
RETENTION_REMAINDER_KEY = "retention_remainder"
RETENTION_KEYS = frozenset({
    RETENTION_YEAR_END_KEY, RETENTION_GRACE_WEEKS_KEY, RETENTION_NOTICE_DAYS_KEY, RETENTION_REMAINDER_KEY,
})
_REMAINDER_TEXTS: dict[str, tuple[str, str]] = {
    "verwuerfelt": (
        "Verwürfelte Daten",
        "Es bleiben Werte ohne Namen und in zufälliger Reihenfolge. Wer die Personen gut kennt, "
        "kann sie daran unter Umständen trotzdem erkennen.",
    ),
    "nichts": ("Nichts", "Es wird alles gelöscht."),
}
RETENTION_REMAINDERS = tuple(_REMAINDER_TEXTS)
"""Known choices for what is left, in display order."""


def retention_settings_section(*, defaults: Mapping[str, object]) -> SettingsSectionSpec:
    """The section „Löschfristen“ for a settings dialog.

    Show it only where the window decides about it (``BwBaseWindow.owns_retention_settings``).

    Args:
        defaults: Default value of every key in :data:`RETENTION_KEYS`, from the owner of the rule.

    Raises:
        ValueError: A key is missing or unknown, or the default remainder is no known choice.
    """
    if set(defaults) != RETENTION_KEYS:
        raise ValueError(f"retention defaults need exactly the keys {sorted(RETENTION_KEYS)}, got {sorted(defaults)}")
    if defaults[RETENTION_REMAINDER_KEY] not in _REMAINDER_TEXTS:
        raise ValueError(f"unknown default remainder: {defaults[RETENTION_REMAINDER_KEY]!r}")
    return SettingsSectionSpec(
        key=RETENTION_SECTION_KEY,
        label=RETENTION_SECTION_LABEL,
        fields=(
            SettingsFieldSpec(
                key=RETENTION_YEAR_END_KEY, label="Schuljahr endet am", default=defaults[RETENTION_YEAR_END_KEY],
                hint="Tag und Monat, z. B. 31.07.",
            ),
            SettingsFieldSpec(
                key=RETENTION_GRACE_WEEKS_KEY, label="Frist danach (Wochen)", field_type="int",
                default=defaults[RETENTION_GRACE_WEEKS_KEY], min_value=0, max_value=520,
                hint="Dann sind die Daten des Schuljahrs fällig. Gelöscht wird erst, wenn du es bestätigst.",
            ),
            SettingsFieldSpec(
                key=RETENTION_NOTICE_DAYS_KEY, label="Vorher ankündigen (Tage)", field_type="int",
                default=defaults[RETENTION_NOTICE_DAYS_KEY], min_value=0, max_value=365,
            ),
            SettingsFieldSpec(
                key=RETENTION_REMAINDER_KEY, label="Was übrig bleibt", field_type="enum",
                default=defaults[RETENTION_REMAINDER_KEY], enum_values=RETENTION_REMAINDERS,
                enum_labels=tuple(label for label, _hint in _REMAINDER_TEXTS.values()),
                enum_hints=tuple(hint for _label, hint in _REMAINDER_TEXTS.values()),
            ),
        ),
    )
