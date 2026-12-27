"""Real-Tk tests for pictures inside doc text lines (``ImageRun``): baseline, theme, zoom, width, fallback.

The pictures are plain coloured blocks from bw-gui's PNG encoder, so every
expected pixel is known. ``dlineinfo`` gives the text's baseline and ``bbox`` the
picture's place, without reading the screen.
"""

from __future__ import annotations

import gc

import pytest

from bw_gui.runtime import ui
from bw_gui.theming import configure_ttk_theme
from bw_gui.theming._png_codec import encode_rgba
from bw_gui.theming._theme_manager import get_theme
from bw_gui.widgets import ImageRun, InlineImage, TextRun, ZoomableDocText, insert_runs
from bw_gui.widgets.doc_inline_images import _embedded


class Painter:
    """Draws an opaque block ``width`` x ``height`` em with ``depth`` em below the baseline and records every call."""

    def __init__(self, width: float = 2.0, height: float = 1.0, depth: float = 0.0) -> None:
        self.shape = (width, height, depth)
        self.calls: list[tuple[float, str]] = []

    def __call__(self, em_px: float, color_hex: str) -> InlineImage:
        self.calls.append((em_px, color_hex))
        width, height, depth = (round(part * em_px) for part in self.shape)
        return InlineImage(encode_rgba(width, height, b"\x10\x20\x30\xff" * (width * height)), width, height, depth)


@pytest.fixture
def view(_shared_tk_root):
    """A ``fit_content`` view in a 300 px column."""
    for child in _shared_tk_root.winfo_children():
        child.destroy()
    _shared_tk_root.geometry("800x400+0+0")
    column = ui.Frame(_shared_tk_root, width=300, height=390)
    column.pack(side="left")
    column.pack_propagate(False)
    doc = ZoomableDocText(column, fit_content=True)
    doc.pack(fill="x")
    _shared_tk_root.update()
    yield doc
    for child in _shared_tk_root.winfo_children():
        child.destroy()


def _write(view, *runs) -> None:
    view.text.configure(state="normal")
    view.text.delete("1.0", "end")
    insert_runs(view.text, runs, block_tag="list_item")
    view.text.configure(state="disabled")
    view.fit_height()
    view.update()


def _picture(view):
    (picture,) = _embedded[view.text].values()
    return picture.photo


def _ink_rows(photo) -> tuple[int, int]:
    """First inked row of the canvas and the row after the last one."""
    rows = [y for y in range(photo.height()) if not photo.transparency_get(photo.width() // 2, y)]
    return rows[0], rows[-1] + 1


@pytest.mark.parametrize(("height", "depth"), [(0.7, 0.0), (1.0, 0.3), (2.4, 0.8), (3.0, 0.1), (0.1, -0.3)])
def test_the_picture_stands_on_the_baseline_of_the_text(view, height, depth):
    painter = Painter(height=height, depth=depth)
    _write(view, TextRun("vor "), ImageRun("alt", painter), TextRun(" nach"))
    drawn = painter(painter.calls[-1][0], "#000000")
    _x, line_top, _w, _h, baseline = view.text.dlineinfo("1.0")
    _x, top, _w, _h = view.text.bbox("1.4")
    _first, bottom = _ink_rows(_picture(view))
    assert abs((top + bottom) - (line_top + baseline + drawn.depth_px)) <= 1


def test_the_picture_gets_font_size_and_text_colour_and_the_block_tag(view):
    painter = Painter()
    _write(view, TextRun("vor "), ImageRun("alt", painter))
    em_px, color = painter.calls[-1]
    assert em_px == pytest.approx(view.text.winfo_fpixels("10p"))
    assert color == view.text.tag_cget("list_item", "foreground")
    assert view.text.tag_names("1.4") == ("list_item",)


def test_zoom_and_theme_switch_draw_the_picture_again(view):
    painter = Painter()
    _write(view, ImageRun("alt", painter))
    before = _picture(view).width()
    view.set_base_size(20)
    assert _picture(view).width() == pytest.approx(2 * before, abs=1)
    try:
        configure_ttk_theme(view.winfo_toplevel(), "porcelain")
        assert painter.calls[-1][1] == get_theme("porcelain")["fg_primary"]
    finally:
        configure_ttk_theme(view.winfo_toplevel(), None)


def test_a_picture_wider_than_the_view_shrinks_and_grows_back(view):
    _write(view, ImageRun("alt", Painter(width=18.0)))
    full = _picture(view).width()
    assert full < 300
    column = view.master
    column.configure(width=160)
    view.update()
    view.update()
    x, _y, width, _h = view.text.bbox("1.0")
    assert width == _picture(view).width() < full
    assert x + width <= view.text.winfo_width()
    column.configure(width=300)
    view.update()
    view.update()
    assert _picture(view).width() == full


def test_the_view_is_as_tall_as_its_pictures(view):
    _write(view, TextRun("eine Zeile"))
    plain = view.winfo_height()
    _write(view, TextRun("eine Zeile "), ImageRun("alt", Painter(height=4.0, depth=1.0)))
    assert view.winfo_height() > plain + 30
    assert view.text.yview() == (0.0, 1.0)


def test_without_a_picture_the_alt_text_is_written(view):
    _write(view, TextRun("vor "), ImageRun("$x$", lambda _em, _color: None))
    assert view.text.get("1.0", "end-1c") == "vor $x$"
    assert not view.text.image_names()


def test_pictures_deleted_with_their_text_are_released(view):
    for _ in range(5):
        _write(view, ImageRun("a", Painter()), ImageRun("b", Painter()))
    assert len(_embedded[view.text]) == 2
    gc.collect()
    assert len(view.text.image_names()) == 2
