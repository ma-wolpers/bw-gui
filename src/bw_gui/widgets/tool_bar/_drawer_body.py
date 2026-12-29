"""What a drawer shows, floating or pinned: the tiles of its slot, the program's own content, the names."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from bw_gui.contracts.tool_bar import ToolSlot
from bw_gui.runtime import widgets
from bw_gui.runtime.pointer_hover import bind_hover
from bw_gui.theming import set_button_icon

from ..flow_frame import FlowFrame
from ._tile import MARKED_STYLE, STYLE, Tile
from ._tools import Tools, item_label

__all__ = ["DrawerBody", "Fill"]

Fill = Callable[[str, Any, bool], object]
"""``fill(slot_key, area, pinned)`` puts the program's own widgets into the empty ``area``."""

_COLUMNS = 4
_GAP_PX = 2
_PIN_NAME, _UNPIN_NAME = "Unten feststecken", "Lösen"


class DrawerBody(widgets.Frame):
    """The content of one drawer.

    A line names what the pointer is on, with its key; otherwise it names the group. There is
    no tooltip: it would cover the neighbours. Floating, the line stands below the tiles;
    pinned, everything stands in one row, so the drawer takes little height from the page.
    """

    def __init__(
        self,
        parent: Any,
        tools: Tools,
        slot: ToolSlot,
        *,
        pinned: bool,
        use: Callable[[str], object],
        fill: Fill | None,
        toggle_pin: Callable[[], object] | None,
    ) -> None:
        """Build the content.

        Args:
            parent: The floating window or the program's area for the pinned drawer.
            tools: Model and pictures.
            slot: Whose drawer this is.
            pinned: Whether this is the pinned one.
            use: Gets the key of a clicked tile.
            fill: The program's own content; asked only if the slot has some.
            toggle_pin: Pins or unpins this drawer; ``None``: there is nowhere to pin it.
        """
        super().__init__(parent, padding=3)
        self.slot = slot
        self._tools = tools
        self._pinned = pinned
        self._fill = fill
        self._tiles: dict[str, Tile] = {}
        names = [slot.name, *(item_label(item) for item in slot.items), *((_PIN_NAME,) if toggle_pin else ())]
        foot = self if pinned else widgets.Frame(self)
        # A fixed width: the drawer keeps its size whatever the pointer is on.
        self._name = widgets.Label(foot, text=slot.name, style="Muted.TLabel", width=max(map(len, names)))
        pin = self._pin_button(foot, toggle_pin) if toggle_pin is not None else None
        tiles = self._build_tiles(use) if slot.items else None
        self._own = widgets.Frame(self) if slot.own_content else None
        if pinned:
            if pin is not None:
                pin.pack(side="right", anchor="n")
            self._name.pack(side="right", padx=(8, 4))
            if self._own is not None:
                self._own.pack(side="right" if tiles else "left", fill="x", expand=tiles is None)
            if tiles is not None:
                tiles.pack(side="left", fill="x", expand=True)
        else:
            if tiles is not None:
                tiles.pack(anchor="w")
            if self._own is not None:
                self._own.pack(fill="both", expand=True, pady=(_GAP_PX if tiles else 0, 0))
            if pin is not None:
                pin.pack(side="right")
            self._name.pack(side="left", padx=(2, 4))
            foot.pack(fill="x", pady=(3, 0))
        self.refill()
        self.paint()

    def tile(self, key: str) -> Tile:
        """The tile of an item (for tests)."""
        return self._tiles[key]

    @property
    def named(self) -> str:
        """What the line says now."""
        return str(self._name.cget("text"))

    def paint(self, *, again: bool = False) -> None:
        """Show the model as it is; ``again`` also draws what did not change (another theme)."""
        for key, tile in self._tiles.items():
            if again:
                tile.repaint()
            self._tools.paint_item(tile, key)

    def refill(self) -> None:
        """Ask the program for its own content anew."""
        if self._own is None or self._fill is None:
            return
        for child in self._own.winfo_children():
            child.destroy()
        self._own.configure(height=1)  # an empty frame would keep the height of what was in it
        self._fill(self.slot.key, self._own, self._pinned)

    def _build_tiles(self, use: Callable[[str], object]) -> widgets.Frame:
        """The tiles: pinned in a row that wraps at the width of the page, floating in rows of a few."""
        area = FlowFrame(self, gap_x=_GAP_PX, gap_y=_GAP_PX) if self._pinned else widgets.Frame(self)
        for index, item in enumerate(self.slot.items):
            tile = Tile(area, face_size=self._tools.face_size, command=lambda key=item.key: use(key))
            if isinstance(area, FlowFrame):
                area.add(tile)
            else:
                tile.grid(row=index // _COLUMNS, column=index % _COLUMNS, padx=(0, _GAP_PX), pady=(0, _GAP_PX))
            self._name_on_hover(tile, item_label(item))
            self._tiles[item.key] = tile
        return area

    def _pin_button(self, parent: Any, toggle_pin: Callable[[], object]) -> widgets.Button:
        """The needle; highlighted while the drawer is pinned."""
        name = _UNPIN_NAME if self._pinned else _PIN_NAME
        style = MARKED_STYLE if self._pinned else STYLE
        button = widgets.Button(parent, text=name, style=style, command=toggle_pin, takefocus=False)
        set_button_icon(button, "pin")
        self._name_on_hover(button, name)
        self.pin_button = button
        return button

    def _name_on_hover(self, widget: Any, name: str) -> None:
        """Say ``name`` in the line while the pointer is on ``widget``."""
        bind_hover(
            widget,
            on_enter=lambda _event: self._name.configure(text=name),
            on_leave=lambda _event: self._name.configure(text=self.slot.name),
        )
