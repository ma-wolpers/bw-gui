"""``SelectedTile.TButton``: the selected one of several coloured image buttons.

The icon carries its own colour (Korrektor: the marker colour), so the selection is
an accent frame on a soft tint instead of a full accent fill. Switching between the
unselected style (``TButton``) and this one must not resize the button.
"""

from __future__ import annotations

import pytest

from bw_gui.runtime import ui, widgets
from bw_gui.theming import configure_ttk_theme
from bw_gui.theming._theme_manager import get_theme

PADDING = (4, 3)


@pytest.fixture
def top(_shared_tk_root):
    """A themed toplevel off-screen (visible position +3000+3000)."""
    window = ui.Toplevel(_shared_tk_root)
    window.geometry("+3000+3000")
    configure_ttk_theme(window, "sand_terracotta")
    yield window
    window.destroy()


def test_selected_tile_has_accent_frame_on_soft_tint(top) -> None:
    theme = get_theme("sand_terracotta")
    style = widgets.Style(top)
    assert style.lookup("SelectedTile.TButton", "background") == theme["accent_soft"]
    for option in ("bordercolor", "lightcolor", "darkcolor"):
        assert style.lookup("SelectedTile.TButton", option) == theme["accent"]
        assert style.lookup("SelectedTile.TButton", option, ["active"]) == theme["accent_hover"]


def test_selecting_does_not_resize_the_button(top) -> None:
    image = ui.PhotoImage(master=top, width=24, height=24)
    button = widgets.Button(top, image=image, style="TButton", padding=PADDING)
    button.pack()
    top.update_idletasks()
    size = (button.winfo_reqwidth(), button.winfo_reqheight())
    button.configure(style="SelectedTile.TButton")
    top.update_idletasks()
    assert (button.winfo_reqwidth(), button.winfo_reqheight()) == size


@pytest.mark.parametrize("name", ["Tile.TButton", "SelectedTile.TButton"])
def test_a_row_looks_like_its_tile_with_the_text_at_the_left(top, name) -> None:
    style = widgets.Style(top)
    assert style.lookup(f"Row.{name}", "anchor") == "w"
    for option in ("background", "bordercolor", "foreground"):
        assert style.lookup(f"Row.{name}", option) == style.lookup(name, option)
        assert style.lookup(f"Row.{name}", option, ["active"]) == style.lookup(name, option, ["active"])
