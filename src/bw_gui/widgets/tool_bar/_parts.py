"""Parts that drawer and toolbox share: tiles in rows, and the line that names what the pointer is on."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from bw_gui.contracts.tool_bar import ToolItem
from bw_gui.runtime import widgets
from bw_gui.runtime.pointer_hover import bind_hover

from ._tile import Tile
from ._tools import Tools, item_label

__all__ = ["GAP_PX", "NameLine", "add_tiles"]

GAP_PX = 2
"""Space between two tiles."""


class NameLine(widgets.Label):
    """A line that names what the pointer is on. A tooltip would cover the neighbours."""

    def __init__(self, parent: Any, at_rest: str, names: Iterable[str]) -> None:
        """Show ``at_rest``; wide enough for all ``names``, so nothing moves when the text changes."""
        width = max(map(len, (at_rest, *names)))
        super().__init__(parent, text=at_rest, style="Muted.TLabel", width=width)
        self._at_rest = at_rest

    def follow(self, widget: Any, name: str) -> None:
        """Say ``name`` while the pointer is on ``widget``."""
        bind_hover(
            widget,
            on_enter=lambda _event: self.configure(text=name),
            on_leave=lambda _event: self.configure(text=self._at_rest),
        )


def add_tiles(
    area: Any, tools: Tools, items: Iterable[ToolItem], use: Callable[[str], object], line: NameLine, *, columns: int | None
) -> dict[str, Tile]:
    """Put a tile for each item into ``area``, named by ``line``.

    Args:
        columns: So many per row. ``None``: ``area`` is a ``FlowFrame`` that wraps them itself.

    Returns:
        The tiles by item key; ``Tools.paint_item`` has yet to paint them.
    """
    tiles: dict[str, Tile] = {}
    for index, item in enumerate(items):
        tile = Tile(area, face_size=tools.face_size, command=lambda key=item.key: use(key))
        if columns is None:
            area.add(tile)
        else:
            tile.grid(row=index // columns, column=index % columns, padx=(0, GAP_PX), pady=(0, GAP_PX))
        line.follow(tile, item_label(item))
        tiles[item.key] = tile
    return tiles
