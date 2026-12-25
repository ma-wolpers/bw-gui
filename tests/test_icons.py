"""Drawn icons on ttk buttons (``docs/ICON_CONTRACT.md``)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from bw_gui.runtime import ui, widgets
from bw_gui.theming import DEFAULT_THEME, ICON_NAMES, button_icon, configure_ttk_theme, set_button_icon
from bw_gui.theming._icons import ICON_ASSETS
from bw_gui.theming._theme_manager import get_theme
from bw_gui.theming._toggle_assets import DENSITIES
from bw_gui.widgets import SegmentedButtons
from bw_gui.widgets.segmented_buttons import SegmentOption

TOOLS = Path(__file__).resolve().parents[1] / "tools"


@pytest.fixture
def top(_shared_tk_root):
    window = ui.Toplevel(_shared_tk_root)
    window.geometry("+3000+3000")
    configure_ttk_theme(window, "midnight_cyan")
    yield window
    window.destroy()
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)


def _shown_colour(button, state_index: int = 0) -> tuple[int, int, int]:
    """RGB of the image the button shows (0 = normal state, 1 = disabled ...).

    Every pixel of an icon image carries the icon colour; only its alpha varies.
    """
    spec = button.cget("image")
    name = str(spec[0] if state_index == 0 else spec[2 * state_index])
    size = int(button.tk.call("image", "width", name))
    return tuple(int(v) for v in button.tk.call(name, "get", size // 2, size // 2))


def _hex_rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def test_every_icon_has_a_mask_at_every_density():
    for name in ICON_NAMES:
        for density in DENSITIES:
            assert ICON_ASSETS.read_bytes(f"{name}_{round(density * 100)}.png")


def test_build_tool_draws_exactly_the_offered_icons_and_the_committed_masks(tmp_path):
    sys.path.insert(0, str(TOOLS))
    try:
        import build_icon_assets
    finally:
        sys.path.remove(str(TOOLS))
    assert tuple(build_icon_assets.icon_shapes()) == ICON_NAMES
    assert build_icon_assets.DENSITIES == DENSITIES
    for path in build_icon_assets.build(tmp_path):
        assert path.read_bytes() == ICON_ASSETS.read_bytes(path.name), path.name


def test_unknown_icon_raises(top):
    with pytest.raises(KeyError):
        set_button_icon(widgets.Button(top, text="x"), "no_such_icon")


def test_icon_takes_the_text_colour_of_the_style_per_state(top):
    button = widgets.Button(top, text="Drehen", style="Action.Primary.TButton")
    set_button_icon(button, "rotate_left")
    theme = get_theme("midnight_cyan")
    assert button_icon(button) == "rotate_left"
    assert str(button.cget("compound")) == "image"
    assert button.cget("text") == "Drehen"
    assert _shown_colour(button) == _hex_rgb(theme["fg_on_accent"])
    assert _shown_colour(button, 1) == _hex_rgb(theme["fg_muted"])  # disabled


def test_text_beside_keeps_the_text_visible(top):
    button = widgets.Button(top, text="90°")
    set_button_icon(button, "rotate_left", text_beside=True)
    assert str(button.cget("compound")) == "left"
    assert button.cget("text") == "90°"


def test_theme_switch_recolours(top):
    button = widgets.Button(top, text="x")
    set_button_icon(button, "chevron_down")
    configure_ttk_theme(top, "mono_day")
    assert _shown_colour(button) == _hex_rgb(get_theme("mono_day")["fg_primary"])


def test_segmented_button_icon_follows_the_active_style(top):
    row = SegmentedButtons(top, options=[SegmentOption("a", "A", "Eins", "layout_stack"), ("b", "B", "Zwei")],
                           selected="a")
    theme = get_theme("midnight_cyan")
    assert button_icon(row.button("a")) == "layout_stack"
    assert button_icon(row.button("b")) is None
    assert _shown_colour(row.button("a")) == _hex_rgb(theme["fg_on_accent"])
    row.set_selected("b")
    assert _shown_colour(row.button("a")) == _hex_rgb(theme["fg_primary"])
