"""Signed distance fields for bw-gui's asset build tools (dev only, standard library).

Shared by ``build_toggle_assets.py`` and ``build_icon_assets.py``: shapes are signed
distance functions in 96-DPI pixel units around the canvas centre (negative inside),
anti-aliased by sampling at pixel centres (``coverage``). The runtime never imports
this module; it only recolours the committed masks.
"""

from __future__ import annotations

import math
from typing import Callable

Sdf = Callable[[float, float], float]


def rounded_box(half_x: float, half_y: float, radius: float) -> Sdf:
    """Signed distance to a centred rounded rectangle (negative inside)."""
    def sdf(x: float, y: float) -> float:
        qx, qy = abs(x) - half_x + radius, abs(y) - half_y + radius
        outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
        return outside + min(max(qx, qy), 0.0) - radius
    return sdf


def circle(cx: float, cy: float, radius: float) -> Sdf:
    """Signed distance to a circle (negative inside)."""
    return lambda x, y: math.hypot(x - cx, y - cy) - radius


def polyline(points: list[tuple[float, float]], half_width: float) -> Sdf:
    """Signed distance to a round-capped stroke along *points* (negative inside)."""
    segments = list(zip(points, points[1:]))

    def segment_distance(x: float, y: float, a: tuple[float, float], b: tuple[float, float]) -> float:
        abx, aby = b[0] - a[0], b[1] - a[1]
        t = max(0.0, min(1.0, ((x - a[0]) * abx + (y - a[1]) * aby) / (abx * abx + aby * aby)))
        return math.hypot(x - a[0] - t * abx, y - a[1] - t * aby)

    return lambda x, y: min(segment_distance(x, y, a, b) for a, b in segments) - half_width


def polygon(points: list[tuple[float, float]]) -> Sdf:
    """Signed distance to a closed polygon (negative inside; crossing-number sign)."""
    edges = list(zip(points, points[1:] + points[:1]))

    def sdf(x: float, y: float) -> float:
        distance = float("inf")
        inside = False
        for (ax, ay), (bx, by) in edges:
            ex, ey = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * ex + (y - ay) * ey) / (ex * ex + ey * ey)))
            distance = min(distance, math.hypot(x - ax - t * ex, y - ay - t * ey))
            if (ay > y) != (by > y) and x < ax + (y - ay) * ex / ey:
                inside = not inside
        return -distance if inside else distance

    return sdf


def arc(cx: float, cy: float, radius: float, start_deg: float, end_deg: float, half_width: float) -> Sdf:
    """Round-capped stroke along a circle arc from *start_deg* to *end_deg* (counter-clockwise, y down).

    Angles are measured in screen terms: 0 = right, 90 = up.
    """
    start, end = math.radians(start_deg), math.radians(end_deg)
    span = (end - start) % (2 * math.pi)
    ends = [(cx + radius * math.cos(a), cy - radius * math.sin(a)) for a in (start, end)]

    def sdf(x: float, y: float) -> float:
        angle = math.atan2(cy - y, x - cx)
        if (angle - start) % (2 * math.pi) <= span:
            return abs(math.hypot(x - cx, y - cy) - radius) - half_width
        return min(math.hypot(x - ex, y - ey) for ex, ey in ends) - half_width

    return sdf


def outlined(sdf: Sdf, half_width: float) -> Sdf:
    """A stroke of width ``2 * half_width`` centred on the edge of *sdf*."""
    return lambda x, y: abs(sdf(x, y)) - half_width


def union(*sdfs: Sdf) -> Sdf:
    """All shapes together."""
    return lambda x, y: min(sdf(x, y) for sdf in sdfs)


def transformed(sdf: Sdf, matrix: tuple[float, float, float, float]) -> Sdf:
    """*sdf* seen through a 2x2 orthogonal *matrix* ``(a, b, c, d)``: point -> (a*x + b*y, c*x + d*y)."""
    a, b, c, d = matrix
    return lambda x, y: sdf(a * x + b * y, c * x + d * y)


def shifted(sdf: Sdf, dx: float, dy: float) -> Sdf:
    """The same shape moved by ``(dx, dy)``."""
    return lambda x, y: sdf(x - dx, y - dy)


def coverage(distance: float) -> float:
    """Pixel coverage for a signed distance measured at the pixel centre."""
    return max(0.0, min(1.0, 0.5 - distance))
