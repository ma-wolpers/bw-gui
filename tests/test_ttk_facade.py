"""``bw_gui.runtime.widgets`` is the ttk namespace with the bw-gui primitives."""

from __future__ import annotations

from tkinter import ttk

from bw_gui.runtime import widgets
from bw_gui.runtime.combobox import Combobox
from bw_gui.runtime.scrollbar import Scrollbar

SURFACE_PRIMITIVES = ("Label", "Checkbutton", "Radiobutton", "Frame", "Labelframe", "LabelFrame")


def test_every_public_ttk_name_is_available():
    missing = [name for name in dir(ttk) if not name.startswith("_") and not hasattr(widgets, name)]
    assert missing == []


def test_only_scrollbar_combobox_and_the_surface_primitives_are_replaced():
    assert widgets.Scrollbar is Scrollbar and widgets.Combobox is Combobox
    assert issubclass(Combobox, ttk.Combobox)
    replaced = {name for name in ttk.__all__ if getattr(widgets, name) is not getattr(ttk, name)}
    assert replaced == {"Scrollbar", "Combobox", *SURFACE_PRIMITIVES}


def test_surface_primitives_are_genuine_ttk_subclasses():
    for name in SURFACE_PRIMITIVES:
        assert issubclass(getattr(widgets, name), getattr(ttk, name)), name
