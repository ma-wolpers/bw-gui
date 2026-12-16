"""Tests for the toggle indicator theming: state matrix, densities, contrast, lifecycle."""

from __future__ import annotations

import pytest

from bw_gui.runtime import widgets
from bw_gui.theming import configure_ttk_theme
from bw_gui.theming._theme_manager import (
    DEFAULT_THEME,
    DEFAULT_THEME_INTENSITY,
    THEME_INTENSITY_LEVELS,
    THEME_ORDER,
    _mix,
    get_theme,
    relative_luminance,
    set_theme_intensity,
)
from bw_gui.theming._surfaces import surface_colours
from bw_gui.theming._toggle_assets import (
    CONTROLS,
    DENSITIES,
    MUTED_OPACITY,
    count_text_color,
    density_for_scaling,
    image_data,
    image_keys,
    role_colors,
)
from bw_gui.theming._toggle_styles import (
    ELEMENT_NAMES,
    all_state_combinations,
    configure_toggle_styles,
    first_match,
    resolve,
    state_specs,
    toggle_image,
)

BASE_SCALING = 96 / 72


# --- state matrix -----------------------------------------------------------------

@pytest.mark.parametrize("control", CONTROLS)
def test_matrix_covers_all_128_state_combinations(control: str) -> None:
    combos = all_state_combinations()
    assert len(combos) == 128
    specs = state_specs(control)
    for states in combos:
        assert first_match(specs, states) == resolve(states, control), sorted(states)


@pytest.mark.parametrize("control", CONTROLS)
@pytest.mark.parametrize("states", all_state_combinations())
def test_pressed_renders_like_active(states: frozenset[str], control: str) -> None:
    if "pressed" in states:
        swapped = (states - {"pressed"}) | {"active"}
        assert resolve(states, control) == resolve(swapped, control)


def test_matrix_priorities() -> None:
    assert resolve({"disabled", "alternate", "selected", "active", "focus"}) == "mixed-muted"
    assert resolve({"disabled", "selected", "focus"}) == "on-muted"
    assert resolve({"alternate", "selected", "focus"}) == "mixed-focus"
    assert resolve({"selected", "active", "focus"}) == "on-hover_focus"
    assert resolve({"pressed"}) == "off-hover"
    assert resolve(set()) == "off-rest"


def test_supercheck_priorities() -> None:
    """``user1`` shows "all" only on a ticked Checkbox; mixed wins; the Switch ignores it."""
    assert resolve({"selected", "user1", "active"}) == "all-hover"
    assert resolve({"disabled", "selected", "user1"}) == "all-muted"
    assert resolve({"user1"}) == "off-rest"
    assert resolve({"alternate", "selected", "user1"}) == "mixed-rest"
    assert resolve({"selected", "user1"}, "switch") == "on-rest"


def test_countbox_has_only_off_and_on() -> None:
    """The CountBox skips the shapes it lacks: ``alternate``/``user1`` change nothing."""
    assert resolve({"alternate", "selected"}, "countbox") == "on-rest"
    assert resolve({"alternate"}, "countbox") == "off-rest"
    assert resolve({"selected", "user1", "active"}, "countbox") == "on-hover"
    assert resolve({"disabled", "alternate", "selected"}, "countbox") == "on-muted"


def test_count_number_uses_the_mark_colour_and_dims_when_disabled() -> None:
    theme = get_theme(DEFAULT_THEME)
    assert count_text_color(theme, "rest") == role_colors(theme, "countbox", "on-rest").mark
    assert count_text_color(theme, "hover") == role_colors(theme, "countbox", "on-hover").mark
    # no opacity for text: the muted image's opacity becomes a mix towards bg_main
    muted_mark = role_colors(theme, "countbox", "on-muted").mark
    assert count_text_color(theme, "muted") == _mix(muted_mark, theme["bg_main"], 1 - MUTED_OPACITY)


@pytest.mark.parametrize("control, count", [("checkbox", 20), ("switch", 15), ("countbox", 10)])
def test_every_resolved_key_has_an_image(control: str, count: int) -> None:
    keys = set(image_keys(control))
    assert {resolve(states, control) for states in all_state_combinations()} == keys
    assert len(keys) == count


# --- densities ----------------------------------------------------------------------

@pytest.mark.parametrize("factor, expected", [
    (1.0, 1.0), (1.25, 1.25), (1.5, 1.5), (2.0, 2.0),
    (1.125, 1.25), (1.375, 1.5), (1.1, 1.0), (0.8, 1.0), (2.6, 2.0),
])
def test_density_rounding(factor: float, expected: float) -> None:
    assert density_for_scaling(factor * BASE_SCALING) == expected


# --- colours ------------------------------------------------------------------------

def _contrast(a: str, b: str) -> float:
    high, low = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.fixture
def each_intensity():
    yield THEME_INTENSITY_LEVELS
    set_theme_intensity(DEFAULT_THEME_INTENSITY)


def test_state_bearing_parts_reach_3_to_1_in_every_theme_and_intensity(each_intensity) -> None:
    """Contrast guard: boundary vs. every bw-gui surface, mark/knob vs. its fill (not for disabled)."""
    failures = []
    for level in each_intensity:
        set_theme_intensity(level)
        for key in THEME_ORDER:
            theme = get_theme(key)
            for control in CONTROLS:
                for image_key in image_keys(control):
                    if image_key.endswith("-muted"):
                        continue
                    colors = role_colors(theme, control, image_key)
                    for background in surface_colours(theme).values():
                        if _contrast(colors.outline, background) < 3:
                            failures.append((level, key, control, image_key, "boundary", background))
                    if colors.mark is not None and _contrast(colors.mark, colors.fill) < 3:
                        failures.append((level, key, control, image_key, "mark on fill"))
    assert failures == []


def test_contrast_guard_leaves_default_intensity_untouched() -> None:
    theme = get_theme(DEFAULT_THEME)
    assert role_colors(theme, "checkbox", "on-rest").fill == theme["accent"]
    assert role_colors(theme, "checkbox", "off-rest").outline == theme["fg_muted"]


def test_all_themes_and_intensities_build_all_images(each_intensity) -> None:
    for level in each_intensity:
        set_theme_intensity(level)
        for key in THEME_ORDER:
            theme = get_theme(key)
            for control in CONTROLS:
                for image_key in image_keys(control):
                    assert image_data(theme, control, image_key, 1.0)


def test_all_densities_build_for_default_theme() -> None:
    theme = get_theme(DEFAULT_THEME)
    for density in DENSITIES:
        for control in ("checkbox", "switch"):
            assert image_data(theme, control, "on-hover_focus", density)


# --- lifecycle (real Tk) --------------------------------------------------------------

@pytest.fixture
def themed_root(_shared_tk_root):
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)
    original_scaling = _shared_tk_root.tk.call("tk", "scaling")
    yield _shared_tk_root
    _shared_tk_root.tk.call("tk", "scaling", original_scaling)
    widgets.Style(_shared_tk_root).theme_use("clam")
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)
    for child in _shared_tk_root.winfo_children():
        child.destroy()


def test_theme_switch_keeps_image_objects_and_creates_no_elements(themed_root, monkeypatch) -> None:
    before = toggle_image(themed_root, "switch", "on-rest")
    style = widgets.Style(themed_root)
    calls = []
    monkeypatch.setattr(style.__class__, "element_create", lambda self, *a, **k: calls.append(a[0]))
    other_theme = next(key for key in THEME_ORDER if key != DEFAULT_THEME)
    configure_ttk_theme(themed_root, other_theme)
    assert calls == []
    assert toggle_image(themed_root, "switch", "on-rest") is before
    assert all(name in style.element_names() for name in ELEMENT_NAMES.values())


def test_elements_are_created_once_per_active_ttk_theme(themed_root) -> None:
    style = widgets.Style(themed_root)
    if "bwtoggle-test" not in style.theme_names():
        style.theme_create("bwtoggle-test", parent="clam")
    style.theme_use("bwtoggle-test")
    configure_toggle_styles(themed_root, style, get_theme(DEFAULT_THEME))
    assert all(name in style.element_names() for name in ELEMENT_NAMES.values())
    configure_toggle_styles(themed_root, style, get_theme(DEFAULT_THEME))  # no "Duplicate element" error


@pytest.mark.parametrize("factor, expected_width", [(1.0, 46), (1.25, 58), (1.5, 69), (2.0, 92)])
def test_scaling_reconfigures_same_objects(themed_root, factor: float, expected_width: int) -> None:
    photo = toggle_image(themed_root, "switch", "off-rest")
    themed_root.tk.call("tk", "scaling", factor * BASE_SCALING)
    configure_ttk_theme(themed_root, DEFAULT_THEME)
    assert toggle_image(themed_root, "switch", "off-rest") is photo
    assert photo.width() == expected_width


def test_toggle_styles_inherit_tcheckbutton_padding(themed_root) -> None:
    """Apps tune TCheckbutton padding for UI density; theme switches must not override it."""
    style = widgets.Style(themed_root)
    original = style.lookup("TCheckbutton", "padding")
    try:
        style.configure("TCheckbutton", padding=(9, 4))
        configure_ttk_theme(themed_root, DEFAULT_THEME)
        for style_name in ("Checkbox.TCheckbutton", "Switch.TCheckbutton"):
            assert str(style.lookup(style_name, "padding")) == str(style.lookup("TCheckbutton", "padding"))
    finally:
        style.configure("TCheckbutton", padding=original)


def test_toggle_image_is_built_on_demand_without_configure_ttk_theme(themed_root) -> None:
    from bw_gui.theming import _toggle_styles

    interp = themed_root.tk
    saved = (_toggle_styles._IMAGES.pop(interp), _toggle_styles._LAST_DATA.pop(interp))
    try:
        photo = toggle_image(themed_root, "switch", "on-rest")
        assert photo.width() == 46
    finally:
        _toggle_styles._IMAGES[interp], _toggle_styles._LAST_DATA[interp] = saved


def test_density_change_relayouts_widget(themed_root) -> None:
    button = widgets.Checkbutton(themed_root, text="x", style="Switch.TCheckbutton")
    button.pack()
    themed_root.update_idletasks()
    small = button.winfo_reqheight()
    themed_root.tk.call("tk", "scaling", 2.0 * BASE_SCALING)
    configure_ttk_theme(themed_root, DEFAULT_THEME)
    themed_root.update_idletasks()
    assert button.winfo_reqheight() > small
