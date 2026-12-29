"""A box turned around its centre, and what dragging one of its grips makes of it (pure, no Tk).

The geometry behind ``bw_gui.widgets.TransformFrame`` (``docs/TRANSFORM_FRAME_CONTRACT.md``):
the frame draws the grips and says which one lies under the pointer; this module
says what the box looks like after the pointer moved. The program turns that box
into its own data (a font size, a length, an angle).

Coordinates are screen-like: x to the right, y **down**. ``angle_deg`` turns
counter-clockwise as seen, like Tk's canvas text and Pillow's ``rotate``. The unit
does not matter as long as box and pointer share it.

Every drag is computed from the box **at the grab** and the way the pointer went since
(``pointer - grab``), never from the pointer alone and never step by step. So a grip
drawn beside its corner (small boxes get a larger frame) does not make the box jump,
the box is unchanged while the pointer has not moved, and rounding cannot add up.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import Enum

Point = tuple[float, float]

_QUARTERS = {0.0: (1.0, 0.0), 90.0: (0.0, 1.0), 180.0: (-1.0, 0.0), 270.0: (0.0, -1.0)}
"""Exact cosine and sine of the quarter turns, so an upright box stays exactly upright."""


class GripKind(str, Enum):
    """What a grip does with the box."""

    SCALE = "scale"
    """Corner: larger or smaller, proportions stay, the opposite corner stays in place."""
    STRETCH = "stretch"
    """Corner or edge: width and height freely, the opposite corner or edge stays in place."""
    END = "end"
    """End of a line: length and angle, the other end stays in place."""
    ROTATE = "rotate"
    """Turn around the centre."""
    FLIP_HORIZONTAL = "flip_horizontal"
    """Button, not a grip to drag: `dragged` leaves the box alone."""
    FLIP_VERTICAL = "flip_vertical"
    """Button like `FLIP_HORIZONTAL`."""


@dataclass(frozen=True)
class Grip:
    """One grip: its kind and its side of the unturned box.

    Attributes:
        kind: What it does.
        h: -1 left, 0 middle, 1 right.
        v: -1 top, 0 middle, 1 bottom.
    """

    kind: GripKind
    h: int = 0
    v: int = 0


@dataclass(frozen=True)
class OrientedBox:
    """A box of ``width`` × ``height`` around its centre, turned by ``angle_deg``."""

    cx: float
    cy: float
    width: float
    height: float
    angle_deg: float = 0.0

    def to_page(self, u: float, v: float) -> Point:
        """The point ``u`` to the right of and ``v`` below the centre, both measured along the turned box."""
        cos, sin = self._direction()
        return self.cx + u * cos + v * sin, self.cy - u * sin + v * cos

    def to_local(self, x: float, y: float) -> Point:
        """Inverse of `to_page`."""
        cos, sin = self._direction()
        dx, dy = x - self.cx, y - self.cy
        return dx * cos - dy * sin, dx * sin + dy * cos

    def point(self, h: float, v: float) -> Point:
        """A point given in half sizes: ``(-1, -1)`` = top left corner, ``(1, 0)`` = middle of the right edge."""
        return self.to_page(h * self.width / 2.0, v * self.height / 2.0)

    def corners(self) -> tuple[Point, Point, Point, Point]:
        """Top left, top right, bottom right, bottom left (of the unturned box)."""
        return self.point(-1, -1), self.point(1, -1), self.point(1, 1), self.point(-1, 1)

    def bounds(self) -> tuple[float, float, float, float]:
        """The upright rectangle ``(x0, y0, x1, y1)`` around the turned box."""
        xs, ys = zip(*self.corners(), strict=True)
        return min(xs), min(ys), max(xs), max(ys)

    def contains(self, x: float, y: float, margin: float = 0.0) -> bool:
        """True if the point lies in the box or at most ``margin`` outside its edges."""
        u, v = self.to_local(x, y)
        return abs(u) <= self.width / 2.0 + margin and abs(v) <= self.height / 2.0 + margin

    def grown(self, margin: float, least: float = 0.0) -> OrientedBox:
        """The box with ``margin`` more on every side, but at least ``least`` wide and high."""
        return replace(self, width=max(least, self.width + 2 * margin), height=max(least, self.height + 2 * margin))

    def _direction(self) -> tuple[float, float]:
        """Cosine and sine of the angle."""
        angle = self.angle_deg % 360.0
        return _QUARTERS.get(angle) or (math.cos(math.radians(angle)), math.sin(math.radians(angle)))


def line_box(start: Point, end: Point, thickness: float) -> OrientedBox:
    """The box of a line from ``start`` to ``end``: as long as the line, its right edge at ``end``."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    angle = math.degrees(math.atan2(-dy, dx)) % 360.0 if dx or dy else 0.0
    return OrientedBox((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0, math.hypot(dx, dy), thickness, angle)


def snapped_to_axis(fixed: Point, moving: Point, tolerance_deg: float) -> Point:
    """``moving`` pulled level with or straight above/below ``fixed`` if the line is that almost already.

    Args:
        fixed: The end that stays.
        moving: The end under the pointer.
        tolerance_deg: Largest angle to the axis that still snaps; 0 = never changes anything.
    """
    dx, dy = moving[0] - fixed[0], moving[1] - fixed[1]
    limit = math.tan(math.radians(tolerance_deg))
    if abs(dy) <= abs(dx) * limit:
        return moving[0], fixed[1]
    if abs(dx) <= abs(dy) * limit:
        return fixed[0], moving[1]
    return moving


def dragged(
    box: OrientedBox, grip: Grip, grab: Point, pointer: Point, *, least: float = 1.0, axis_tolerance_deg: float = 0.0
) -> OrientedBox:
    """What ``box`` becomes when ``grip``, grabbed at ``grab``, is dragged to ``pointer``.

    Args:
        box: The box at the grab.
        grip: The grip (a flip button returns ``box``).
        grab: Where the pointer took it.
        pointer: Where the pointer is now.
        least: Smallest width and height (`GripKind.STRETCH`), smallest longer side
            (`GripKind.SCALE`) or smallest length (`GripKind.END`). Dragging across the fixed
            side stops there; the box never turns inside out.
        axis_tolerance_deg: Only `GripKind.END`: see `snapped_to_axis`.

    Returns:
        The new box. For `GripKind.ROTATE` its angle is in [0, 360) and **not** snapped:
        which steps a program uses is its own rule.
    """
    if grab == pointer:
        return box
    if grip.kind is GripKind.SCALE:
        return _scaled(box, grip, grab, pointer, least)
    if grip.kind is GripKind.STRETCH:
        return _stretched(box, grip, grab, pointer, least)
    if grip.kind is GripKind.END:
        return _end_moved(box, grip, grab, pointer, least, axis_tolerance_deg)
    if grip.kind is GripKind.ROTATE:
        return _turned(box, grab, pointer)
    return box


def scaled_by(box: OrientedBox, factor: float, h: int, v: int) -> OrientedBox:
    """``box`` times ``factor`` while the corner opposite to side ``(h, v)`` stays in place."""
    width, height = box.width * factor, box.height * factor
    cx, cy = box.to_page(h * (width - box.width) / 2.0, v * (height - box.height) / 2.0)
    return replace(box, cx=cx, cy=cy, width=width, height=height)


def _scaled(box: OrientedBox, grip: Grip, grab: Point, pointer: Point, least: float) -> OrientedBox:
    """Proportional: only the way along the diagonal counts."""
    (fx, fy), (gx, gy) = box.point(-grip.h, -grip.v), box.point(grip.h, grip.v)
    dx, dy = gx - fx, gy - fy
    diagonal = dx * dx + dy * dy
    if diagonal <= 0.0:
        return box
    factor = 1.0 + ((pointer[0] - grab[0]) * dx + (pointer[1] - grab[1]) * dy) / diagonal
    return scaled_by(box, max(least / max(box.width, box.height), factor), grip.h, grip.v)


def _stretched(box: OrientedBox, grip: Grip, grab: Point, pointer: Point, least: float) -> OrientedBox:
    """Each side on its own, measured along the turned box."""
    u0, v0 = box.to_local(*grab)
    u1, v1 = box.to_local(*pointer)
    width = max(least, box.width + grip.h * (u1 - u0)) if grip.h else box.width
    height = max(least, box.height + grip.v * (v1 - v0)) if grip.v else box.height
    cx, cy = box.to_page(grip.h * (width - box.width) / 2.0, grip.v * (height - box.height) / 2.0)
    return replace(box, cx=cx, cy=cy, width=width, height=height)


def _end_moved(
    box: OrientedBox, grip: Grip, grab: Point, pointer: Point, least: float, axis_tolerance_deg: float
) -> OrientedBox:
    """The line between the fixed end and the moved one; it never gets shorter than ``least``."""
    fixed, end = box.point(-grip.h, 0), box.point(grip.h, 0)
    moved = snapped_to_axis(fixed, (end[0] + pointer[0] - grab[0], end[1] + pointer[1] - grab[1]), axis_tolerance_deg)
    dx, dy = moved[0] - fixed[0], moved[1] - fixed[1]
    if math.hypot(dx, dy) < least:
        if not (dx or dy):  # exactly on the fixed end: no direction of its own, keep the old one
            dx, dy = end[0] - fixed[0], end[1] - fixed[1]
        stretch = least / (math.hypot(dx, dy) or 1.0)
        moved = fixed[0] + dx * stretch, fixed[1] + dy * stretch
    return line_box(fixed, moved, box.height) if grip.h > 0 else line_box(moved, fixed, box.height)


def _turned(box: OrientedBox, grab: Point, pointer: Point) -> OrientedBox:
    """Turned by the angle between grab and pointer as seen from the centre; at the centre itself unchanged."""
    centre = (box.cx, box.cy)
    if centre in (grab, pointer):
        return box
    before = math.atan2(box.cy - grab[1], grab[0] - box.cx)
    after = math.atan2(box.cy - pointer[1], pointer[0] - box.cx)
    return replace(box, angle_deg=(box.angle_deg + math.degrees(after - before)) % 360.0)
