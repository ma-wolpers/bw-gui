"""The drawers of a bar and its toolbox: which one is open, what opens it, and the pinned one."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from bw_gui.contracts.screen_geometry import Point, Side
from bw_gui.contracts.tool_bar import ToolKind, ToolSlot
from bw_gui.runtime.pointer_hover import bind_hover
from bw_gui.runtime.widget_events import on_destroy

from ._drawer_body import DrawerBody, Fill
from ._floating import FloatingPanel, screen_rect
from ._tile import Tile
from ._toolbox import ToolboxBody
from ._tools import Tools, is_alive

__all__ = ["Drawers"]

_REST_MS = 250
"""A drawer opens by hovering only when the pointer rests that long: crossing the bar opens none."""


class Drawers:
    """At most one floating drawer or toolbox and one pinned drawer, all views of the bar's model."""

    def __init__(
        self,
        bar: Any,
        tools: Tools,
        *,
        fill: Fill | None,
        pin_area: Any | None,
        on_pin: Callable[[str | None], object] | None,
        sides: Callable[[], tuple[Side, ...]],
    ) -> None:
        """Nothing is open yet; :meth:`refresh` shows the pinned drawer.

        Args:
            bar: The ``ToolBar``: ``tile(slot_key)`` gives the anchors.
            tools: Model, pictures and use.
            fill, pin_area, on_pin: See ``ToolBar``.
            sides: Where a drawer stands beside its tile now.
        """
        self._bar = bar
        self._tools = tools
        self._fill = fill
        self._pin_area = pin_area
        self._on_pin = on_pin
        self._sides = sides
        self._panel = FloatingPanel(bar, self._on_closed)
        self.floating: DrawerBody | None = None
        self.pinned: DrawerBody | None = None
        self.toolbox: ToolboxBody | None = None
        self._rest: str | None = None
        self._stay_closed: str | None = None
        on_destroy(bar, lambda _bar: self._cancel_rest())

    # -- the floating drawer -------------------------------------------------------------

    @property
    def open_slot(self) -> str | None:
        """Slot whose floating drawer is open."""
        return self.floating.slot.key if self.floating is not None else None

    def open(self, slot_key: str) -> None:
        """Open the drawer of a slot beside its tile, instead of any other floating one.

        Does nothing if it is pinned: it is open already.

        Raises:
            KeyError: The slot is not on the bar.
            ValueError: It has no drawer.
        """
        slot, tile = self._tools.model.slot(slot_key), self._bar.tile(slot_key)
        if not slot.has_drawer:
            raise ValueError(f"slot {slot_key!r} has no drawer")
        self._cancel_rest()
        if slot_key == self._tools.model.pinned and self._pin_area is not None:
            return

        def build(parent: Any) -> DrawerBody:
            """The content in the window of the panel."""
            return DrawerBody(
                parent,
                self._tools,
                slot,
                pinned=False,
                use=self._use_in_floating,
                fill=self._fill,
                toggle_pin=(lambda: self._toggle_pin(slot_key)) if self._pin_area is not None else None,
            )

        body = self._panel.open(build, tile, self._sides(), close_on_leave=True)
        self.floating = body if self._panel.is_open else None

    def close(self) -> None:
        """Close the floating drawer, and forget one that was about to open."""
        self._cancel_rest()
        self._panel.close()

    def _on_closed(self) -> None:
        """Drawer or toolbox is gone. If the pointer still is on the drawer's tile, resting there does not open it again."""
        slot_key, self.floating, self.toolbox = self.open_slot, None, None
        if slot_key is None:
            return
        tile = self._bar.tile(slot_key)
        if is_alive(tile) and screen_rect(tile).contains_point(*tile.winfo_pointerxy()):
            self._stay_closed = slot_key

    def click(self, slot_key: str) -> None:
        """A click on the tile of a slot with a drawer.

        A tool is used, and the drawer opens to offer the others; if it was open already, the
        user has just picked its face, so it closes. A command only acts: nobody wants a
        drawer over the page at every undo.
        """
        was_open = self.open_slot == slot_key
        face = self._tools.model.face(slot_key)
        if face is not None:
            if face.kind is ToolKind.CHOICE:
                self.close()
            self._tools.use(face.key)
            if face.kind is not ToolKind.CHOICE:
                self._cancel_rest()
                self._stay_closed = slot_key
                return
            if not self._is_on_bar(slot_key):
                return
        if was_open:
            self.close()
        else:
            self.open(slot_key)

    def watch(self, tile: Tile, slot_key: str) -> None:
        """Open the drawer when the pointer rests on its tile."""

        def _rest_again(_event: object) -> None:
            """The pointer moved: it has to rest from now on."""
            self._cancel_rest()
            if slot_key not in (self._stay_closed, self.open_slot):
                self._rest = self._bar.after(_REST_MS, lambda: self._rested(slot_key))

        def _leave(_event: object) -> None:
            """The pointer is gone: next time the drawer may open again."""
            self._cancel_rest()
            self._stay_closed = None

        bind_hover(tile, on_enter=_rest_again, on_motion=_rest_again, on_leave=_leave)

    def _rested(self, slot_key: str) -> None:
        """The pointer has been still on this tile."""
        self._rest = None
        if self._is_on_bar(slot_key):
            self.open(slot_key)

    def _cancel_rest(self) -> None:
        """Forget a pointer that was about to open something."""
        if self._rest is not None:
            self._bar.after_cancel(self._rest)
            self._rest = None

    def _use_in_floating(self, key: str) -> None:
        """A choice closes the drawer first; a command leaves it open, so it can be repeated (larger, larger)."""
        if self._tools.model.item(key).kind is ToolKind.CHOICE:
            self.close()
        self._tools.use(key)

    def _is_on_bar(self, slot_key: str) -> bool:
        """Whether the slot is shown and still has a drawer; the program may have changed the slots."""
        return is_alive(self._bar) and any(slot.key == slot_key and slot.has_drawer for slot in self._tools.model.slots)

    # -- the toolbox ----------------------------------------------------------------------------

    def open_toolbox(
        self,
        at: Point,
        slot_keys: Iterable[str],
        title: str,
        on_pick: Callable[[str], object],
        fill: Callable[[str, Any], object] | None,
    ) -> None:
        """Show the tiles of these slots at a point; see ``ToolBar.open_toolbox``."""
        self._cancel_rest()
        slots = tuple(self._tools.model.slot(key) for key in slot_keys)

        def pick(key: str) -> None:
            """Close, then tell the program; the model stays as it is."""
            self.close()
            on_pick(key)

        body = self._panel.open(
            lambda parent: ToolboxBody(parent, self._tools, slots, title, pick, fill),
            at,
            (Side.RIGHT, Side.LEFT),
            close_on_leave=False,
        )
        self.toolbox = body if self._panel.is_open else None

    # -- the pinned drawer ------------------------------------------------------------------

    def _toggle_pin(self, slot_key: str) -> None:
        """The needle: pin this drawer instead of any other, or let it go; then tell the program."""
        model = self._tools.model
        self.close()
        model.pin(None if model.pinned == slot_key else slot_key)
        self.refresh()
        if self._on_pin is not None:
            self._on_pin(model.pinned)

    def _show_pinned(self, slot: ToolSlot | None) -> None:
        """Build the pinned drawer of this slot, or empty the area."""
        if self.pinned is not None:
            self.pinned.destroy()
            self.pinned = None
        if slot is None:
            self._pin_area.configure(height=1)  # an empty frame would keep its height
            return
        body = DrawerBody(
            self._pin_area,
            self._tools,
            slot,
            pinned=True,
            use=self._tools.use,
            fill=self._fill,
            toggle_pin=lambda: self._toggle_pin(slot.key),
        )
        body.pack(fill="x")
        self.pinned = body

    # -- all -------------------------------------------------------------------------------

    def refresh(self) -> None:
        """Show the model in every open drawer; one whose slot changed or left the bar closes or is built anew."""
        model = self._tools.model
        if self.floating is not None and self.floating.slot not in model.slots:
            self.close()
        if self.toolbox is not None and not set(self.toolbox.slots) <= set(model.all_slots):
            self.close()
        if self._pin_area is not None:
            wanted = model.slot(model.pinned) if model.pinned is not None else None
            if wanted != (self.pinned.slot if self.pinned is not None else None):
                self._show_pinned(wanted)
        for body in self._bodies():
            body.paint()

    def refill(self, slot_key: str) -> None:
        """Ask the program for its own content of this drawer anew, wherever it is open."""
        for body in (self.floating, self.pinned):
            if body is not None and body.slot.key == slot_key:
                body.refill()
        self._panel.place_again()

    def repaint(self) -> None:
        """Draw everything in the colours of the current theme."""
        self._panel.recolour()
        for body in self._bodies():
            body.paint(again=True)

    def _bodies(self) -> list[DrawerBody | ToolboxBody]:
        """What is open now."""
        return [body for body in (self.floating, self.pinned, self.toolbox) if body is not None]
