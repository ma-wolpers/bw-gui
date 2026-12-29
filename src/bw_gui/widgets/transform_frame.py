"""Frame with grips around a selected object on a canvas (``docs/TRANSFORM_FRAME_CONTRACT.md``).

What every drawing program shows around a selection: corners to resize, a point to
turn, two small arrows to mirror. `TransformFrame` draws it, says which grip lies under
the pointer (`grip_at`) and shows the fitting mouse pointer over it. It binds no
clicks and changes nothing: the program has its own press-drag-release gesture on the
canvas, asks `grip_at` first and computes the result with
`bw_gui.contracts.oriented_box.dragged`.

Usage::

    frame = TransformFrame(canvas)
    frame.show(OrientedBox(200, 120, 60, 40, 15), corner_grips(), flips=True)
    grip = frame.grip_at(x, y)          # canvas coordinates; None = beside every grip
    frame.show(dragged(box, grip, grab, (x, y)), corner_grips(), flips=True)
    frame.show_several([box, other])    # several selected: outlines without grips
    frame.hide()

Items are moved, not made anew, while the same grips are shown, so `show` is cheap
enough for every mouse move. If the program deleted them (``canvas.delete("all")``),
the next `show` draws them again.
"""

from __future__ import annotations

import math
import tkinter as tk
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from bw_gui.contracts.oriented_box import Grip, GripKind, OrientedBox, Point
from bw_gui.contracts.widget_events import HoverEvent
from bw_gui.runtime.pointer_hover import bind_hover
from bw_gui.theming._icons import icon_image
from bw_gui.theming._theme_listeners import register_theme_listener
from bw_gui.theming._theme_manager import get_theme

__all__ = ["TransformFrame", "corner_grips", "end_grips", "stretch_grips"]

TAG = "bw_transform_frame"
"""Canvas tag of every item of a frame."""

_MARGIN = 4.0
"""Distance between object and frame, so that thin ink stays visible."""
_LEAST = 30.0
"""Smallest frame side: between the grips of a small object enough room is left to take the object itself."""
_GRIP = 4.0
"""Half size of a drawn grip."""
_REACH = 8.0
"""How far from its centre a grip can be taken."""
_STEM = 20.0
"""Distance of the turning point from the frame."""
_FLIP_HALF = 10.0
"""Half size of a mirror arrow's button."""
_FLIP_GAP = 18.0
"""Distance of the mirror arrows' centres from the frame."""
_ICONS = {GripKind.FLIP_HORIZONTAL: "flip_horizontal", GripKind.FLIP_VERTICAL: "flip_vertical"}
_TURN = Grip(GripKind.ROTATE)

_Row = tuple[Point, Point]


@dataclass(frozen=True)
class _View:
    """What is shown: one box with grips, or outlines around ``boxes`` with an optional selection rectangle ``band``."""

    boxes: tuple[OrientedBox, ...]
    grips: tuple[Grip, ...] = ()
    rotate: bool = False
    flips: bool = False
    band: tuple[float, float, float, float] | None = None


def corner_grips() -> tuple[Grip, ...]:
    """Four corners that keep the proportions."""
    return tuple(Grip(GripKind.SCALE, h, v) for v in (-1, 1) for h in (-1, 1))


def stretch_grips() -> tuple[Grip, ...]:
    """Four corners and four edges for width and height."""
    return tuple(Grip(GripKind.STRETCH, h, v) for v in (-1, 0, 1) for h in (-1, 0, 1) if h or v)


def end_grips() -> tuple[Grip, ...]:
    """The two ends of a line."""
    return Grip(GripKind.END, -1), Grip(GripKind.END, 1)


class TransformFrame:
    """The frame of the selection on a canvas: one with grips, or several without; see the module docstring."""

    def __init__(self, canvas: Any) -> None:
        """Bind to ``canvas``; nothing is drawn yet."""
        self._canvas = canvas
        self._items: dict[object, int] = {}
        self._places: dict[Grip, Point] = {}
        self._shown: _View | None = None
        self._cursor: str | None = None
        bind_hover(canvas, on_leave=lambda _event: self._point_at(None), on_motion=self._on_motion)
        register_theme_listener(self._on_theme, owner=self, widget=canvas)

    @property
    def visible(self) -> bool:
        """True between `show` or `show_several` and `hide`."""
        return self._shown is not None

    @property
    def places(self) -> dict[Grip, Point]:
        """Where each grip shown is drawn, in canvas coordinates (a copy)."""
        return dict(self._places)

    def show(self, box: OrientedBox, grips: tuple[Grip, ...], *, rotate: bool = True, flips: bool = False) -> None:
        """Show the frame around ``box`` (canvas coordinates), or move it there.

        Args:
            box: The object. The frame keeps a small distance and a least size.
            grips: `corner_grips`, `stretch_grips`, `end_grips` or none.
            rotate: Show the turning point (a line needs none, its ends turn it).
            flips: Show the two mirror arrows. They stay upright.
        """
        self._show(_View((box,), grips, rotate, flips))

    def show_several(self, boxes: Iterable[OrientedBox], *, band: tuple[float, float, float, float] | None = None) -> None:
        """Show an outline without grips around each of ``boxes``, instead of what was shown before.

        Args:
            boxes: The selected objects (canvas coordinates).
            band: Two opposite corners ``(x0, y0, x1, y1)`` of the rectangle that is being
                pulled up to select; drawn exactly there.
        """
        view = _View(tuple(boxes), band=band)
        if view.boxes or band is not None:
            self._show(view)
        else:
            self.hide()

    def _show(self, view: _View) -> None:
        """Draw ``view`` and remember it for a theme switch."""
        self._shown = view
        try:
            self._draw(view)
        except tk.TclError:
            self._shown = None  # the canvas is gone
            self._places = {}

    def hide(self) -> None:
        """Take the frame out of view (no-op when hidden)."""
        self._shown = None
        self._places = {}
        self._point_at(None)
        try:
            for item in self._items.values():
                self._canvas.itemconfigure(item, state="hidden")
        except tk.TclError:
            pass  # the canvas is gone

    def grip_at(self, x: float, y: float) -> Grip | None:
        """The grip at a canvas position; of several in reach the nearest."""
        near = [
            (distance, index, grip)
            for index, (grip, place) in enumerate(self._places.items())
            if (distance := math.dist(place, (x, y))) <= (_FLIP_HALF if grip.kind in _ICONS else _REACH)
        ]
        return min(near)[2] if near else None

    # -- drawing ---------------------------------------------------------------

    def _draw(self, view: _View) -> None:
        """Place every item of this view and hide those only another one had."""
        theme = get_theme()
        look = {"fill": theme["bg_surface"], "outline": theme["accent"], "width": 1}
        frames = [_frame_box(box, view.grips) for box in view.boxes]
        used: set[object] = set()

        def put(key: object, kind: str, coords: tuple[float, ...], **options: Any) -> None:
            """Place one item and note that this view has it."""
            used.add(key)
            self._put(key, kind, coords, options)

        self._places = {grip: frames[0].point(grip.h, grip.v) for grip in view.grips}
        outlines = [_outline(frame, view.grips) for frame in frames]
        if view.band is not None:
            x0, y0, x1, y1 = view.band
            outlines.append((x0, y0, x1, y0, x1, y1, x0, y1, x0, y0))
        for index, outline in enumerate(outlines):
            put(("outline", index), "line", outline, fill=theme["accent"], dash=(4, 3), width=1)
        if view.rotate:
            foot, self._places[_TURN] = self._turning_point(frames[0])
            put("stem", "line", (*foot, *self._places[_TURN]), fill=theme["accent"], width=1)
        if view.flips:
            left, right = self._flip_places(frames[0])
            self._places |= {Grip(GripKind.FLIP_HORIZONTAL): left, Grip(GripKind.FLIP_VERTICAL): right}
        for grip, place in self._places.items():
            if grip.kind in _ICONS:
                put(grip, "rectangle", _square(place, _FLIP_HALF), **look)
                put((grip, "icon"), "image", place, image=icon_image(self._canvas, _ICONS[grip.kind], theme["fg_primary"]))
            else:
                shape = "rectangle" if grip.kind in (GripKind.SCALE, GripKind.STRETCH) else "oval"
                put(grip, shape, _square(place, _GRIP), **look)
        for key in set(self._items) - used:
            self._canvas.itemconfigure(self._items[key], state="hidden")
        self._canvas.tag_raise(TAG)

    def _put(self, key: object, kind: str, coords: tuple[float, ...], options: dict[str, Any]) -> None:
        """Move the item ``key``; make it if there is none or the program deleted it."""
        item = self._items.get(key)
        if item is None or not self._canvas.type(item):
            self._items[key] = getattr(self._canvas, f"create_{kind}")(*coords, tags=(TAG,), **options)
            return
        self._canvas.coords(item, *coords)
        self._canvas.itemconfigure(item, state="normal", **options)

    def _room(self) -> tuple[float, ...]:
        """The part of the canvas a grip may lie in: the scroll region, without one the canvas itself."""
        region = tuple(float(value) for value in str(self._canvas.cget("scrollregion")).split())
        return region or (0.0, 0.0, float(self._canvas.winfo_width()), float(self._canvas.winfo_height()))

    def _reachable(self, place: Point) -> bool:
        """True if a grip at ``place`` lies inside the `_room`."""
        x0, y0, x1, y1 = self._room()
        return x0 + _GRIP <= place[0] <= x1 - _GRIP and y0 + _GRIP <= place[1] <= y1 - _GRIP

    def _turning_point(self, frame: OrientedBox) -> _Row:
        """Foot and knob of the turning point: over the top edge, under the bottom edge if there is no room above."""
        sides = [(frame.point(0, v), frame.to_page(0, v * (frame.height / 2 + _STEM))) for v in (-1, 1)]
        return next((side for side in sides if self._reachable(side[1])), sides[0])

    def _flip_places(self, frame: OrientedBox) -> _Row:
        """Centres of the mirror arrows: above the frame, to both sides of a turning point there, else under it.

        Above comes first because the user goes on below: a click for the next mark one line further
        down must not hit an arrow of the last one and turn that upside down.
        At the left or right edge of the `_room` they move inwards instead of hanging over it.
        """
        x0, y0, x1, y1 = frame.bounds()
        left, _top, right, _bottom = self._room()
        turning = self._places.get(_TURN)

        centre = (x0 + x1) / 2

        def arrows(y: float, middle: float = centre, beside: float = _FLIP_HALF + 2) -> _Row:
            """Two arrows at the height ``y``, each ``beside`` pixels from their middle."""
            middle = max(left + beside + _FLIP_HALF, min(right - beside - _FLIP_HALF, middle))
            return (middle - beside, y), (middle + beside, y)

        rows: list[_Row] = []
        for y in (y0 - _FLIP_GAP, y1 + _FLIP_GAP):
            rows.append(arrows(y))
            if turning is not None:
                rows.append(arrows(y, turning[0], _FLIP_HALF + _REACH + 2))
        rows += [arrows(y) for y in (y0 - _FLIP_GAP - 2 * _STEM, y1 + _FLIP_GAP + 2 * _STEM)]

        def fits(row: _Row) -> bool:
            """Reachable, and no arrow under the turning point."""
            clear = turning is None or all(math.dist(place, turning) > _FLIP_HALF + _REACH for place in row)
            return clear and all(self._reachable(place) for place in row)

        return next((row for row in rows if fits(row)), rows[0])

    # -- mouse pointer and theme -------------------------------------------------

    def _on_motion(self, event: HoverEvent) -> None:
        """Show what the grip under the pointer does."""
        if self._shown is not None:
            self._point_at(self.grip_at(self._canvas.canvasx(event.x), self._canvas.canvasy(event.y)))

    def _point_at(self, grip: Grip | None) -> None:
        """Set the mouse pointer for ``grip``; ``None`` gives back the program's own one."""
        try:
            if grip is not None:
                if self._cursor is None:
                    self._cursor = str(self._canvas.cget("cursor"))
                self._canvas.configure(cursor=_cursor_name(self._canvas, grip, self._shown.boxes[0].angle_deg))
            elif self._cursor is not None:
                self._canvas.configure(cursor=self._cursor)
                self._cursor = None
        except tk.TclError:
            self._cursor = None  # the canvas is gone

    def _on_theme(self, _change: object) -> None:
        """Draw again in the new colours."""
        if self._shown is not None:
            self._show(self._shown)


def _is_line(grips: tuple[Grip, ...]) -> bool:
    """True if the frame has ends instead of corners."""
    return any(grip.kind is GripKind.END for grip in grips)


def _frame_box(box: OrientedBox, grips: tuple[Grip, ...]) -> OrientedBox:
    """The frame around ``box``; the ends of a line lie on the line itself unless it is very short."""
    return box.grown(0.0, _LEAST) if _is_line(grips) else box.grown(_MARGIN, _LEAST)


def _outline(frame: OrientedBox, grips: tuple[Grip, ...]) -> tuple[float, ...]:
    """Coordinates of the dashed line: around the box, or along a line."""
    if _is_line(grips):
        return *frame.point(-1, 0), *frame.point(1, 0)
    corners = frame.corners()
    return tuple(value for corner in (*corners, corners[0]) for value in corner)


def _square(centre: Point, half: float) -> tuple[float, float, float, float]:
    """An upright square around ``centre``."""
    return centre[0] - half, centre[1] - half, centre[0] + half, centre[1] + half


def _cursor_name(canvas: Any, grip: Grip, angle_deg: float) -> str:
    """Tk cursor for ``grip``; double arrows follow the turned box in steps of 45°."""
    if grip.kind in _ICONS:
        return "hand2"
    if grip.kind is GripKind.ROTATE:
        return "exchange"
    if grip.kind is GripKind.END:
        return "crosshair"
    index = round((math.degrees(math.atan2(-grip.v, grip.h)) + angle_deg) / 45.0) % 4
    if canvas.tk.call("tk", "windowingsystem") == "win32":
        return ("size_we", "size_ne_sw", "size_ns", "size_nw_se")[index]
    return ("sb_h_double_arrow", "top_right_corner", "sb_v_double_arrow", "top_left_corner")[index]
