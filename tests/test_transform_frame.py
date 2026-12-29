"""TransformFrame on a real Tk root: what is drawn where, hit test, mouse pointer, theme, lifecycle (off-screen window)."""

from __future__ import annotations

import math

import pytest

from bw_gui.contracts.oriented_box import Grip, GripKind, OrientedBox
from bw_gui.runtime import ui
from bw_gui.theming import configure_ttk_theme
from bw_gui.theming._theme_manager import get_theme
from bw_gui.widgets.transform_frame import TAG, TransformFrame, corner_grips, end_grips, stretch_grips

TURN = Grip(GripKind.ROTATE)
FLIPS = (Grip(GripKind.FLIP_HORIZONTAL), Grip(GripKind.FLIP_VERTICAL))


@pytest.fixture
def canvas(_shared_tk_root):
    top = ui.Toplevel(_shared_tk_root)
    top.geometry("600x500-3000+0")
    widget = ui.Canvas(top, scrollregion=(0, 0, 600, 500))
    widget.pack(fill="both", expand=True)
    top.update()
    yield widget
    top.destroy()


def _visible(canvas):
    return [item for item in canvas.find_withtag(TAG) if canvas.itemcget(item, "state") != "hidden"]


def test_every_grip_is_found_where_it_is_drawn(canvas):
    frame = TransformFrame(canvas)
    for grips, count in ((corner_grips(), 4), (stretch_grips(), 8), (end_grips(), 2)):
        frame.show(OrientedBox(300, 250, 120, 80, 20), grips, flips=True)
        places = frame.places
        assert len(places) == count + 3
        for grip, (x, y) in places.items():
            assert frame.grip_at(x + 1, y - 1) == grip
    assert frame.grip_at(300, 250) is None


@pytest.mark.parametrize("size", [(3, 3), (14, 16), (200, 6)])
def test_the_middle_of_a_small_object_stays_free(canvas, size):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, *size, 30), corner_grips(), flips=True)
    assert frame.grip_at(300, 250) is None
    frame.show(OrientedBox(300, 250, *size, 30), end_grips(), rotate=False)
    assert frame.grip_at(300, 250) is None


def test_of_two_grips_in_reach_the_nearer_one_is_taken(canvas):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 5, 5), stretch_grips(), rotate=False)
    corner, edge = frame.places[Grip(GripKind.STRETCH, 1, 1)], frame.places[Grip(GripKind.STRETCH, 1, 0)]
    assert math.dist(corner, edge) < 16
    assert frame.grip_at(corner[0], corner[1] - 5) == Grip(GripKind.STRETCH, 1, 1)
    assert frame.grip_at(edge[0], edge[1] + 5) == Grip(GripKind.STRETCH, 1, 0)


def test_the_ends_of_a_line_lie_on_the_line(canvas):
    frame = TransformFrame(canvas)
    box = OrientedBox(300, 250, 200, 6, 30)
    frame.show(box, end_grips(), rotate=False)
    assert frame.places[Grip(GripKind.END, 1)] == pytest.approx(box.point(1, 0))
    assert len(frame.places) == 2


@pytest.mark.parametrize("centre", [(300, 250), (300, 12), (300, 488), (14, 250), (586, 250)])
@pytest.mark.parametrize("angle", [0, 45, 90, 180, 200])
def test_turning_point_and_arrows_never_cover_each_other(canvas, centre, angle):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(*centre, 20, 20, angle), corner_grips(), flips=True)
    places = frame.places
    for flip in FLIPS:
        assert math.dist(places[flip], places[TURN]) > 18
        assert frame.grip_at(*places[flip]) == flip
    assert frame.grip_at(*places[TURN]) == TURN


@pytest.mark.parametrize("centre", [(300, 12), (300, 488), (5, 250), (595, 250)])
def test_near_the_edge_of_the_page_everything_stays_reachable(canvas, centre):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(*centre, 10, 10), corner_grips(), flips=True)
    for grip in (TURN, *FLIPS):
        x, y = frame.places[grip]
        assert 0 < x < 600 and 0 < y < 500


@pytest.mark.parametrize("angle", [0, 15, 180])
@pytest.mark.parametrize("way", range(24, 70, 5))
def test_the_line_below_a_small_object_is_free_for_the_next_one(canvas, way, angle):
    """Signs are set one below the other; an arrow there would turn the last one upside down instead."""
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 16, 18, angle), corner_grips(), flips=True)
    for aside in range(-20, 21, 4):
        found = frame.grip_at(300 + aside, 250 + way)
        assert found not in FLIPS and (found != TURN or angle == 180)  # turned upside down its turning point is below


def test_moving_the_frame_makes_no_new_items(canvas):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 100, 60), corner_grips(), flips=True)
    items = canvas.find_withtag(TAG)
    for step in range(5):
        frame.show(OrientedBox(300 + step, 250, 100 + step, 60, step), corner_grips(), flips=True)
    assert canvas.find_withtag(TAG) == items


def test_another_kind_of_object_shows_only_its_own_grips(canvas):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 100, 60), stretch_grips(), flips=True)
    frame.show(OrientedBox(300, 250, 100, 6), end_grips(), rotate=False)
    assert len(_visible(canvas)) == 3  # line and two ends
    frame.hide()
    assert _visible(canvas) == [] and not frame.visible and frame.grip_at(300, 250) is None


def test_several_objects_get_outlines_without_grips(canvas):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(100, 100, 60, 40), corner_grips(), flips=True)
    frame.show_several([OrientedBox(100, 100, 60, 40), OrientedBox(300, 200, 80, 40, 90), OrientedBox(200, 300, 50, 50)])
    assert frame.visible and frame.places == {} and frame.grip_at(66, 76) is None
    items = _visible(canvas)
    assert [canvas.type(item) for item in items] == ["line"] * 3
    assert canvas.bbox(items[1]) == pytest.approx((276, 156, 324, 244), abs=2)  # turned, with the usual distance
    frame.show_several([OrientedBox(100, 100, 60, 40)])
    assert len(_visible(canvas)) == 1
    frame.show(OrientedBox(100, 100, 60, 40), corner_grips())
    assert len(frame.places) == 5 and len(_visible(canvas)) == 7


def test_the_selection_rectangle_lies_exactly_between_its_corners(canvas):
    frame = TransformFrame(canvas)
    frame.show_several([OrientedBox(100, 100, 60, 40)], band=(250, 90, 180, 40))
    _outline, band = _visible(canvas)
    xs, ys = canvas.coords(band)[::2], canvas.coords(band)[1::2]
    assert (min(xs), min(ys), max(xs), max(ys)) == (180, 40, 250, 90)
    frame.show_several([], band=(10, 10, 10, 10))
    assert frame.visible and len(_visible(canvas)) == 1
    frame.show_several([])
    assert not frame.visible and _visible(canvas) == []


def test_several_outlines_follow_the_theme(canvas):
    frame = TransformFrame(canvas)
    frame.show_several([OrientedBox(100, 100, 60, 40), OrientedBox(300, 200, 80, 40)])
    try:
        for key in ("mono_day", "midnight_cyan"):
            configure_ttk_theme(canvas, key)
            assert [canvas.itemcget(item, "fill") for item in _visible(canvas)] == [get_theme(key)["accent"]] * 2
    finally:
        configure_ttk_theme(canvas, None)


def test_it_comes_back_after_the_program_deleted_everything(canvas):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 100, 60), corner_grips())
    count = len(_visible(canvas))
    canvas.delete("all")
    frame.show(OrientedBox(300, 250, 100, 60), corner_grips())
    assert len(_visible(canvas)) == count
    canvas.delete("all")
    frame.hide()


def test_the_mouse_pointer_shows_the_grip_and_the_program_gets_its_own_back(canvas):
    canvas.configure(cursor="pencil")
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 100, 60), corner_grips(), flips=True)
    x, y = frame.places[Grip(GripKind.SCALE, 1, 1)]
    canvas.event_generate("<Motion>", x=int(x), y=int(y))
    assert canvas.cget("cursor") not in ("pencil", "")
    x, y = frame.places[FLIPS[0]]
    canvas.event_generate("<Motion>", x=int(x), y=int(y))
    assert canvas.cget("cursor") == "hand2"
    canvas.event_generate("<Motion>", x=300, y=250)
    assert canvas.cget("cursor") == "pencil"
    canvas.event_generate("<Motion>", x=int(x), y=int(y))
    frame.hide()
    assert canvas.cget("cursor") == "pencil"


def test_a_theme_switch_recolours_the_frame(canvas):
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(300, 250, 100, 60), corner_grips())
    try:
        for key in ("mono_day", "midnight_cyan"):
            configure_ttk_theme(canvas, key)
            outline = canvas.find_withtag(TAG)[0]
            assert canvas.itemcget(outline, "fill") == get_theme(key)["accent"]
    finally:
        configure_ttk_theme(canvas, None)


def test_a_destroyed_canvas_ends_it_silently(_shared_tk_root):
    top = ui.Toplevel(_shared_tk_root)
    canvas = ui.Canvas(top)
    frame = TransformFrame(canvas)
    frame.show(OrientedBox(30, 25, 10, 6), corner_grips())
    top.destroy()
    frame.show(OrientedBox(30, 25, 10, 6), corner_grips())
    assert not frame.visible
    frame.hide()
    configure_ttk_theme(_shared_tk_root, None)
