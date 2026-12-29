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

    def __init__(
        self,
        parent: Any,
        tools: Tools,
        slots: tuple[ToolSlot, ...],
        title: str,
        use: Callable[[str], object],
        fill: Callable[[str, Any], object] | None,
    ) -> None:
        """Build the content.

        Args:
            parent: The floating window.
            tools: Model and pictures.
            slots: What to offer; a slot with neither items nor content shows nothing here.
            title: What the line below says while the pointer is on no tile.
            use: Gets the key of a clicked tile.
            fill: See ``ToolBar.open_toolbox``.
        """
        super().__init__(parent, padding=3)
        self.slots = slots
        self._tools = tools
        self._tiles: dict[str, Tile] = {}
        line = NameLine(self, title, (item_label(item) for slot in slots for item in slot.items))
        for items, own in _rows(slots, with_content=fill is not None):
            if items:
                area = widgets.Frame(self)
                area.pack(anchor="w")
                self._tiles |= add_tiles(area, tools, items, use, line, columns=_COLUMNS)
            if own is not None:
                content = widgets.Frame(self)
                content.pack(fill="x")
                fill(own, content)
        line.pack(fill="x", padx=2, pady=(3, 0))
        self.paint()

    def tile(self, key: str) -> Tile:
        """The tile of an item (for tests)."""
        return self._tiles[key]

    def paint(self, *, again: bool = False) -> None:
        """Show the model as it is; ``again`` also draws what did not change (another theme)."""
        self._tools.paint_items(self._tiles, again=again)


def _rows(slots: tuple[ToolSlot, ...], *, with_content: bool) -> list[tuple[list[ToolItem], str | None]]:
    """Blocks from top to bottom: the items of one, and the slot whose own content follows below them."""
    rows: list[tuple[list[ToolItem], str | None]] = []
    joins = False
    for slot in slots:
        own = slot.key if with_content and slot.own_content else None
        if len(slot.items) == 1 and own is None and joins:
            rows[-1][0].extend(slot.items)
        elif slot.items or own is not None:
            rows.append((list(slot.items), own))
            joins = len(slot.items) == 1 and own is None
    return rows
