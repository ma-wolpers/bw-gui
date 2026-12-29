"""Geometry of a turned box and its grips (pure)."""

from __future__ import annotations

import math

import pytest

from bw_gui.contracts.oriented_box import Grip, GripKind, OrientedBox, dragged, line_box, scaled_by, snapped_to_axis

ANGLES = (0.0, 15.0, 90.0, 137.0, 270.0)
CORNERS = [(h, v) for h in (-1, 1) for v in (-1, 1)]
SIDES = [(h, v) for h in (-1, 0, 1) for v in (-1, 0, 1) if h or v]


def _close(first, second):
    return first == pytest.approx(second, abs=1e-6)


def _moved(point, dx, dy):
    return point[0] + dx, point[1] + dy


def test_the_angle_turns_counter_clockwise_on_a_screen():
    box = OrientedBox(100, 100, 40, 20, 90)
    assert _close(box.point(1, 0), (100, 80))  # the right edge points up
    assert _close(box.point(0, -1), (90, 100))  # the top edge points left
    assert box.bounds() == pytest.approx((90, 80, 110, 120))


@pytest.mark.parametrize("angle", ANGLES)
def test_local_and_page_coordinates_are_inverse(angle):
    box = OrientedBox(10, 20, 40, 20, angle)
    assert _close(box.to_local(*box.to_page(7, -3)), (7, -3))
    assert box.contains(*box.point(1, 1), margin=1e-6) and not box.contains(*box.to_page(21, 0))
    assert box.contains(*box.to_page(21, 0), margin=2)


@pytest.mark.parametrize("kind", list(GripKind))
@pytest.mark.parametrize("angle", ANGLES)
def test_nothing_moved_means_nothing_changed(kind, angle):
    box = OrientedBox(10, 20, 40, 20, angle)
    assert dragged(box, Grip(kind, 1, 1 if kind is not GripKind.END else 0), (33, 44), (33, 44), least=500) == box


@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize(("h", "v"), CORNERS)
def test_scaling_keeps_the_opposite_corner_and_the_proportions(angle, h, v):
    box = OrientedBox(100, 100, 40, 20, angle)
    corner, fixed = box.point(h, v), box.point(-h, -v)
    pointer = (fixed[0] + 1.5 * (corner[0] - fixed[0]), fixed[1] + 1.5 * (corner[1] - fixed[1]))
    result = dragged(box, Grip(GripKind.SCALE, h, v), corner, pointer)
    assert (result.width, result.height, result.angle_deg) == pytest.approx((60, 30, angle))
    assert _close(result.point(-h, -v), fixed) and _close(result.point(h, v), pointer)


def test_a_grip_taken_beside_its_corner_does_not_jump():
    box = OrientedBox(100, 100, 40, 20)
    result = dragged(box, Grip(GripKind.SCALE, 1, 1), (135, 125), (135.4, 125.2))
    assert result.width == pytest.approx(40.4) and result.height == pytest.approx(20.2)


@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize(("h", "v"), SIDES)
def test_stretching_moves_only_the_side_that_was_taken(angle, h, v):
    box = OrientedBox(100, 100, 40, 20, angle)
    grab = box.point(h, v)
    result = dragged(box, Grip(GripKind.STRETCH, h, v), grab, box.to_page(h * 20 + 6 * h, v * 10 + 4 * v))
    assert (result.width, result.height) == pytest.approx((40 + 6 * abs(h), 20 + 4 * abs(v)))
    assert _close(result.point(-h, -v), box.point(-h, -v))


@pytest.mark.parametrize("kind", [GripKind.SCALE, GripKind.STRETCH])
def test_dragging_across_the_fixed_corner_stops_at_the_least_size(kind):
    box = OrientedBox(100, 100, 40, 20)
    result = dragged(box, Grip(kind, 1, 1), (120, 110), (-500, -500), least=5)
    assert max(result.width, result.height) == pytest.approx(5) and min(result.width, result.height) > 0
    assert _close(result.point(-1, -1), (80, 90))


@pytest.mark.parametrize("side", [-1, 1])
def test_an_end_follows_the_pointer_and_the_other_stays(side):
    box = OrientedBox(100, 100, 40, 6, 15)
    fixed, end = box.point(-side, 0), box.point(side, 0)
    target = _moved(end, 13, -21)
    result = dragged(box, Grip(GripKind.END, side), end, target)
    assert _close(result.point(-side, 0), fixed) and _close(result.point(side, 0), target)
    assert result.height == 6 and result.width == pytest.approx(math.dist(fixed, target))


def test_a_line_never_gets_shorter_than_the_least_length():
    box = OrientedBox(100, 100, 40, 6)
    for pointer in ((81, 100), (80, 100), (80, 99)):
        result = dragged(box, Grip(GripKind.END, 1), (120, 100), pointer, least=8)
        assert result.width == pytest.approx(8) and _close(result.point(-1, 0), (80, 100))


def test_a_line_snaps_only_when_it_is_almost_level_or_upright():
    assert snapped_to_axis((0, 0), (100, 4), 3) == (100, 0)
    assert snapped_to_axis((0, 0), (100, 6), 3) == (100, 6)
    assert snapped_to_axis((0, 0), (-4, -100), 3) == (0, -100)
    assert snapped_to_axis((0, 0), (100, 4), 0) == (100, 4)
    result = dragged(OrientedBox(50, 0, 100, 6), Grip(GripKind.END, 1), (100, 0), (100, 4), axis_tolerance_deg=3)
    assert result.angle_deg == 0.0


def test_turning_follows_the_pointer_around_the_centre():
    box = OrientedBox(100, 100, 40, 20, 350)
    grip = Grip(GripKind.ROTATE)
    assert dragged(box, grip, (100, 60), (60, 100)).angle_deg == pytest.approx(80)  # a quarter to the left
    assert dragged(box, grip, (100, 60), (140, 100)).angle_deg == pytest.approx(260)
    assert dragged(box, grip, (100, 60), (100, 100)) == box  # no direction at the centre itself


def test_line_box_and_scaled_by():
    box = line_box((10, 10), (10, -30), 4)
    assert (box.width, box.height, box.angle_deg) == (40, 4, 90)
    assert _close(box.point(1, 0), (10, -30))
    assert line_box((5, 5), (5, 5), 4) == OrientedBox(5, 5, 0, 4, 0)
    assert scaled_by(OrientedBox(0, 0, 10, 20), 2, 0, 0) == OrientedBox(0, 0, 20, 40)
