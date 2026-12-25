"""Surfaces: content widgets take the background of the frame they sit on (``docs/THEME_CONTRACT.md``).

Reuses the session-scoped ``_shared_tk_root``; every test builds inside its own toplevel.
"""

from __future__ import annotations

import pytest

from bw_gui.runtime import ui, widgets
from bw_gui.theming import DEFAULT_THEME, configure_ttk_theme
from bw_gui.theming._surfaces import surface_colours
from bw_gui.theming._theme_manager import get_theme
from bw_gui.theming._toggle_assets import MUTED_OPACITY, role_colors
from bw_gui.widgets import CollapsibleSection, ScrollableFrame, Switch


@pytest.fixture
def top(_shared_tk_root):
    """A toplevel on the dark default-like theme ``midnight_cyan``; default theme restored afterwards."""
    window = ui.Toplevel(_shared_tk_root)
    window.geometry("+3000+3000")
    configure_ttk_theme(window, "midnight_cyan")
    yield window
    window.destroy()
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)


def _tk_style(widget) -> str:
    """The style Tk itself uses."""
    return str(widget.tk.call(widget._w, "cget", "-style"))


def _background(widget) -> str:
    return str(widgets.Style(widget).lookup(_tk_style(widget) or widget.winfo_class(), "background")).lower()


def _colour(name: str, theme_key: str = "midnight_cyan") -> str:
    return surface_colours(get_theme(theme_key))[name].lower()


def test_label_on_surface_reports_requested_style_and_shows_surface(top):
    surface = widgets.Frame(top, style="Surface.TFrame")
    label = widgets.Label(surface, text="x", style="Muted.TLabel")
    assert label.cget("style") == label["style"] == "Muted.TLabel"
    assert label.configure("style")[-1] == "Muted.TLabel"
    assert label.configure()["style"][-1] == "Muted.TLabel"
    assert _tk_style(label) == "Surface.Muted.TLabel"
    assert _background(label) == _colour("Surface.TFrame")
    assert str(widgets.Style(top).lookup("Surface.Muted.TLabel", "foreground")) == str(
        widgets.Style(top).lookup("Muted.TLabel", "foreground"))


def test_on_the_window_nothing_is_derived(top):
    label = widgets.Label(widgets.Frame(top), text="x", style="Muted.TLabel")
    assert _tk_style(label) == "Muted.TLabel"


def test_frame_without_style_is_transparent_container(top):
    inner = widgets.Frame(widgets.Frame(top, style="Panel.TFrame"))
    label = widgets.Label(inner, text="x")
    assert inner.cget("style") == ""
    assert _tk_style(inner) == "Panel.TFrame"
    assert _tk_style(label) == "Panel.TLabel"


def test_restyling_a_surface_passes_on_to_descendants_but_not_into_own_surfaces(top):
    outer = widgets.Frame(top, style="Surface.TFrame")
    label = widgets.Label(widgets.Frame(outer), text="x")
    own = widgets.Frame(outer, style="Toolbar.TFrame")
    nested = widgets.Label(own, text="y")
    outer.configure(style="Panel.TFrame")
    assert _tk_style(label) == "Panel.TLabel"
    assert _tk_style(nested) == "Toolbar.TLabel"
    outer["style"] = ""
    assert _tk_style(label) == ""


def test_unregistered_style_keeps_its_own_background(top):
    label = widgets.Label(widgets.Frame(top, style="Surface.TFrame"), text="x", style="ControlStripLabel.TLabel")
    assert _tk_style(label) == "ControlStripLabel.TLabel"


def test_notebook_page_is_on_the_window_surface(top):
    notebook = widgets.Notebook(widgets.Frame(top, style="Surface.TFrame"))
    page = widgets.Frame(notebook)
    notebook.add(page, text="Eins")
    assert _tk_style(widgets.Label(page, text="x")) == ""


def test_switch_keeps_layout_and_its_hover_state_shows_the_surface(top):
    switch = Switch(widgets.Frame(top, style="Surface.TFrame"), text="An", variable=ui.BooleanVar(master=top),
                    on_change=lambda _value: None)
    assert switch.cget("style") == "Switch.TCheckbutton"
    assert _tk_style(switch) == "Surface.Switch.TCheckbutton"
    for state in ((), ("active",), ("disabled",)):
        assert str(widgets.Style(top).lookup(_tk_style(switch), "background", state)).lower() == _colour("Surface.TFrame")
    assert widgets.Style(top).layout("Surface.Switch.TCheckbutton") == widgets.Style(top).layout("Switch.TCheckbutton")


def test_labelframe_and_its_label_take_the_surface(top):
    section = CollapsibleSection(widgets.Frame(top, style="Surface.TFrame"), "Modul")
    assert _tk_style(section) == "Surface.TLabelframe"
    assert str(widgets.Style(top).lookup("Surface.TLabelframe.Label", "background")).lower() == _colour("Surface.TFrame")
    assert _tk_style(section._title) == "Surface.TLabel"


def test_group_titles_are_semibold_and_muted_on_every_surface(top):
    """``TLabelframe.Label`` is semibold + ``fg_muted``; surface variants inherit both (user decision 2026-12-25)."""
    from bw_gui.theming._ttk_baseline import SEMIBOLD_SMALL_FONT

    style = widgets.Style(top)
    muted = get_theme("midnight_cyan")["fg_muted"].lower()
    for name in ("TLabelframe.Label", "Surface.TLabelframe.Label"):
        assert str(style.lookup(name, "foreground")).lower() == muted
        family, size = top.tk.splitlist(style.lookup(name, "font"))
        assert (family, int(size)) == SEMIBOLD_SMALL_FONT


def test_scrollable_frame_passes_the_surface_through_its_canvas(top):
    scroll = ScrollableFrame(widgets.Frame(top, style="Surface.TFrame"))
    label = widgets.Label(scroll.content, text="x")
    assert _tk_style(label) == "Surface.TLabel"
    assert str(scroll.canvas.cget("background")).lower() == _colour("Surface.TFrame")


def test_theme_switch_derives_again(top):
    label = widgets.Label(widgets.Frame(top, style="Surface.TFrame"), text="x")
    configure_ttk_theme(top, "mono_day")
    assert _background(label) == _colour("Surface.TFrame", "mono_day")


def test_disabled_indicator_dims_by_opacity_not_towards_one_colour():
    colors = role_colors(get_theme("midnight_cyan"), "switch", "on-muted")
    assert colors.opacity == MUTED_OPACITY
    assert colors.ring is None
