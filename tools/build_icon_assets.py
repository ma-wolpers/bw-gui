"""Build the coverage masks of bw-gui's drawn icons (dev tool).

Run from the repo root whenever an icon's geometry changes::

    python tools/build_icon_assets.py            # writes src/bw_gui/assets/icons/
    python tools/build_icon_assets.py <folder>   # writes somewhere else (to compare)

The output is committed; the runtime never runs this script (``docs/ICON_CONTRACT.md``).
Each PNG is a *coverage mask*: white pixels whose alpha is the anti-aliased coverage
of the icon shape. ``bw_gui.theming._icons`` colours it with the foreground of the
button style at runtime, per state and theme. One file per icon and density:
``{name}_{density%}.png``, drawn on a 16 x 16 canvas at 96 DPI.

Why drawn icons: glyphs such as ☰ ◫ ⊟ ↺ ↻ ↔ ↕ ▾ ▸ are missing from Segoe UI, and Tk
falls back to a tiny substitute font. Masks look the same everywhere and scale
with the display density like the toggle indicators.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bw_gui.theming._png_codec import encode_rgba  # noqa: E402

from _sdf import Sdf, arc, coverage, outlined, polygon, polyline, rounded_box, shifted, transformed, union  # noqa: E402

OUT_DIR = ROOT / "src" / "bw_gui" / "assets" / "icons"
# Must match ``DENSITIES`` in ``bw_gui/theming/_toggle_assets.py`` (the runtime picks one).
DENSITIES = (1.0, 1.25, 1.5, 1.75, 2.0)
CANVAS = 16
STROKE = 0.8  # half width of a line in 96-DPI pixels (1.6 px lines)
MIRROR_X = (-1.0, 0.0, 0.0, 1.0)
SWAP_XY = (0.0, 1.0, 1.0, 0.0)


def _box(cx: float, cy: float, half_x: float, half_y: float) -> Sdf:
    """Outline of a slightly rounded rectangle centred at ``(cx, cy)``."""
    return outlined(shifted(rounded_box(half_x, half_y, 1.2), cx, cy), STROKE)


def _rotate_left() -> Sdf:
    """Open circle turning counter-clockwise, arrow head at its end."""
    radius, start, end = 5.2, 115.0, 65.0  # open at the top, the head points left
    body = arc(0.0, 1.0, radius, start, end, STROKE)
    angle = math.radians(end)
    tip = (radius * math.cos(angle), 1.0 - radius * math.sin(angle))
    tangent = (-math.sin(angle), -math.cos(angle))  # counter-clockwise direction on screen
    wings = []
    for turn in (math.radians(38), math.radians(-38)):
        back = (-tangent[0], -tangent[1])
        wx = back[0] * math.cos(turn) - back[1] * math.sin(turn)
        wy = back[0] * math.sin(turn) + back[1] * math.cos(turn)
        wings.append((tip[0] + 4.0 * wx, tip[1] + 4.0 * wy))
    head = polyline([wings[0], tip, wings[1]], STROKE)
    return union(body, head)


def _flip_horizontal() -> Sdf:
    """Dashed mirror axis, a filled triangle left and its outlined mirror image right."""
    axis = union(*(polyline([(0.0, a), (0.0, b)], 0.6) for a, b in ((-7.0, -5.0), (-2.6, -0.6), (1.8, 3.8), (6.2, 7.0))))
    left = polygon([(-2.0, -5.0), (-2.0, 5.0), (-7.2, 5.0)])
    right = outlined(polygon([(2.0, -5.0), (2.0, 5.0), (7.2, 5.0)]), 0.7)
    return union(axis, left, right)


def _view_preview() -> Sdf:
    """A page with three lines of text."""
    lines = [polyline([(-2.4, y), (2.4, y)], 0.6) for y in (-2.6, 0.0, 2.6)]
    return union(_box(0.0, 0.0, 4.8, 6.4), *lines)


def _view_editor() -> Sdf:
    """A pencil, writing down to the left."""
    body = polyline([(-2.6, 2.6), (4.4, -4.4)], 1.6)
    tip = polygon([(-2.27, 4.53), (-4.53, 2.27), (-6.4, 6.4)])
    return union(body, tip)


def _undo() -> Sdf:
    """An arrow to the left that comes back in a bow: unlike ``rotate_left`` no circle."""
    bow = union(polyline([(-5.6, -2.6), (2.0, -2.6)], STROKE), arc(2.0, 1.2, 3.8, -90.0, 90.0, STROKE),
                polyline([(2.0, 5.0), (-2.6, 5.0)], STROKE))
    return union(bow, polyline([(-2.6, -5.8), (-5.8, -2.6), (-2.6, 0.6)], STROKE))


def _pin() -> Sdf:
    """A drawing pin seen from the side."""
    head = polyline([(-3.2, -6.0), (3.2, -6.0)], STROKE)
    body = polygon([(-2.2, -6.0), (2.2, -6.0), (2.2, -1.6), (4.6, 1.2), (-4.6, 1.2), (-2.2, -1.6)])
    return union(head, body, polyline([(0.0, 1.2), (0.0, 6.4)], 0.6))


def _pointer() -> Sdf:
    """The arrow of the mouse pointer."""
    return polygon([(-4.2, -6.8), (-4.2, 5.2), (-1.4, 2.6), (0.5, 6.8), (2.7, 5.8), (0.9, 1.8), (4.8, 1.8)])


def _layers() -> Sdf:
    """Three sheets above each other: the same thing on every one of them."""
    sheet = polygon([(0.0, -6.6), (6.4, -3.0), (0.0, 0.6), (-6.4, -3.0)])
    below = [polyline([(-6.0, y), (0.0, y + 3.4), (6.0, y)], STROKE) for y in (0.2, 3.2)]
    return union(sheet, *below)


def _unlink() -> Sdf:
    """The two halves of a chain, pulled apart."""
    left = union(arc(-3.8, 0.0, 2.8, 90.0, 270.0, STROKE), *(polyline([(-3.8, y), (-1.9, y)], STROKE) for y in (-2.8, 2.8)))
    slash = polyline([(1.5, -6.2), (-1.5, 6.2)], 0.6)
    return union(left, transformed(left, MIRROR_X), slash)


def icon_shapes() -> dict[str, Sdf]:
    """Every icon by name (the names ``bw_gui.theming._icons.ICON_NAMES`` offers)."""
    rotate_left = _rotate_left()
    flip_horizontal = _flip_horizontal()
    undo = _undo()
    chevron_down = polyline([(-4.0, -2.0), (0.0, 2.0), (4.0, -2.0)], 1.0)
    return {
        "layout_stack": union(_box(0.0, -3.8, 6.2, 2.4), _box(0.0, 3.8, 6.2, 2.4)),
        "layout_columns": union(_box(-3.8, 0.0, 2.4, 6.2), _box(3.8, 0.0, 2.4, 6.2)),
        "layout_tabs": union(_box(0.0, -5.0, 6.2, 1.9), _box(0.0, 3.6, 6.2, 3.0),
                             polyline([(-6.2, 0.6), (-6.2, -0.8), (-1.8, -0.8), (-1.8, 0.6)], STROKE)),
        "rotate_left": rotate_left,
        "rotate_right": transformed(rotate_left, MIRROR_X),
        "flip_horizontal": flip_horizontal,
        "flip_vertical": transformed(flip_horizontal, SWAP_XY),
        "chevron_down": chevron_down,
        "chevron_right": transformed(chevron_down, SWAP_XY),
        "chevron_left": transformed(transformed(chevron_down, SWAP_XY), MIRROR_X),
        "view_preview": _view_preview(),
        "view_editor": _view_editor(),
        "undo": undo,
        "redo": transformed(undo, MIRROR_X),
        "pin": _pin(),
        "pointer": _pointer(),
        "layers": _layers(),
        "unlink": _unlink(),
    }


def render(shape: Sdf, density: float) -> tuple[int, int, bytearray]:
    """Rasterise *shape* at *density* into white RGBA pixels with coverage as alpha."""
    size = round(CANVAS * density)
    pixels = bytearray(size * size * 4)
    for py in range(size):
        for px in range(size):
            x = (px + 0.5 - size / 2) / density
            y = (py + 0.5 - size / 2) / density
            alpha = coverage(shape(x, y) * density)
            i = (py * size + px) * 4
            pixels[i:i + 4] = bytes((255, 255, 255, round(alpha * 255)))
    return size, size, pixels


def build(out_dir: Path = OUT_DIR) -> list[Path]:
    """Render every icon at every density into *out_dir*."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, shape in icon_shapes().items():
        for density in DENSITIES:
            path = out_dir / f"{name}_{round(density * 100)}.png"
            path.write_bytes(encode_rgba(*render(shape, density)))
            written.append(path)
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT_DIR
    for written_path in build(target):
        print(written_path)
