"""Settings dialog hint below entry fields: German, one source (``field_hint_text``)."""

from __future__ import annotations

import pytest

from bw_gui.dialogs import SettingsFieldSpec
from bw_gui.dialogs._settings_spec import field_hint_text


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        (SettingsFieldSpec(key="n", label="N", field_type="int", min_value=8, max_value=20), "Ganzzahl, 8 bis 20"),
        (SettingsFieldSpec(key="n", label="N", field_type="int", min_value=1.0), "Ganzzahl, ab 1"),
        (SettingsFieldSpec(key="n", label="N", field_type="float", max_value=2.5), "Dezimalzahl, bis 2,5"),
        (SettingsFieldSpec(key="n", label="N", field_type="int"), "Ganzzahl"),
        (SettingsFieldSpec(key="s", label="S", hint="Pfad relativ zum Vault"), "Pfad relativ zum Vault"),
        (SettingsFieldSpec(key="n", label="N", field_type="int", min_value=0, max_value=9, hint="0 = aus"),
         "Ganzzahl, 0 bis 9 | 0 = aus"),
        (SettingsFieldSpec(key="s", label="S"), ""),
    ],
)
def test_hint_names_type_and_range_in_german(field: SettingsFieldSpec, expected: str) -> None:
    """Type and range come from the field spec, in German; the app's own hint follows after ``" | "``."""
    assert field_hint_text(field) == expected
