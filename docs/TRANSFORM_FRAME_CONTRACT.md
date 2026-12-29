# Transform Frame Contract

The frame with grips that drawing programs show around a selected object. Two parts:

| Module | Responsibility |
|---|---|
| `bw_gui.contracts.oriented_box` | pure: `OrientedBox` (a box turned around its centre), `Grip`, `GripKind`, `dragged` (what a drag makes of the box), `line_box`, `scaled_by`, `snapped_to_axis` |
| `bw_gui.widgets.TransformFrame` | draws the frame, `grip_at(x, y)`, mouse pointer over the grips |

**The frame reports nothing and binds no clicks.** The program has one press-drag-release gesture on the canvas (`bind_drag`). At the press it asks `grip_at` first and then its own objects; while dragging it computes `dragged(...)`, turns the box into its own data and calls `show` with the result. Only the program knows what a size means (a font size, a length) and what one undo step is.

## `TransformFrame(canvas)`

- `show(box, grips, *, rotate=True, flips=False)` shows the frame or moves it. All coordinates are canvas coordinates.
  - `corner_grips()`: four corners, proportions stay (`GripKind.SCALE`)
  - `stretch_grips()`: four corners and four edges, width and height freely (`STRETCH`)
  - `end_grips()`: the two ends of a line (`END`); a line needs no turning point
  - `rotate`: turning point over the box; `flips`: two arrows to mirror, which are buttons, not grips to drag
- `show_several(boxes, *, band=None)` replaces that by an outline around each box, without grips: several objects are selected. `band` is the rectangle the user is pulling up to select, drawn exactly between its two corners. No boxes and no band is the same as `hide`. There is no common frame around several objects; what a size or angle means for all of them is the program's rule.
- `hide()`, `visible`, `places` (where each grip is drawn)
- `grip_at(x, y) -> Grip | None`: the nearest grip within 8 px (arrows 10 px). The caller asks it **before** its objects, so a grip wins over what lies below.

**Room to take the object itself.** The frame keeps 4 px distance and is at least 30 px wide and high. The middle of a tiny object therefore stays free of grips.

**Near the edge.** If the turning point has no room above, it goes below. The arrows stand above, to both sides of the turning point, and go below only without room there: the next mark is mostly set below the last one, and that click must not hit an arrow. At the left and right edge they move inwards. Room is the canvas' scroll region, without one its size. The arrows never cover the turning point.

**Cost and lifetime.** While dragging, `show` moves its items and creates none. If the program called `canvas.delete("all")`, the next `show` draws them again. A theme switch recolours them. When the canvas is destroyed the frame ends silently.

**Mouse pointer.** Over a grip the canvas gets a fitting pointer (double arrows follow the turned box in steps of 45°); beside the grips, on leaving and on `hide` it gets back the one the program had set.

## `dragged(box, grip, grab, pointer, *, least=1.0, axis_tolerance_deg=0.0)`

- `box` is the box **at the grab**, not the last one. The result depends only on the way from `grab` to `pointer`. So nothing jumps when a grip is taken beside its corner, and rounding does not add up.
- The opposite corner, edge or end stays in place. Dragging across it stops at `least`; the box never turns inside out.
- `ROTATE` returns the angle as it is, in [0, 360). Steps (15°) are the program's rule.
- `axis_tolerance_deg` pulls a line level or upright if it almost is; 0 switches that off.
- Angles turn counter-clockwise as seen, y points down.

Tests: `tests/test_oriented_box.py`, `tests/test_transform_frame.py`.
