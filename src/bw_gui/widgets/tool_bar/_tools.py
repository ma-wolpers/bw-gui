"""What bar, drawer and toolbox share: the look of an item's tile, and what a click on it does."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from contextlib import suppress
from typing import Any

from bw_gui.contracts.tool_bar import ToolBarModel, ToolItem, ToolKind
from bw_gui.theming._icons import density_for_widget

from ._tile import DRAWER_MARK, Tile, TileFace

__all__ = ["Tools", "is_alive", "item_label"]

FACE_SIZE = (30, 22)
"""Area of a tile's picture at 96 DPI."""


def item_label(item: ToolItem) -> str:
    """Name and key as the user reads them, e.g. "Falsch (f)"."""
    return f"{item.name} ({item.shortcut})" if item.shortcut else item.name


def is_alive(widget: Any) -> bool:
    """Whether the widget still exists; its whole interpreter may be gone as well."""
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:
        return False


class Tools:
    """The model together with the program's two answers: how an item looks and what using it does."""

    def __init__(
        self,
        widget: Any,
        model: ToolBarModel,
        face: Callable[[str], TileFace],
        on_use: Callable[[str], object],
        redraw: Callable[[], object],
        face_size: tuple[int, int] | None,
    ) -> None:
        """Remember them; see ``ToolBar`` for their meaning.

        Args:
            redraw: Shows the model in every open view; must bear being called after the bar is gone.
        """
        density = density_for_widget(widget)
        self.model = model
        self.face_size = face_size or (round(FACE_SIZE[0] * density), round(FACE_SIZE[1] * density))
        self._face = face
        self._on_use = on_use
        self._redraw = redraw

    def paint_item(self, tile: Tile, key: str) -> None:
        """Show one item with its key."""
        self._paint(tile, key, self.model.item(key).shortcut)

    def paint_items(self, tiles: Mapping[str, Tile], *, again: bool = False) -> None:
        """Show each item on its tile; ``again`` also draws what did not change (another theme)."""
        for key, tile in tiles.items():
            if again:
                tile.repaint()
            self.paint_item(tile, key)

    def paint_slot(self, tile: Tile, slot_key: str) -> None:
        """Show what a slot shows on the bar: its face, and the mark of a drawer if it has one."""
        item = self.model.face(slot_key)
        if self.model.slot(slot_key).has_drawer:
            self._paint(tile, item.key if item else slot_key, DRAWER_MARK, is_item=item is not None)
        elif item is not None:
            self.paint_item(tile, item.key)

    def _paint(self, tile: Tile, key: str, mark: str, *, is_item: bool = True) -> None:
        """Ask the program for the picture and show it. A key of several characters has no room on a tile."""
        tile.show(
            self._face(key),
            mark if len(mark) == 1 else "",
            marked=is_item and self.model.is_marked(key),
            enabled=not is_item or self.model.is_enabled(key),
        )

    def use(self, key: str) -> None:
        """What a click on an item does: choose it if it is a choice, then tell the program.

        If the program raises, what was chosen before is chosen again, unless the program
        itself chose something else in the meantime; the exception goes on to the caller.
        """
        model = self.model
        if not model.is_enabled(key):
            return
        item = model.item(key)
        if item.kind is not ToolKind.CHOICE:
            self._tell(key)
            return
        previous = model.selected(item.choice)
        model.select(key)
        self._redraw()
        try:
            self._tell(key)
        except BaseException:
            if model.selected(item.choice) == key:
                model.deselect(item.choice)
                if previous is not None:
                    with suppress(KeyError):  # the program may have taken it off the bar
                        model.select(previous)
            self._redraw()
            raise

    def _tell(self, key: str) -> None:
        """Tell the program, and show what it changed in the model."""
        self._on_use(key)
        self._redraw()
