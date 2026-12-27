"""Section „Darstellung“ (``docs/APPEARANCE_SETTINGS_CONTRACT.md``): fields, normalising, applying."""

from __future__ import annotations

import pytest

from bw_gui.dialogs import (
    APPEARANCE_KEYS,
    REDUCE_MOTION_KEY,
    THEME_INTENSITY_KEY,
    THEME_KEY,
    UI_SCALE_PERCENT_KEY,
    appearance_settings_fields,
    appearance_settings_section,
    normalize_appearance_settings,
)
from bw_gui.dialogs.appearance_settings import apply_startup_scaling
from bw_gui.hosting import ModuleHost
from bw_gui.menu import MenuItem
from bw_gui.runtime import BwBaseWindow
from bw_gui.testing.tk_root import create_tk_root
from bw_gui.theming import (
    DEFAULT_THEME,
    DEFAULT_THEME_INTENSITY,
    get_theme_intensity,
    reduce_motion,
    set_reduce_motion,
    set_theme_intensity,
)


@pytest.fixture(autouse=True)
def _process_flags():
    """Intensity and reduce motion are per process: every test leaves them at the defaults."""
    yield
    set_theme_intensity(DEFAULT_THEME_INTENSITY)
    set_reduce_motion(False)


class ThemedApp(BwBaseWindow):
    """Records every ``apply_theme`` (the Ansicht menu's path, where an app stores its theme)."""

    def __init__(self, **kwargs) -> None:
        self.themes: list[str] = []
        super().__init__(title="Probe", geometry="640x480", start_maximized=False, **kwargs)

    def apply_theme(self, theme_key: str) -> None:
        super().apply_theme(theme_key)
        self.themes.append(theme_key)


def test_section_has_every_key_once_and_is_absent_embedded() -> None:
    section = appearance_settings_section(embedded=False)
    assert section is not None and section.label == "Darstellung"
    keys = [field.key for field in section.fields]
    assert sorted(keys) == sorted(APPEARANCE_KEYS) and len(keys) == len(set(keys))
    assert appearance_settings_section(embedded=True) is None


def test_app_default_theme_is_the_field_default_and_unknown_falls_back() -> None:
    by_key = {field.key: field for field in appearance_settings_fields(default_theme="slate_indigo")}
    assert by_key[THEME_KEY].default == "slate_indigo"
    by_key = {field.key: field for field in appearance_settings_fields(default_theme="gibt_es_nicht")}
    assert by_key[THEME_KEY].default == DEFAULT_THEME


def test_scaling_waits_for_the_next_start_and_says_so() -> None:
    by_key = {field.key: field for field in appearance_settings_fields()}
    assert not by_key[UI_SCALE_PERCENT_KEY].live_apply
    assert "nächsten Start" in by_key[UI_SCALE_PERCENT_KEY].hint
    assert by_key[THEME_KEY].live_apply and by_key[THEME_INTENSITY_KEY].live_apply


@pytest.mark.parametrize(("raw", "expected"), [
    (None, 100), ({}, 100), ({UI_SCALE_PERCENT_KEY: "110"}, 110), ({UI_SCALE_PERCENT_KEY: 117}, 120),
    ({UI_SCALE_PERCENT_KEY: 300}, 130), ({UI_SCALE_PERCENT_KEY: "abc"}, 100), ({UI_SCALE_PERCENT_KEY: 95}, 90),
])
def test_scale_is_normalised_to_a_step(raw, expected) -> None:
    assert normalize_appearance_settings(raw)[UI_SCALE_PERCENT_KEY] == expected


def test_normalising_never_raises_and_gives_defaults() -> None:
    values = normalize_appearance_settings({THEME_KEY: 42, THEME_INTENSITY_KEY: "grell", REDUCE_MOTION_KEY: "true"},
                                           default_theme="slate_indigo")
    assert values[THEME_KEY] == "slate_indigo"
    assert values[THEME_INTENSITY_KEY] == DEFAULT_THEME_INTENSITY
    assert values[REDUCE_MOTION_KEY] is True
    assert set(values) == APPEARANCE_KEYS


def test_startup_scaling_multiplies_tk_own_value_without_compounding() -> None:
    app = create_tk_root(lambda: ThemedApp())
    try:
        base = float(app.tk_root.tk.call("tk", "scaling"))
        assert apply_startup_scaling(app.tk_root, {UI_SCALE_PERCENT_KEY: 120}) == pytest.approx(base * 1.2)
        assert apply_startup_scaling(app.tk_root, {UI_SCALE_PERCENT_KEY: 120}) == pytest.approx(base * 1.2)
        assert apply_startup_scaling(app.tk_root, {}) == pytest.approx(base)
    finally:
        app.tk_root.destroy()


def test_window_takes_appearance_before_its_theme() -> None:
    app = create_tk_root(lambda: ThemedApp(theme_key="charcoal", appearance={
        THEME_INTENSITY_KEY: "dezent", REDUCE_MOTION_KEY: True}))
    try:
        assert get_theme_intensity() == "dezent" and reduce_motion() is True
        assert app.theme_key == "charcoal"  # the theme comes from theme_key, not from appearance
    finally:
        app.tk_root.destroy()


def test_apply_switches_theme_through_apply_theme_once_and_is_idempotent() -> None:
    app = create_tk_root(lambda: ThemedApp(theme_key="mono_day"))
    try:
        app.themes.clear()
        app.apply_appearance_settings({THEME_KEY: "charcoal"})
        app.apply_appearance_settings({THEME_KEY: "charcoal"})
        assert app.themes == ["charcoal"]
        app.apply_appearance_settings({})  # a missing theme never switches the theme
        assert app.theme_key == "charcoal" and app.themes == ["charcoal"]
        app.apply_appearance_settings({THEME_INTENSITY_KEY: "mittel"})  # intensity: same theme again
        assert app.themes == ["charcoal", "charcoal"] and get_theme_intensity() == "mittel"
        app.apply_appearance_settings({THEME_KEY: "nope", REDUCE_MOTION_KEY: "kaputt"})  # never raises
    finally:
        app.tk_root.destroy()


def test_embedded_window_applies_nothing_and_host_applies_to_all() -> None:
    opened: list[str] = []
    host = create_tk_root(lambda: ModuleHost(start_maximized=False, on_open_settings=lambda: opened.append("x")))
    try:
        host.add_module("a", "Modul A", lambda: ThemedApp())
        app = host.show("a")
        app.apply_appearance_settings({THEME_KEY: "charcoal", THEME_INTENSITY_KEY: "dezent"})
        assert host.theme_key == DEFAULT_THEME and get_theme_intensity() == DEFAULT_THEME_INTENSITY
        host.apply_appearance_settings({THEME_KEY: "charcoal", THEME_INTENSITY_KEY: "dezent"})
        assert host.theme_key == "charcoal" and app.themes[-1] == "charcoal"
        assert get_theme_intensity() == "dezent"
        file_items = [item for item in host.menu_bar.definitions[0].items_provider() if isinstance(item, MenuItem)]
        labels = [item.label for item in file_items if item.type == "command"]
        assert labels.index("Einstellungen") + 1 == labels.index("Schulpilot-Einstellungen")
        assert labels[-1] == "Beenden"
    finally:
        host.tk_root.destroy()
