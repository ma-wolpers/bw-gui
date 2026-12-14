"""Settings dialog core: enum labels/hints ("compact surfaces") and reset to ``field.default``."""

from __future__ import annotations

import pytest

from bw_gui.dialogs import SettingsDialogSpec, SettingsFieldSpec, SettingsSectionSpec, coerce_settings_payload
from bw_gui.dialogs._settings_dialog import TabbedSettingsDialog
from bw_gui.runtime import ui
from bw_gui.theming._theme_manager import DEFAULT_THEME

MODE = SettingsFieldSpec(
    key="mode", label="Modus", field_type="enum", default="a", enum_values=("a", "b"),
    enum_labels=("Erste Stufe", "Zweite Stufe"), enum_hints=("Erklärt A.", "Erklärt B."),
)


def _spec() -> SettingsDialogSpec:
    return SettingsDialogSpec(sections=(
        SettingsSectionSpec(key="one", label="Eins", fields=(
            MODE,
            SettingsFieldSpec(key="plain", label="Roh", field_type="enum", default="x", enum_values=("x", "y")),
            SettingsFieldSpec(key="flag", label="Schalter", field_type="bool", default=True),
        )),
        SettingsSectionSpec(key="two", label="Zwei", fields=(
            SettingsFieldSpec(key="count", label="Anzahl", field_type="int", default=3),
            # Cross-section visible_when: a reset of section "two" alone must still work.
            SettingsFieldSpec(key="extra", label="Extra", default="e", visible_when=("flag", True)),
        )),
    ))


@pytest.fixture
def open_dialog(_shared_tk_root, monkeypatch):
    """Build the (normally blocking) dialog without waiting and return it."""
    monkeypatch.setattr(_shared_tk_root, "wait_window", lambda *_: None)
    monkeypatch.setattr(ui.Toplevel, "grab_set", lambda self: None)
    dialogs: list[TabbedSettingsDialog] = []

    def factory(initial_values: dict | None = None) -> TabbedSettingsDialog:
        dialog = TabbedSettingsDialog(_shared_tk_root, title="t", theme_key=DEFAULT_THEME, spec=_spec(),
                                      initial_values=initial_values or {}, on_commit=lambda _v: None)
        dialogs.append(dialog)
        return dialog

    yield factory
    for dialog in dialogs:
        if dialog.window.winfo_exists():
            dialog.window.destroy()


def _combos(dialog) -> list:
    return [child for child in dialog.content_frame.winfo_children() if child.winfo_class() == "TCombobox"]


def _hint_texts(dialog) -> list[str]:
    return [str(child.cget("text")) for child in dialog.content_frame.winfo_children()
            if child.winfo_class() == "TLabel" and str(child.cget("style")) == "SettingsHint.TLabel"]


# --- spec ---------------------------------------------------------------------------


@pytest.mark.parametrize("extra", [
    {"enum_labels": ("Nur eins",)},
    {"enum_hints": ("h1", "h2", "h3")},
    {"enum_labels": ("Gleich", "Gleich")},
])
def test_spec_rejects_mismatched_or_duplicate_labels(extra) -> None:
    with pytest.raises(ValueError):
        SettingsFieldSpec(key="k", label="K", field_type="enum", enum_values=("a", "b"), **extra)


def test_label_value_hint_mapping_and_fallbacks() -> None:
    assert MODE.enum_label("b") == "Zweite Stufe"
    assert MODE.enum_value("Zweite Stufe") == "b"
    assert MODE.enum_hint("b") == "Erklärt B."
    assert MODE.enum_label("unbekannt") == "unbekannt"
    assert MODE.enum_hint("unbekannt") == ""
    raw = SettingsFieldSpec(key="r", label="R", field_type="enum", enum_values=("x",))
    assert (raw.enum_label("x"), raw.enum_value("x"), raw.enum_hint("x")) == ("x", "x", "")


# --- dialog -------------------------------------------------------------------------


def test_combobox_shows_labels_and_only_the_chosen_hint(open_dialog) -> None:
    dialog = open_dialog({"mode": "b"})
    mode_combo, plain_combo = _combos(dialog)
    assert list(mode_combo.cget("values")) == ["Erste Stufe", "Zweite Stufe"]
    assert mode_combo.get() == "Zweite Stufe"
    assert list(plain_combo.cget("values")) == ["x", "y"]
    assert _hint_texts(dialog) == ["Erklärt B."]


def test_user_choice_stores_the_raw_value_and_swaps_the_hint(open_dialog) -> None:
    dialog = open_dialog()
    combo = _combos(dialog)[0]
    combo.set("Zweite Stufe")
    combo.event_generate("<<ComboboxSelected>>")
    assert dialog._field_vars["mode"].get() == "b"
    assert dialog._collect_values()["mode"] == "b"
    assert _hint_texts(dialog) == ["Erklärt B."]


def test_programmatic_set_updates_label_and_hint(open_dialog) -> None:
    dialog = open_dialog()
    dialog._field_vars["mode"].set("b")
    assert _combos(dialog)[0].get() == "Zweite Stufe"
    assert _hint_texts(dialog) == ["Erklärt B."]


def test_rerender_drops_the_old_trace(open_dialog) -> None:
    dialog = open_dialog()
    before = len(dialog._field_vars["mode"].trace_info())
    dialog._select_section("two")
    dialog._select_section("one")
    dialog.window.update_idletasks()
    assert len(dialog._field_vars["mode"].trace_info()) == before


# --- reset --------------------------------------------------------------------------


def test_reset_section_sets_only_that_section_to_field_default(open_dialog) -> None:
    dialog = open_dialog({"mode": "b", "plain": "y", "flag": False, "count": 9, "extra": "z"})
    dialog.reset_section_defaults("two")
    values = dialog._collect_values()
    assert (values["count"], values["extra"]) == (3, "e")
    assert (values["mode"], values["plain"], values["flag"]) == ("b", "y", False)


def test_reset_active_section_by_default(open_dialog) -> None:
    dialog = open_dialog({"mode": "b", "count": 9})
    dialog.reset_section_defaults()
    assert dialog._collect_values()["mode"] == "a"
    assert dialog._collect_values()["count"] == 9
    assert _combos(dialog)[0].get() == "Erste Stufe"


def test_reset_all_and_unknown_section(open_dialog) -> None:
    dialog = open_dialog({"mode": "b", "plain": "y", "flag": False, "count": 9, "extra": "z"})
    dialog.reset_section_defaults("gibt_es_nicht")
    assert dialog._collect_values()["count"] == 9
    dialog.reset_all_defaults()
    assert dialog._collect_values() == {"mode": "a", "plain": "x", "flag": True, "count": 3, "extra": "e"}


def test_none_means_never_saved_and_gives_the_default_for_every_type() -> None:
    spec = SettingsDialogSpec(sections=(SettingsSectionSpec(key="s", label="S", fields=(
        SettingsFieldSpec(key="on", label="An", field_type="bool", default=True),
        SettingsFieldSpec(key="n", label="N", field_type="int", default=7, min_value=5),
        SettingsFieldSpec(key="f", label="F", field_type="float", default=1.5),
        MODE,
        SettingsFieldSpec(key="t", label="T", default="text"),
    )),))
    raw = {"on": None, "n": None, "f": None, "mode": None, "t": None}
    assert coerce_settings_payload(raw, spec) == {"on": True, "n": 7, "f": 1.5, "mode": "a", "t": "text"}
