"""``ToolBar``: a narrow bar of tools beside a page (``docs/TOOL_BAR_CONTRACT.md``)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, Literal, get_args

from bw_gui.contracts.events import EventResult
from bw_gui.contracts.pointer import Button, ClickEvent
from bw_gui.contracts.screen_geometry import Point, Side
from bw_gui.contracts.tool_bar import ToolBarModel, ToolSlot
from bw_gui.runtime import widgets
from bw_gui.runtime.pointer import bind_click
from bw_gui.theming._theme_listeners import register_theme_listener

from ..flow_frame import FlowFrame
from ..hover_tooltip import HoverTooltip
from ._drawer_body import Fill
from ._drawers import Drawers
from ._tile import Tile, TileFace
from ._tools import Tools, is_alive, item_label

__all__ = ["BarSide", "ToolBar"]

BarSide = Literal["right", "left", "bottom"]
"""Which edge of the page the bar stands at; the program packs it there."""

_DRAWER_SIDES: dict[str, tuple[Side, ...]] = {
    "right": (Side.LEFT, Side.RIGHT),
    "left": (Side.RIGHT, Side.LEFT),
    "bottom": (Side.ABOVE, Side.BELOW),
}
"""A drawer opens away from the edge its bar stands at, over the page."""
_GAP_PX = 2
_LINE_ROOM_PX = 7


class ToolBar(widgets.Frame):
    """The tiles of a :class:`ToolBarModel`, one per slot; without room for all in one row they wrap.

    The model is the program's. After changing it, call :meth:`refresh`.
    """

    def __init__(
        self,
        parent: Any,
        model: ToolBarModel,
        *,
        face: Callable[[str], TileFace],
        on_use: Callable[[str], object],
        on_menu: Callable[[str | None, Point], object] | None = None,
        fill: Fill | None = None,
        pin_area: Any | None = None,
        on_pin: Callable[[str | None], object] | None = None,
        side: BarSide = "right",
        face_size: tuple[int, int] | None = None,
        **frame_kwargs: Any,
    ) -> None:
        """Build the bar.

        Args:
            parent: Parent widget.
            model: What is offered and chosen.
            face: Gives the picture of an item by its key; for a slot that only opens its
                drawer it gets the slot's key. Asked again at every refresh, so a picture in the current colour
                needs nothing else; keep the pictures instead of drawing them each time.
            on_use: Gets the key of the item the user clicked, exactly once per click and after
                the model has changed. It may change the model or its slots. If it raises, the
                previous choice comes back and the exception goes to Tk.
            on_menu: Right click: the slot's key (``None`` beside the tiles) and the place on the
                screen. ``None``: a right click does nothing.
            fill: ``fill(slot_key, area, pinned)`` puts the program's own widgets into the empty
                ``area`` of a drawer, for slots with ``own_content``. Asked at each opening and by
                :meth:`refill`. The widgets act for themselves; :meth:`close_drawer` closes it.
            pin_area: An empty ``Frame`` of the program, usually below the page, for the drawer the
                user pins. It takes no height while nothing is pinned. ``None``: no needle.
            on_pin: The user pinned the drawer of this slot, or let it go (``None``).
            side: Edge of the page the bar stands at: a column at the right or left, a row at the bottom.
            face_size: Area of a tile's picture in pixels; ``None`` = 30 x 22 at 96 DPI.
            **frame_kwargs: Further ``ttk.Frame`` options (``style``, ``padding``...).
        """
        super().__init__(parent, **frame_kwargs)
        self._tools = Tools(self, model, face, on_use, self.refresh, face_size)
        self._on_menu = on_menu
        self._side: BarSide = _checked(side)
        self._built: tuple[BarSide, tuple[ToolSlot, ...]] | None = None
        self._flow: FlowFrame | None = None
        self._tiles: dict[str, Tile] = {}
        self._drawers = Drawers(
            self, self._tools, fill=fill, pin_area=pin_area, on_pin=on_pin, sides=lambda: _DRAWER_SIDES[self._side]
        )
        self._watch_menu(self, None)
        register_theme_listener(self._on_theme, owner=self)
        self.refresh()

    @property
    def model(self) -> ToolBarModel:
        """What the bar shows."""
        return self._tools.model

    @property
    def side(self) -> BarSide:
        """The edge of the page the bar stands at."""
        return self._side

    def set_side(self, side: BarSide) -> None:
        """Turn the bar into a column or a row; packing it at the other edge is the program's part.

        Raises:
            ValueError: There is no such side.
        """
        self._side = _checked(side)
        self.refresh()

    def tile(self, slot_key: str) -> Tile:
        """The tile of a slot that is shown (for tests, and to open something beside it)."""
        return self._tiles[slot_key]

    @property
    def open_drawer_slot(self) -> str | None:
        """Slot whose floating drawer is open, or ``None``. The pinned one is ``model.pinned``."""
        return self._drawers.open_slot

    def open_drawer(self, slot_key: str) -> None:
        """Open the drawer of a slot, e.g. for a right click on a command that has one.

        Does nothing if it is pinned.

        Raises:
            KeyError: The slot is not on the bar.
            ValueError: It has no drawer.
        """
        self._drawers.open(slot_key)

    def open_toolbox(
        self,
        at: Point,
        slot_keys: Iterable[str],
        on_pick: Callable[[str], object],
        *,
        title: str,
        fill: Callable[[str, Any], object] | None = None,
    ) -> None:
        """Show the tools of several slots at a point of the screen, usually for a right click on the page.

        It only reports what was picked: nothing on the bar is chosen by it, so the program can
        use a tool once and keep the current one.

        Args:
            at: Where, e.g. the place of the click.
            slot_keys: What to offer, in this order; hidden slots are allowed, so the model can
                hold commands that only the toolbox shows.
            on_pick: Gets the key exactly once, after the toolbox has closed.
            title: What its line says while the pointer is on no tool.
            fill: ``fill(slot_key, area)`` puts the program's own widgets below the tiles of a slot
                with ``own_content``. They act for themselves and call :meth:`close_drawer` first.
                ``None``: own content is not shown.

        Raises:
            KeyError: There is no such slot.
        """
        self._drawers.open_toolbox(at, slot_keys, title, on_pick, fill)

    def close_drawer(self) -> None:
        """Close the floating drawer or the toolbox, if one is open. Call it where the page uses up a click
        (``HANDLED``): the bar never sees such a click."""
        self._drawers.close()

    def refill(self, slot_key: str) -> None:
        """The program's own content of this drawer changed: ask ``fill`` again, if the drawer is open."""
        self._drawers.refill(slot_key)

    def refresh(self) -> None:
        """Show the model as it is now, also in the drawers. Calls nothing back; only what differs is drawn again."""
        if not is_alive(self):  # the program closed the bar while using a tool
            return
        wanted = (self._side, self.model.slots)
        if wanted != self._built:
            self._build(wanted[1])
            self._built = wanted
        for slot_key, tile in self._tiles.items():
            self._tools.paint_slot(tile, slot_key)
        self._drawers.refresh()

    def _build(self, slots: tuple[ToolSlot, ...]) -> None:
        """New tiles in the order of the slots, with a line before each one that starts a group."""
        self._drawers.close()  # it stands beside a tile that goes
        if self._flow is not None:
            self._flow.destroy()
        vertical = self._side != "bottom"
        self._flow = FlowFrame(self, gap_x=_GAP_PX, gap_y=_GAP_PX, vertical=vertical)
        self._flow.pack(fill="both", expand=True)
        self._watch_menu(self._flow, None)
        self._tiles = {}
        for slot in slots:
            tile = Tile(self._flow, face_size=self._tools.face_size, command=lambda key=slot.key: self._on_click(key))
            self._tools.paint_slot(tile, slot.key)
            if slot.starts_group and self._tiles:
                self._flow.add(_line(self._flow, tile, vertical))
            self._flow.add(tile)
            self._tiles[slot.key] = tile
            self._watch_menu(tile, slot.key)
            if slot.has_drawer:
                self._drawers.watch(tile, slot.key)
            else:
                HoverTooltip(tile, "", text_provider=lambda key=slot.key: self._tip(key))

    def _on_click(self, slot_key: str) -> None:
        """A click on a slot uses what it shows, and may open its drawer."""
        slot = self.model.slot(slot_key)
        if slot.has_drawer:
            self._drawers.click(slot_key)
        elif slot.items:
            self._tools.use(slot.items[0].key)

    def _tip(self, slot_key: str) -> str:
        """Name and key of the slot's only item."""
        item = self.model.face(slot_key)
        return item_label(item) if item is not None else self.model.slot(slot_key).name

    def _watch_menu(self, widget: Any, slot_key: str | None) -> None:
        """Report right clicks on ``widget`` as meant for this slot."""

        def _on_right_click(event: ClickEvent) -> EventResult:
            """Pass the click on, if anybody wants it."""
            if self._on_menu is None:
                return EventResult.NOT_HANDLED
            self._on_menu(slot_key, Point(event.x_root, event.y_root))
            return EventResult.HANDLED

        bind_click(widget, _on_right_click, button=Button.SECONDARY)

    def _on_theme(self, _change: object) -> None:
        """Draw every tile in the colours of the new theme."""
        for tile in self._tiles.values():
            tile.repaint()
        self._drawers.repaint()
        self.refresh()


def _checked(side: BarSide) -> BarSide:
    """The side, if there is one of this name."""
    if side not in get_args(BarSide):
        raise ValueError(f"no side of a tool bar: {side!r}")
    return side


def _line(flow: FlowFrame, tile: Tile, vertical: bool) -> widgets.Frame:
    """A thin line across the bar, as wide as the tile it stands before."""
    if vertical:
        room = widgets.Frame(flow, width=tile.winfo_reqwidth(), height=_LINE_ROOM_PX)
        widgets.Separator(room, orient="horizontal").place(relx=0.1, relwidth=0.8, rely=0.5, anchor="w")
    else:
        room = widgets.Frame(flow, width=_LINE_ROOM_PX, height=tile.winfo_reqheight())
        widgets.Separator(room, orient="vertical").place(rely=0.1, relheight=0.8, relx=0.5, anchor="n")
    return room
