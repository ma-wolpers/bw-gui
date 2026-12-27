"""Settings dialog button row (``APPEARANCE_SETTINGS_CONTRACT.md``): German labels and the reset buttons."""

from __future__ import annotations

import pytest

from bw_gui.dialogs import SettingsDialogSpec, SettingsFieldSpec, SettingsSectionSpec
from bw_gui.dialogs._settings_dialog import TabbedSettingsDialog
from bw_gui.runtime import ui, widgets
from bw_gui.theming import DEFAULT_THEME


def _section(key: str, default: str) -> SettingsSectionSpec:
    return SettingsSectionSpec(key=key, label=key, fields=(
        SettingsFieldSpec(key=f"{key}_name", label="Name", default=default),))


@pytest.fixture
def open_dialog(_shared_tk_root, monkeypatch):
    """Build the (normally modal) dialog without waiting and return it."""
    monkeypatch.setattr(_shared_tk_root, "wait_window", lambda *_: None)
    monkeypatch.setattr(ui.Toplevel, "grab_set", lambda self: None)
    built: list[TabbedSettingsDialog] = []

    def factory(*sections: SettingsSectionSpec) -> TabbedSettingsDialog:
        dialog = TabbedSettingsDialog(_shared_tk_root, title="t", theme_key=DEFAULT_THEME,
                                      spec=SettingsDialogSpec(sections=sections),
                                      initial_values={"a_name": "x", "b_name": "y"}, on_commit=lambda _v: None)
        built.append(dialog)
        return dialog

    yield factory
    for dialog in built:
        if dialog.window.winfo_exists():
            dialog.window.destroy()


def _buttons(dialog) -> dict[str, object]:
    found: dict[str, object] = {}
    pending = [dialog.window]
    while pending:
        widget = pending.pop()
        pending.extend(widget.winfo_children())
        if isinstance(widget, widgets.Button):
            found[str(widget.cget("text"))] = widget
    return found


def test_labels_are_german_and_tab_reset_needs_two_sections(open_dialog) -> None:
    one = _buttons(open_dialog(_section("a", "A")))
    assert {"Alle Standard", "Abbrechen", "Anwenden", "Speichern"} <= set(one)
    assert "Tab-Standard" not in one and not {"Cancel", "Apply", "Save"} & set(one)
    assert "Tab-Standard" in _buttons(open_dialog(_section("a", "A"), _section("b", "B")))


def test_reset_buttons_use_spec_defaults(open_dialog) -> None:
    dialog = open_dialog(_section("a", "A"), _section("b", "B"))
    buttons = _buttons(dialog)
    buttons["Tab-Standard"].invoke()  # the first section is active
    assert dialog._field_vars["a_name"].get() == "A" and dialog._field_vars["b_name"].get() == "y"
    buttons["Alle Standard"].invoke()
    assert dialog._field_vars["b_name"].get() == "B"
