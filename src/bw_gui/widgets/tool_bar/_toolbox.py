"""What the toolbox at the pointer shows: the tiles of several slots at once."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from bw_gui.contracts.tool_bar import ToolItem, ToolSlot
from bw_gui.runtime import widgets

from ._parts import NameLine, add_tiles
from ._tile import Tile
from ._tools import Tools, item_label

__all__ = ["ToolboxBody"]

_COLUMNS = 5


class ToolboxBody(widgets.Frame):
    """The tiles in the order of the slots: neighbours that stand alone share a row, a group starts a new one."""

    def __init__(self, parent: Any, tools: Tools, slots: tuple[ToolSlot, ...], title: str, use: Callable[[str], object]) -> None:
        """Build the content.

        Args:
            parent: The floating window.
            tools: Model and pictures.
            slots: What to offer; a slot without items shows nothing here.
            title: What the line below says while the pointer is on no tile.
            use: Gets the key of a clicked tile.
        """
        super().__init__(parent, padding=3)
        self.slots = slots
        self._tools = tools
        self._tiles: dict[str, Tile] = {}
        line = NameLine(self, title, (item_label(item) for slot in slots for item in slot.items))
        for items in _rows(slots):
            area = widgets.Frame(self)
            area.pack(anchor="w")
            self._tiles |= add_tiles(area, tools, items, use, line, columns=_COLUMNS)
        line.pack(fill="x", padx=2, pady=(3, 0))
        self.paint()

    def tile(self, key: str) -> Tile:
        """The tile of an item (for tests)."""
        return self._tiles[key]

    def paint(self, *, again: bool = False) -> None:
        """Show the model as it is; ``again`` also draws what did not change (another theme)."""
        self._tools.paint_items(self._tiles, again=again)


def _rows(slots: tuple[ToolSlot, ...]) -> list[list[ToolItem]]:
    """Groups of items that belong into one block."""
    rows: list[list[ToolItem]] = []
    alone = False
    for slot in slots:
        if len(slot.items) == 1 and alone:
            rows[-1].extend(slot.items)
        elif slot.items:
            rows.append(list(slot.items))
        alone = len(slot.items) == 1 or (alone and not slot.items)
    return rows
