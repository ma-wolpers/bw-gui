"""Drawers of the ``ToolBar``: opening, closing, focus, pinning (``docs/TOOL_BAR_CONTRACT.md``, "Drawers")."""

from __future__ import annotations

import tkinter as tk

import pytest

from bw_gui.contracts.screen_geometry import Point
from bw_gui.contracts.tool_bar import ToolBarMemory, ToolBarModel, ToolItem, ToolKind, ToolSlot
from bw_gui.runtime import ui, widgets
from bw_gui.runtime.overlay_stack import blocking, close_topmost, overlay_state
from bw_gui.theming import DEFAULT_THEME, configure_ttk_theme
from bw_gui.widgets import TileFace, ToolBar

SLOTS = (
    ToolSlot.single(ToolItem("wrong", "Falsch", shortcut="f")),
    ToolSlot("lines", "Linien", (ToolItem("line", "Linie", shortcut="l"), ToolItem("arrow", "Pfeil"),
                                 ToolItem("larger", "Größer", ToolKind.COMMAND, "+"))),
    ToolSlot("undo", "Rückgängig", (ToolItem("undo", "Rückgängig", ToolKind.COMMAND, "Strg+Z"),), own_content=True),
    ToolSlot("font", "Schrift", own_content=True),
)


class _Page:
    """A program: a field, a bar at the right and room for a pinned drawer below."""

    def __init__(self, root, memory: ToolBarMemory = ToolBarMemory(), **options) -> None:
        """Everything visible, the pointer nowhere near."""
        self.window = ui.Toplevel(root)
        self.window.geometry("600x400+3000+3000")
        configure_ttk_theme(self.window, "sand_terracotta")
        self.told: list[object] = []
        self.pinned: list[str | None] = []
        self.pointer = (0, 0)
        self.field = widgets.Entry(self.window)
        self.field.pack()
        self.area = widgets.Frame(self.window)
        self.area.pack(side="bottom", fill="x")
        self.model = ToolBarModel(SLOTS, memory)
        self.bar = ToolBar(
            self.window, self.model, face=lambda key: TileFace(text=key[0]), on_use=self.use, fill=self.fill,
            pin_area=self.area, on_pin=self.pinned.append, **options,
        )
        self.bar.pack(side="right", fill="y")
        self.window.update()

    def use(self, key: str) -> None:
        """Remember what was used and whether a drawer was open then."""
        self.told.append((key, self.bar.open_drawer_slot))

    def fill(self, slot_key: str, area, pinned: bool) -> None:
        """The program's own widgets: a field."""
        self.told.append(("fill", slot_key, pinned))
        self.own = widgets.Entry(area)
        self.own.pack()

    @property
    def body(self):
        """Content of the floating drawer."""
        return self.bar._drawers.floating

    @property
    def panel(self):
        """The floating window's owner."""
        return self.bar._drawers._panel

    def over(self, widget) -> None:
        """Put the pointer (as the bar sees it) on a widget."""
        self.pointer = (widget.winfo_rootx() + 2, widget.winfo_rooty() + 2)

    def checks(self, times: int) -> None:
        """Let the panel look around so many times."""
        for _ in range(times):
            if self.panel.window is not None:
                self.panel.window.after_cancel(self.panel._watch)
            self.panel._check()


@pytest.fixture
def page(_shared_tk_root, monkeypatch):
    """The program, with a pointer the test moves instead of the real one."""
    program = _Page(_shared_tk_root)
    monkeypatch.setattr(tk.Misc, "winfo_pointerxy", lambda _self: program.pointer)
    yield program
    if program.window.winfo_exists():
        program.window.destroy()
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)


def test_a_click_uses_the_face_and_opens_the_drawer_beside_the_tile(page) -> None:
    page.window.geometry("+100+100")  # on the screen, or the drawer would be moved onto it
    page.window.update()
    page.bar.tile("lines").invoke()
    assert page.told == [("line", None)]
    assert page.bar.open_drawer_slot == "lines"
    window, tile = page.panel.window, page.bar.tile("lines")
    assert window.winfo_rootx() + window.winfo_width() <= tile.winfo_rootx()
    assert window.winfo_rooty() == tile.winfo_rooty()
    page.bar.tile("lines").invoke()
    assert page.bar.open_drawer_slot is None
    assert page.told == [("line", None), ("line", None)]


def test_a_choice_closes_the_drawer_first_and_becomes_the_face(page) -> None:
    page.bar.open_drawer("lines")
    page.body.tile("arrow").invoke()
    assert page.told == [("arrow", None)]
    assert page.model.face("lines").key == "arrow"
    assert page.model.memory.last_used == {"lines": "arrow"}


def test_a_command_leaves_the_drawer_open(page) -> None:
    page.bar.open_drawer("lines")
    for _ in range(2):
        page.body.tile("larger").invoke()
    assert page.told == [("larger", "lines")] * 2


def test_a_command_on_the_bar_opens_nothing_but_its_drawer_can_be_opened(page) -> None:
    page.bar.tile("undo").invoke()
    assert page.told == [("undo", None)]
    assert page.bar.open_drawer_slot is None
    page.bar.open_drawer("undo")
    assert page.bar.open_drawer_slot == "undo"
    assert page.told[-1] == ("fill", "undo", False)


def test_a_slot_that_only_opens_uses_nothing_until_a_tile_is_clicked(page) -> None:
    red, blue = (ToolItem(key, key, choice="colour") for key in ("red", "blue"))
    page.model.set_slots([ToolSlot("colour", "Farbe", (red, blue), opens_only=True)])
    page.bar.refresh()
    page.bar.tile("colour").invoke()
    assert page.told == [] and page.bar.open_drawer_slot == "colour"
    page.body.tile("blue").invoke()
    assert page.told == [("blue", None)] and page.model.selected("colour") == "blue"
    assert "c" in page.bar.tile("colour").cget("text")  # still the picture of the slot


def test_only_one_drawer_floats_and_slots_without_one_refuse(page) -> None:
    page.bar.open_drawer("lines")
    page.bar.open_drawer("font")
    assert page.bar.open_drawer_slot == "font"
    assert overlay_state(page.bar).non_modal_popups == 1
    with pytest.raises(ValueError):
        page.bar.open_drawer("wrong")
    with pytest.raises(KeyError):
        page.bar.open_drawer("nothing")


def test_escape_closes_it_and_shortcuts_go_on_working(page) -> None:
    page.bar.open_drawer("lines")
    assert not blocking(page.bar, include_menus=True)()
    assert close_topmost(page.bar)
    assert page.bar.open_drawer_slot is None
    assert not close_topmost(page.bar)


def test_a_key_of_the_program_shows_in_the_open_drawer(page) -> None:
    page.bar.open_drawer("lines")
    page.model.select("arrow")
    page.bar.refresh()
    assert str(page.body.tile("arrow").cget("style")) == "SelectedTile.TButton"
    assert page.told == []


def test_the_pointer_leaving_closes_it_after_a_moment_only(page) -> None:
    page.bar.open_drawer("lines")
    page.checks(5)  # opened with the pointer elsewhere, e.g. by a key
    assert page.bar.open_drawer_slot == "lines"
    page.over(page.panel.window)
    page.checks(1)
    page.pointer = (0, 0)
    page.checks(2)
    page.over(page.bar.tile("lines"))  # back on its tile in time
    page.checks(1)
    page.pointer = (0, 0)
    page.checks(2)
    assert page.bar.open_drawer_slot == "lines"
    page.checks(1)
    assert page.bar.open_drawer_slot is None


def test_leaving_the_program_or_hiding_the_bar_closes_it(page, monkeypatch) -> None:
    focus = {"path": str(page.field)}
    monkeypatch.setattr(type(page.panel), "_focus", lambda _self: focus["path"])
    page.bar.open_drawer("lines")
    focus["path"] = ""
    page.checks(1)
    assert page.bar.open_drawer_slot is None
    page.bar.open_drawer("lines")
    page.bar.pack_forget()
    page.window.update()
    page.checks(1)
    assert page.bar.open_drawer_slot is None


def test_a_field_in_it_keeps_it_open_and_the_focus_comes_back(page, monkeypatch) -> None:
    given: list[str] = []
    focus = {"path": str(page.field)}
    monkeypatch.setattr(type(page.panel), "_focus", lambda _self: focus["path"])
    page.bar.open_drawer("font")
    page.over(page.panel.window)
    page.checks(1)
    focus["path"] = str(page.own)
    page.pointer = (0, 0)
    page.checks(5)
    assert page.bar.open_drawer_slot == "font"
    page.panel.window.tk = _TkSpy(page.panel.window.tk, given)
    page.bar.close_drawer()
    assert given == [str(page.field)]


class _TkSpy:
    """Passes everything on and notes who gets the focus."""

    def __init__(self, inner, given: list[str]) -> None:
        self._inner, self._given = inner, given

    def call(self, *args):
        """Note ``focus <path>``."""
        if args[0] == "focus" and len(args) == 2:
            self._given.append(args[1])
        return self._inner.call(*args)

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


def test_a_click_elsewhere_closes_it_but_not_one_inside(page) -> None:
    page.bar.open_drawer("font")
    page.own.event_generate("<ButtonPress-1>", x=1, y=1)
    page.window.update()
    assert page.bar.open_drawer_slot == "font"
    page.field.event_generate("<ButtonPress-1>", x=1, y=1)
    page.window.update()
    assert page.bar.open_drawer_slot is None


def _rest(page) -> None:
    """The pointer has rested long enough."""
    timer = page.bar._drawers._rest
    if timer is not None:
        page.bar.after_cancel(timer)
        page.bar._drawers._rested(page.resting)


def _move_onto(page, slot_key: str) -> None:
    """The pointer moves on a tile."""
    page.resting = slot_key
    page.over(page.bar.tile(slot_key))
    page.bar.tile(slot_key).event_generate("<Motion>", x=2, y=2)


def test_only_a_resting_pointer_opens_and_uses_nothing(page) -> None:
    _move_onto(page, "lines")
    assert page.bar.open_drawer_slot is None
    page.bar.tile("lines").event_generate("<Leave>")
    _rest(page)
    assert page.bar.open_drawer_slot is None
    _move_onto(page, "lines")
    _rest(page)
    assert page.bar.open_drawer_slot == "lines"
    assert page.told == []


@pytest.mark.parametrize("slot_key", ["lines", "undo"])
def test_after_closing_or_a_command_the_pointer_must_leave_first(page, slot_key) -> None:
    if slot_key == "lines":
        page.bar.open_drawer("lines")
        page.over(page.bar.tile("lines"))
        close_topmost(page.bar)
    else:
        page.bar.tile("undo").invoke()
    _move_onto(page, slot_key)
    _rest(page)
    assert page.bar.open_drawer_slot is None
    page.bar.tile(slot_key).event_generate("<Leave>")
    _move_onto(page, slot_key)
    _rest(page)
    assert page.bar.open_drawer_slot == slot_key


def test_the_line_names_what_the_pointer_is_on_without_moving_anything(page) -> None:
    page.bar.open_drawer("lines")
    page.window.update()
    width = page.panel.window.winfo_reqwidth()
    assert page.body.named == "Linien"
    page.body.tile("line").event_generate("<Enter>")
    assert page.body.named == "Linie (l)"
    page.body.pin_button.event_generate("<Enter>")
    assert page.body.named == "Unten feststecken"
    page.window.update()
    assert page.panel.window.winfo_reqwidth() == width
    page.body.pin_button.event_generate("<Leave>")
    assert page.body.named == "Linien"


def test_the_needle_pins_it_below_the_page_and_lets_it_go(page) -> None:
    empty = page.area.winfo_height()
    page.bar.open_drawer("lines")
    page.body.pin_button.invoke()
    page.window.update()
    drawers = page.bar._drawers
    assert (page.bar.open_drawer_slot, page.model.pinned, page.pinned) == (None, "lines", ["lines"])
    assert page.area.winfo_height() > 20
    drawers.pinned.tile("arrow").invoke()
    assert page.told == [("arrow", None)]
    assert not close_topmost(page.bar)  # no overlay
    page.bar.tile("lines").invoke()
    assert page.bar.open_drawer_slot is None  # it is open already
    drawers.pinned.pin_button.invoke()
    page.window.update()
    assert (page.model.pinned, drawers.pinned, page.pinned) == (None, None, ["lines", None])
    assert page.area.winfo_height() == max(empty, 1)


def test_a_remembered_pin_is_back_and_hides_with_its_slot(_shared_tk_root) -> None:
    page = _Page(_shared_tk_root, ToolBarMemory(pinned="font"))
    try:
        assert page.told == [("fill", "font", True)]
        page.model.set_hidden(["font"])
        page.bar.refresh()
        assert page.bar._drawers.pinned is None
        page.model.set_hidden([])
        page.bar.refresh()
        assert page.bar._drawers.pinned is not None
    finally:
        page.window.destroy()


def test_refill_asks_again_only_where_it_is_open(page) -> None:
    page.bar.refill("font")
    assert page.told == []
    page.bar.open_drawer("font")
    first = page.own
    page.bar.refill("font")
    page.bar.refill("undo")
    assert page.told == [("fill", "font", False)] * 2
    assert not first.winfo_exists() and page.own.winfo_exists()


def test_a_failing_content_opens_nothing(page) -> None:
    def fail(*_args) -> None:
        raise RuntimeError("no fonts")

    page.bar._drawers._fill = fail
    with pytest.raises(RuntimeError):
        page.bar.open_drawer("font")
    assert page.bar.open_drawer_slot is None
    assert overlay_state(page.bar).non_modal_popups == 0


def test_the_drawer_goes_with_its_slot_with_the_bar_and_leaves_no_timer(page) -> None:
    errors: list[object] = []
    page.window._root().report_callback_exception = lambda *args: errors.append(args)
    page.bar.open_drawer("lines")
    page.model.set_slots(SLOTS[:1])
    page.bar.refresh()
    assert page.bar.open_drawer_slot is None
    page.model.set_slots(SLOTS)
    page.bar.refresh()
    _move_onto(page, "font")
    page.bar.open_drawer("lines")
    _move_onto(page, "font")
    page.bar.destroy()
    page.window.after(300, lambda: page.told.append("later"))
    while "later" not in page.told:
        page.window.update()
    del page.window._root().report_callback_exception
    assert errors == []
    assert overlay_state(page.window).non_modal_popups == 0


def test_a_theme_switch_reaches_the_open_drawer(page) -> None:
    page.bar.open_drawer("lines")
    edge = str(page.panel.window.cget("background"))
    configure_ttk_theme(page.window, "midnight_cyan")
    assert str(page.panel.window.cget("background")) != edge


def _open_toolbox(page, *slot_keys: str) -> list[object]:
    """Open it at a place on the screen; the list gets what was picked, and whether it still was open then."""
    picked: list[object] = []
    page.bar.open_toolbox(
        Point(200, 150), slot_keys, lambda key: picked.append((key, page.panel.is_open)), title="Werkzeug für diese Stelle"
    )
    return picked


def test_the_toolbox_only_reports_and_closes_first(page) -> None:
    page.model.select("wrong")
    picked = _open_toolbox(page, "wrong", "lines", "undo", "font")
    page.bar._drawers.toolbox.tile("arrow").invoke()
    assert picked == [("arrow", False)]
    assert (page.model.selected(), page.model.memory.last_used, page.told) == ("wrong", {"wrong": "wrong"}, [])


def test_the_toolbox_stands_beside_the_point_and_stays_when_the_pointer_leaves(page) -> None:
    _open_toolbox(page, "wrong", "lines")
    window = page.panel.window
    assert (window.winfo_rootx() > 200, window.winfo_rooty()) == (True, 150)
    page.over(window)
    page.checks(1)
    page.pointer = (0, 0)
    page.checks(5)
    assert page.panel.is_open
    assert close_topmost(page.bar)
    assert page.bar._drawers.toolbox is None


def test_the_toolbox_shows_hidden_slots_and_goes_when_a_slot_does(page) -> None:
    page.model.set_hidden(["undo"])
    page.model.set_enabled("undo", False)
    page.bar.refresh()
    picked = _open_toolbox(page, "undo", "lines")
    page.bar.refresh()
    page.bar._drawers.toolbox.tile("undo").invoke()
    assert picked == [] and page.panel.is_open
    page.model.set_slots(SLOTS[:1])
    page.bar.refresh()
    assert not page.panel.is_open


def test_only_one_of_drawer_and_toolbox_is_open(page) -> None:
    page.bar.open_drawer("lines")
    _open_toolbox(page, "wrong")
    assert page.bar.open_drawer_slot is None
    page.bar.open_drawer("lines")
    assert page.bar._drawers.toolbox is None
    assert page.bar.open_drawer_slot == "lines"


def test_neighbours_that_stand_alone_share_a_row_in_the_toolbox() -> None:
    from bw_gui.widgets.tool_bar._toolbox import _rows

    right = ToolSlot.single(ToolItem("right", "Richtig"))
    slots = (right, SLOTS[0], SLOTS[1], SLOTS[2], SLOTS[3])
    rows = _rows(slots, with_content=False)
    assert [[item.key for item in row] for row, _own in rows] == [["right", "wrong"], ["line", "arrow", "larger"], ["undo"]]
    assert [own for _row, own in _rows(slots, with_content=True)] == [None, None, "undo", "font"]


def test_own_content_is_in_the_toolbox_only_with_a_fill_of_its_own(page) -> None:
    _open_toolbox(page, "undo", "font")
    assert page.told == []  # the fill of the drawers is not asked
    filled: list[str] = []
    page.bar.open_toolbox(Point(200, 150), ("wrong", "font", "undo"), lambda _key: None, title="Hier",
                          fill=lambda key, area: (filled.append(key), widgets.Button(area, text=key).pack()))
    assert filled == ["font", "undo"] and page.told == [] and page.bar._drawers.toolbox.tile("undo").winfo_exists()
