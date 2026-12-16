"""Contract tests for ``CountBox`` (docs/TOGGLE_CONTRACT.md, section "Counting: CountBox")."""

from __future__ import annotations

from tkinter import ttk

import pytest

from bw_gui.runtime import ui, widgets
from bw_gui.theming import configure_ttk_theme
from bw_gui.theming._theme_manager import DEFAULT_THEME
from bw_gui.theming._toggle_styles import COUNT_STYLE, image_spec, state_specs, toggle_image
from bw_gui.widgets import CountBox

SHIFT, CTRL = 0x1, 0x4


@pytest.fixture
def root(_shared_tk_root, monkeypatch):
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)
    reported: list[BaseException] = []
    monkeypatch.setattr(_shared_tk_root, "report_callback_exception",
                        lambda exc_type, exc, tb: reported.append(exc))
    _shared_tk_root.reported = reported
    yield _shared_tk_root
    for child in _shared_tk_root.winfo_children():
        child.destroy()


@pytest.fixture
def shown(root):
    """A mapped toplevel of its own (mouse events need a real size).

    Not the shared root: packing into it would leave the root at the box's size for
    every later test (Tk keeps a window's propagated size after its children die).
    """
    top = ui.Toplevel(root)
    top.geometry("+3000+3000")
    top.update()
    yield top
    top.destroy()


def _box(root, value: int = 0, maximum: int = 3, on_change=None) -> tuple[CountBox, object]:
    var = ui.IntVar(master=root, value=value)
    return CountBox(root, text="Je Fehler", variable=var, maximum=maximum, on_change=on_change), var


def _shown_text(box: CountBox) -> str:
    return str(box._number.cget("text"))


def _click(root, part, state: int = 0, x: int = 2, y: int = 2) -> None:
    """A synthetic mouse click on a mapped part of the box with the given modifier state."""
    part.event_generate("<Enter>", x=x, y=y)
    part.event_generate("<ButtonPress-1>", x=x, y=y, state=state)
    part.event_generate("<ButtonRelease-1>", x=x, y=y, state=state | 0x100)
    root.update()


# --- constructor ----------------------------------------------------------------------

def test_constructor_validates_variable_maximum_and_text(root) -> None:
    with pytest.raises(TypeError):
        CountBox(root, text="x", variable=ui.BooleanVar(master=root), maximum=3)
    with pytest.raises(TypeError):
        CountBox(root, text="x", variable=ui.IntVar(master=root), maximum=2.5)
    with pytest.raises(TypeError):
        CountBox(root, text="x", variable=ui.IntVar(master=root), maximum=True)
    with pytest.raises(ValueError):
        CountBox(root, text="x", variable=ui.IntVar(master=root), maximum=0)
    with pytest.raises(ValueError):
        CountBox(root, text="  ", variable=ui.IntVar(master=root), maximum=3)


# --- counting -------------------------------------------------------------------------

def test_invoke_counts_up_wraps_to_zero_and_reports_the_requested_count(root) -> None:
    received: list[int] = []
    box, var = _box(root, on_change=received.append)
    seen: list[int] = []
    var.trace_add("write", lambda *_: seen.append(var.get()))
    for _ in range(4):
        box.invoke()
    assert received == [1, 2, 3, 0] and seen == [1, 2, 3, 0] and var.get() == 0


def test_step_back_from_zero_wraps_to_the_maximum(root) -> None:
    received: list[int] = []
    box, var = _box(root, on_change=received.append)
    box.invoke(-1)
    box.invoke(-1)
    assert received == [3, 2] and var.get() == 2


def test_the_number_shows_on_the_filled_box_and_nothing_on_the_empty_one(root) -> None:
    received: list[int] = []
    box, var = _box(root, on_change=received.append)
    assert _shown_text(box) == "" and box._number.instate(["!selected"])
    var.set(2)                                           # programmatic: no callback
    assert _shown_text(box) == "2" and box._number.instate(["selected"]) and received == []
    var.set(0)
    assert _shown_text(box) == "" and box._number.instate(["!selected"])


def test_count_is_clamped_to_the_range(root) -> None:
    box, var = _box(root, value=9)
    assert box.count() == 3 and _shown_text(box) == "3"
    var.set(-4)
    assert box.count() == 0


def test_without_callback_the_variable_still_counts(root) -> None:
    box, var = _box(root)
    box.invoke()
    assert var.get() == 1


def test_exception_rolls_back_and_is_reported(root) -> None:
    def reject(_count: int) -> None:
        raise RuntimeError("not saved")

    box, var = _box(root, value=1, on_change=reject)
    box.invoke()
    assert var.get() == 1 and _shown_text(box) == "1"
    assert [type(exc) for exc in root.reported] == [RuntimeError]


def test_reentrant_invoke_changes_nothing(root) -> None:
    received: list[int] = []
    box_holder: list[CountBox] = []

    def on_change(count: int) -> None:
        received.append(count)
        box_holder[0].invoke()                           # re-entrant: ignored

    box, var = _box(root, on_change=on_change)
    box_holder.append(box)
    box.invoke()
    assert received == [1] and var.get() == 1


def test_disabled_greys_every_part_and_ignores_invoke(root) -> None:
    received: list[int] = []
    box, var = _box(root, value=1, on_change=received.append)
    box.state(["disabled"])
    assert box.instate(["disabled"]) and box._number.instate(["disabled"]) and box._caption.instate(["disabled"])
    box.invoke()
    assert received == [] and var.get() == 1
    assert box._number.instate(["selected"])            # the count stays visible, greyed
    box.state(["!disabled"])
    box.invoke()
    assert received == [2]


# --- mouse ----------------------------------------------------------------------------

@pytest.mark.parametrize("state, expected", [(0, 2), (CTRL, 2), (SHIFT, 0), (CTRL | SHIFT, 0)])
def test_click_counts_up_shift_click_counts_down_ctrl_changes_nothing(shown, state: int, expected: int) -> None:
    received: list[int] = []
    box, var = _box(shown, value=1, on_change=received.append)
    box.pack()
    shown.update()
    _click(shown, box._number, state)
    assert var.get() == expected and received == [expected]


def test_the_caption_is_part_of_the_click_target(shown) -> None:
    box, var = _box(shown)
    box.pack()
    shown.update()
    _click(shown, box._caption)
    assert var.get() == 1


def test_release_outside_and_disabled_clicks_do_nothing(shown) -> None:
    box, var = _box(shown)
    box.pack()
    shown.update()
    _click(shown, box._number, x=-50, y=-50)
    assert var.get() == 0
    box.state(["disabled"])
    _click(shown, box._number)
    assert var.get() == 0


def test_hover_marks_the_number_active(shown) -> None:
    box, _var = _box(shown)
    box.pack()
    shown.update()
    box._caption.event_generate("<Enter>", x=2, y=2)
    assert box._number.instate(["active"])
    box._caption.event_generate("<Leave>", x=2, y=2)
    assert box._number.instate(["!active"])


# --- look -----------------------------------------------------------------------------

def test_image_spec_follows_the_state_table(root) -> None:
    spec = image_spec(root, "countbox")
    specs = state_specs("countbox")
    assert spec[0] == str(toggle_image(root, "countbox", "off-rest"))
    assert len(spec) == 1 + 2 * (len(specs) - 1)
    assert dict(zip(spec[1::2], spec[2::2]))["disabled selected"] == str(toggle_image(root, "countbox", "on-muted"))


def test_number_style_scales_with_the_density_and_keeps_the_gap(root) -> None:
    font = root.tk.splitlist(ttk.Style(root).lookup(COUNT_STYLE, "font"))
    assert int(font[1]) < 0 and "bold" in font           # pixel size, not points: grows with the box
    padding = [int(value) for value in root.tk.splitlist(ttk.Style(root).lookup(COUNT_STYLE, "padding"))]
    assert padding[0] == 0 and padding[2] > 0            # the label gap is right padding


def test_on_a_surface_the_box_takes_its_background(root) -> None:
    surface = widgets.Frame(root, style="Surface.TFrame")
    box = CountBox(surface, text="x", variable=ui.IntVar(master=root), maximum=2)
    assert str(box._number.tk.call(box._number._w, "cget", "-style")) == "Surface.CountBox.TLabel"
    assert str(box._caption.tk.call(box._caption._w, "cget", "-style")) == "Surface.CountBoxCaption.TLabel"
