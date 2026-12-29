"""``ButtonRows``: which buttons there are, what a click does, and that the same list again changes nothing."""

from __future__ import annotations

import pytest

from bw_gui.runtime import ui
from bw_gui.widgets import ButtonRow, ButtonRows


@pytest.fixture
def top(_shared_tk_root):
    """A toplevel off-screen (visible position +3000+3000)."""
    window = ui.Toplevel(_shared_tk_root)
    window.geometry("+3000+3000")
    yield window
    window.destroy()


def _texts(rows: ButtonRows) -> list[str]:
    return [str(button.cget("text")) for button in rows.buttons]


def test_a_click_runs_the_line_and_may_show_the_list_again(top) -> None:
    rows, done = ButtonRows(top), []

    def show(marked: str) -> None:
        """The list with one of its lines highlighted; a click highlights the clicked one."""
        rows.show(ButtonRow(name, lambda name=name: (done.append(name), show(name)), marked=name == marked) for name in "ab")

    show("a")
    before = list(rows.buttons)
    rows.buttons[1].invoke()
    assert done == ["b"] and rows.buttons == before
    assert [str(button.cget("style")) for button in rows.buttons] == ["Row.Tile.TButton", "Row.SelectedTile.TButton"]


def test_other_words_get_new_buttons_and_the_same_words_the_new_command(top) -> None:
    rows, done = ButtonRows(top), []
    rows.show([ButtonRow("a", lambda: done.append(1))])
    rows.show([ButtonRow("a", lambda: done.append(2))])
    rows.buttons[0].invoke()
    rows.show([ButtonRow("b", lambda: None, tooltip="whole"), ButtonRow("c", lambda: None)])
    assert done == [2] and _texts(rows) == ["b", "c"] and len(rows.winfo_children()) == 2


def test_without_lines_it_says_why_or_takes_no_room(top) -> None:
    told, silent = ButtonRows(top, empty="Noch nichts"), ButtonRows(top)
    for rows in (told, silent):
        rows.pack()
        rows.show([ButtonRow("a", lambda: None)])
        rows.show([])
    top.update_idletasks()
    assert [str(child.cget("text")) for child in told.winfo_children()] == ["Noch nichts"]
    assert silent.winfo_reqheight() <= 1 and silent.buttons == []
