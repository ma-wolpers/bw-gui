"""Icon recoloring: same pixels as per-pixel painting, one mask per source, shared copies only for icon buttons."""

from __future__ import annotations

import gc
import tkinter as tk

import pytest

from bw_gui.theming import _icon_recolor
from bw_gui.theming._icon_recolor import opaque_runs, recolored_copy, shared_recolored
from bw_gui.theming._widget_utils import _icon_button_registry, icon_button, recolor_photo_token

SIZE = 12


def _icon(root: tk.Misc) -> tk.PhotoImage:
    """A synthetic 12x12 icon: a frame plus a diagonal, the rest transparent."""
    image = tk.PhotoImage(master=root, width=SIZE, height=SIZE)
    for i in range(SIZE):
        for x, y in ((i, 0), (i, SIZE - 1), (0, i), (SIZE - 1, i), (i, i)):
            image.put("#000000", to=(x, y, x + 1, y + 1))
    return image


def _pixels(image: tk.PhotoImage) -> list[tuple[bool, tuple[int, int, int] | None]]:
    """Per pixel: transparent?, and the color of opaque pixels."""
    result = []
    for y in range(int(image.height())):
        for x in range(int(image.width())):
            transparent = bool(image.transparency_get(x, y))
            result.append((transparent, None if transparent else tuple(image.get(x, y))))
    return result


def _per_pixel_reference(base: tk.PhotoImage, fg_hex: str) -> tk.PhotoImage:
    """The former algorithm: fill everything, then clear the transparent pixels one by one."""
    width, height = int(base.width()), int(base.height())
    image = tk.PhotoImage(master=base.tk, width=width, height=height)
    image.put(fg_hex, to=(0, 0, width, height))
    for y in range(height):
        for x in range(width):
            if base.transparency_get(x, y):
                image.transparency_set(x, y, True)
    return image


@pytest.fixture
def root(_shared_tk_root):
    yield _shared_tk_root
    for child in _shared_tk_root.winfo_children():
        child.destroy()


def test_copy_has_the_same_pixels_as_per_pixel_painting(root):
    base = _icon(root)
    assert _pixels(recolored_copy(base, "#336699")) == _pixels(_per_pixel_reference(base, "#336699"))


def test_the_mask_is_read_once_per_source(root, monkeypatch):
    base = _icon(root)
    reads = []
    original = _icon_recolor._read_runs
    monkeypatch.setattr(_icon_recolor, "_read_runs", lambda *args: reads.append(1) or original(*args))
    recolored_copy(base, "#112233")
    recolored_copy(base, "#445566")
    recolor_photo_token(base, "fg_muted")
    assert len(reads) == 1


def test_public_recolor_gives_an_own_image_icon_buttons_share_one(root):
    base = _icon(root)
    assert recolored_copy(base, "#336699") is not recolored_copy(base, "#336699")
    assert shared_recolored(base, "#336699") is shared_recolored(base, "#336699")
    first = icon_button(root, base, lambda: None)
    second = icon_button(root, base, lambda: None)
    assert _icon_button_registry[first]["current_photo"] is _icon_button_registry[second]["current_photo"]
    assert _icon_button_registry[first]["disabled_photo"] is _icon_button_registry[second]["disabled_photo"]


def test_a_source_resized_in_place_is_read_again(root):
    base = _icon(root)
    old = shared_recolored(base, "#336699")
    base.configure(width=SIZE + 4, height=SIZE + 4)
    width, height, _runs = opaque_runs(base)
    assert (width, height) == (SIZE + 4, SIZE + 4)
    assert shared_recolored(base, "#336699") is not old


def test_cache_entries_go_with_their_source(root):
    gc.collect()
    masks, shared = len(_icon_recolor._masks), len(_icon_recolor._shared)
    base = _icon(root)
    shared_recolored(base, "#336699")
    assert (len(_icon_recolor._masks), len(_icon_recolor._shared)) == (masks + 1, shared + 1)
    del base
    gc.collect()
    assert (len(_icon_recolor._masks), len(_icon_recolor._shared)) == (masks, shared)
