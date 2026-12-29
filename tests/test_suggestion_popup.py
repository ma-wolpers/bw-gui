"""The suggestion list beside a text field (real Tk, monitor mocked)."""

from __future__ import annotations

import sys

import pytest

import bw_gui.runtime.screen_placement as sp
from bw_gui.contracts.screen_geometry import MonitorInfo, MonitorSource, Rect
from bw_gui.runtime import close_topmost, overlay_state, ui
from bw_gui.theming._theme_manager import get_theme
from bw_gui.theming._ttk_theme import configure_ttk_theme
from bw_gui.widgets import Suggestion, SuggestionPopup, caret_rect

NEAR = Rect(100, 50, 102, 66)
ROWS = (
    Suggestion("Rechenweg fehlt", 1),
    Suggestion("Einheit fehlt", 2, "Einheit", "Größen brauchen eine Einheit."),
    Suggestion("Gut!", 3),
)


@pytest.fixture
def field(_shared_tk_root, monkeypatch):
    """A text field with the focus, and every list a test makes is gone afterwards."""
    root = _shared_tk_root
    work = Rect(0, 0, 1200, 600)
    monkeypatch.setattr(sp, "get_monitor_info", lambda *_a, **_k: MonitorInfo(work, work, MonitorSource.WIN32, True))
    frame = ui.Frame(root)
    frame.pack()
    text = ui.Text(frame, width=20, height=3)
    text.pack()
    root.update()
    text.focus_set()
    yield text
    frame.destroy()
    for child in root.winfo_children():
        if child.winfo_class() == "Toplevel":
            child.destroy()


def _open(field, taken=None, rows=ROWS, **options) -> SuggestionPopup:
    popup = SuggestionPopup(field, (taken if taken is not None else []).append, **options)
    popup.show(rows, NEAR)
    field.update()  # rows have a place only once the list is on the screen
    return popup


def test_it_is_open_exactly_while_it_has_suggestions(field):
    popup = SuggestionPopup(field, print)
    assert not popup.visible and popup.items == () and popup.selected is None
    popup.hide()  # nothing to hide yet
    popup.show(ROWS, NEAR)
    assert popup.visible and popup.items == ROWS and overlay_state(field).menu_open
    assert popup._popup.state() == "normal"
    popup.show((), NEAR)
    assert not popup.visible and popup._popup.state() == "withdrawn" and not overlay_state(field).menu_open


def test_escape_from_the_program_closes_it_without_a_rest(field):
    taken = []
    popup = _open(field, taken)
    window = popup._popup
    assert close_topmost(field)
    assert not popup.visible and popup.items == () and popup.accept() is False and taken == []
    popup.show(ROWS, NEAR)
    assert popup._popup is window and popup.visible  # the same window again


def test_preselect_marks_the_first_row_and_the_ends_stop(field):
    popup = _open(field)
    assert popup.selected == ROWS[0]
    assert popup.move(-1) and popup.selected == ROWS[0]
    assert popup.move(1) and popup.selected == ROWS[1]
    assert popup.move(5) and popup.move(1) and popup.selected == ROWS[2]


def test_without_preselect_keys_stay_with_the_text_until_a_row_is_picked(field):
    taken = []
    popup = _open(field, taken, preselect=False)
    assert popup.selected is None and popup.accept() is False and popup.move(-1) is False and popup.visible
    assert popup.move(1) and popup.selected == ROWS[0]
    assert popup.move(-1) and popup.selected is None and popup.accept() is False
    popup.move(1)
    assert popup.accept() is True and taken == [ROWS[0]]


def test_closed_the_commands_are_not_for_the_list(field):
    popup = SuggestionPopup(field, print)
    assert (popup.move(1), popup.accept()) == (False, False)


def test_accepting_reports_once_after_closing_and_may_open_again(field):
    seen = []

    def on_accept(item):
        seen.append((item.value, popup.visible))
        if item.value == 1:
            popup.show((Suggestion("Folge", 9),), NEAR)

    popup = SuggestionPopup(field, on_accept)
    popup.show(ROWS, NEAR)
    assert popup.accept() and seen == [(1, False)]
    assert popup.visible and popup.selected.value == 9


def test_an_error_while_accepting_meets_a_closed_list(field):
    def on_accept(_item):
        raise RuntimeError("aus dem Programm")

    popup = SuggestionPopup(field, on_accept)
    popup.show(ROWS, NEAR)
    with pytest.raises(RuntimeError):
        popup.accept()
    assert not popup.visible and not overlay_state(field).menu_open


def _row_y(popup, index: int) -> int:
    x, y, _width, height = popup._list.bbox(index)
    return y + height // 2


def test_the_mouse_marks_and_takes_a_row_and_the_text_keeps_the_focus(field):
    taken = []
    popup = _open(field, taken, preselect=False)
    popup._list.event_generate("<Motion>", x=5, y=_row_y(popup, 1))
    assert popup.selected == ROWS[1] and taken == []
    popup._list.event_generate("<Button-1>", x=5, y=_row_y(popup, 2))
    popup._list.event_generate("<B1-Motion>", x=5, y=_row_y(popup, 2))
    popup._list.event_generate("<ButtonRelease-1>", x=5, y=_row_y(popup, 2))
    assert popup.selected == ROWS[2] and popup.visible and taken == []
    assert popup._popup.focus_lastfor() is not popup._list and field.focus_lastfor() is field
    popup._on_second_press(type("Press", (), {"y": _row_y(popup, 2)})())
    assert taken == [ROWS[2]] and not popup.visible


def test_the_mouse_brings_the_explanation_along_and_draws_a_row_only_once(field, monkeypatch):
    popup = _open(field)
    popup._list.event_generate("<Motion>", x=5, y=_row_y(popup, 1))
    assert popup._detail.winfo_manager() == "pack"
    marked = []
    monkeypatch.setattr(popup, "_mark", marked.append)
    popup._list.event_generate("<Motion>", x=9, y=_row_y(popup, 1))
    assert marked == []  # still the same row
    monkeypatch.undo()
    popup._list.event_generate("<Button-1>", x=5, y=_row_y(popup, 0))
    assert not popup._detail.winfo_manager()
    popup._list.event_generate("<Button-1>", x=5, y=_row_y(popup, 1))
    assert popup._detail.winfo_manager() == "pack"


def test_a_pointer_that_only_rests_there_marks_nothing(field, monkeypatch):
    popup = SuggestionPopup(field, print, preselect=False)
    popup.show(ROWS, NEAR)
    field.update()
    y = _row_y(popup, 1)
    popup._resting_pointer = (popup._list.winfo_rootx() + 5, popup._list.winfo_rooty() + y)
    popup._list.event_generate("<Motion>", x=5, y=y)
    assert popup.selected is None
    popup._list.event_generate("<Motion>", x=6, y=y)
    assert popup.selected == ROWS[1]


def test_the_wheel_scrolls_a_long_list(field):
    popup = _open(field, rows=[Suggestion(f"Zeile {number}") for number in range(30)])
    assert popup._list.cget("height") == 8
    popup._list.event_generate("<MouseWheel>", delta=-120, x=5, y=5)
    assert popup._list.nearest(0) == 3 and popup.selected.label == "Zeile 0"


def test_the_explanation_shows_only_where_there_is_one(field):
    popup = _open(field)
    narrow = popup._popup.winfo_reqwidth()
    assert not popup._detail.winfo_manager()
    popup.move(1)
    assert popup._detail.winfo_manager() == "pack" and popup._popup.winfo_reqwidth() > narrow
    assert (popup._detail_title.cget("text"), popup._detail_text.cget("text")) == ("Einheit", "Größen brauchen eine Einheit.")
    popup.move(1)
    assert not popup._detail.winfo_manager()


@pytest.mark.parametrize(("width", "least", "most"), [("compact", 32, 72), ("normal", 40, 90), ("wide", 46, 110)])
def test_the_width_follows_the_longest_label_within_its_step(field, width, least, most):
    popup = SuggestionPopup(field, print)
    for label, expected in (("kurz", least), ("x" * 60, 62), ("x" * 300, most)):
        popup.show((Suggestion(label),), NEAR, width=width)
        assert popup._list.cget("width") == expected


def test_it_opens_below_the_caret_or_above_at_the_lower_edge(field):
    popup = _open(field)
    assert (popup._popup.winfo_x(), popup._popup.winfo_y()) == (100, 68)
    popup.show(ROWS, Rect(100, 580, 102, 596))
    field.update_idletasks()
    assert popup._popup.winfo_y() + popup._popup.winfo_height() == 578


def test_the_caret_is_found_on_the_screen_unless_scrolled_away(field):
    field.insert("1.0", "eins\nzwei")
    field.mark_set("insert", "2.0")
    field.update_idletasks()
    x, y, _width, height = field.bbox("insert")
    rect = caret_rect(field)
    assert (rect.left, rect.top, rect.height) == (field.winfo_rootx() + x, field.winfo_rooty() + y, height)
    field.insert("end", "\n" * 50)
    field.see("end")
    field.update_idletasks()
    assert caret_rect(field) is None


def test_a_theme_switch_colours_it_also_while_hidden(field):
    configure_ttk_theme(field.winfo_toplevel(), theme_key="mono_day")
    try:
        popup = _open(field)
        popup.hide()
        configure_ttk_theme(field.winfo_toplevel(), theme_key="midnight_cyan")
        theme = get_theme("midnight_cyan")
        assert popup._popup.cget("background") == theme["border"]
        assert popup._list.cget("background") == theme["bg_surface"] == popup._detail.cget("background")
    finally:
        configure_ttk_theme(field.winfo_toplevel(), theme_key="mono_day")


def test_showing_again_and_again_leaves_nothing_behind(field):
    popup = _open(field)
    popup.hide()
    window = str(popup._popup)
    before = str(field.tk.call("bind", window, "<Destroy>"))
    for _ in range(5):
        popup.show(ROWS, NEAR)
        popup.hide()
    assert str(field.tk.call("bind", window, "<Destroy>")) == before
    assert overlay_state(field).entries == ()


def test_a_destroyed_window_is_a_closed_list_and_the_next_show_builds_a_new_one(field):
    popup = _open(field)
    popup._popup.destroy()
    assert not popup.visible and popup.move(1) is False and not overlay_state(field).menu_open
    popup.show(ROWS, NEAR)
    assert popup.visible and popup._popup.state() == "normal"


@pytest.mark.skipif(sys.platform != "win32", reason="window attribute of Windows")
def test_windows_is_told_not_to_activate_it(field):
    import ctypes

    from bw_gui.runtime.platform import _native_window

    popup = _open(field)
    popup.hide()
    popup.show(ROWS, NEAR)
    assert ctypes.windll.user32.GetWindowLongW(_native_window(popup._popup), -20) & 0x08000000
