"""``ToolBar`` in a real window (``docs/TOOL_BAR_CONTRACT.md``)."""

from __future__ import annotations

import pytest

from bw_gui.contracts.screen_geometry import Point
from bw_gui.contracts.tool_bar import ToolBarModel, ToolItem, ToolKind, ToolSlot
from bw_gui.runtime import ui, widgets
from bw_gui.theming import DEFAULT_THEME, configure_ttk_theme
from bw_gui.widgets import TileFace, ToolBar

LINE = ToolItem("line", "Linie", shortcut="l")
ARROW = ToolItem("arrow", "Pfeil", shortcut="P")
WRONG = ToolItem("wrong", "Falsch", shortcut="W")
UNDO = ToolItem("undo", "Rückgängig", ToolKind.COMMAND, "Strg+Z")
PALE = ToolItem("pale", "Heller Hintergrund", ToolKind.TICK)

SLOTS = (
    ToolSlot.single(WRONG),
    ToolSlot("lines", "Linien", (LINE, ARROW), starts_group=True),
    ToolSlot("font", "Schrift", own_content=True),
    ToolSlot.single(PALE),
    ToolSlot.single(UNDO, starts_group=True),
)


@pytest.fixture
def top(_shared_tk_root):
    """A themed window outside the main screen."""
    window = ui.Toplevel(_shared_tk_root)
    window.geometry("300x400+3000+3000")
    configure_ttk_theme(window, "sand_terracotta")
    yield window
    if window.winfo_exists():
        window.destroy()
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)


class _Program:
    """A program with a bar: remembers what it was told, and its pictures."""

    def __init__(self, parent, **options) -> None:
        """Pictures of different sizes, an icon and a text."""
        self.used: list[str] = []
        self.menus: list[tuple[str | None, Point]] = []
        self.faces = {
            "wrong": TileFace(image=ui.PhotoImage(master=parent, width=12, height=20)),
            "line": TileFace(image=ui.PhotoImage(master=parent, width=30, height=3)),
            "arrow": TileFace(icon="pointer"),
            "font": TileFace(text="14"),
            "pale": TileFace(text="H"),
            "undo": TileFace(icon="undo"),
        }
        self.model = ToolBarModel(SLOTS)
        self.bar = ToolBar(
            parent, self.model, face=self.faces.__getitem__, on_use=self.use, on_menu=lambda *at: self.menus.append(at), **options
        )
        self.bar.pack(side="right", fill="y")
        parent.update()

    def use(self, key: str) -> None:
        """What a click does here."""
        self.used.append(key)

    def style(self, slot_key: str) -> str:
        """Style of a slot's tile."""
        return str(self.bar.tile(slot_key).cget("style"))


def _tiles(program: _Program) -> list:
    return [program.bar.tile(slot.key) for slot in SLOTS]


def test_every_tile_has_the_same_size_whatever_it_shows(top) -> None:
    program = _Program(top)
    sizes = {(tile.winfo_reqwidth(), tile.winfo_reqheight()) for tile in _tiles(program)}
    assert len(sizes) == 1
    program.model.select("wrong")
    program.model.select("arrow")
    program.model.set_ticked("pale", True)
    program.bar.refresh()
    assert {(tile.winfo_reqwidth(), tile.winfo_reqheight()) for tile in _tiles(program)} == sizes


def test_the_key_stands_on_the_tile_and_a_drawer_has_a_mark(top) -> None:
    program = _Program(top)
    texts = [str(tile.cget("text")) for tile in _tiles(program)]
    assert texts == ["W", "›", "14 ›", "H", ""]  # "Strg+Z" has no room


def test_the_widest_letter_has_room_beside_the_picture(top) -> None:
    font = widgets.Style(top).lookup("Tile.TButton", "font")
    room = 2 * int(top.tk.call("font", "measure", font, "0"))
    assert max(int(top.tk.call("font", "measure", font, letter)) for letter in "WMmw") <= room


def test_a_click_chooses_the_face_and_tells_the_program_once(top) -> None:
    program = _Program(top)
    program.bar.tile("lines").invoke()
    assert program.used == ["line"]
    assert program.model.selected() == "line"
    assert (program.style("lines"), program.style("wrong")) == ("SelectedTile.TButton", "Tile.TButton")
    program.bar.tile("lines").invoke()
    assert program.used == ["line", "line"]


def test_commands_and_ticks_choose_nothing_and_empty_slots_do_nothing(top) -> None:
    program = _Program(top)
    program.bar.tile("wrong").invoke()
    for slot_key in ("undo", "pale", "font"):
        program.bar.tile(slot_key).invoke()
    assert program.used == ["wrong", "undo", "pale"]
    assert program.model.selected() == "wrong"


def test_a_tick_set_while_it_is_used_shows_at_once(top) -> None:
    program = _Program(top)
    program.use = lambda key: program.model.set_ticked(key, True)
    program.bar._tools._on_use = program.use
    program.bar.tile("pale").invoke()
    assert program.style("pale") == "SelectedTile.TButton"


def test_refresh_shows_the_model_without_telling_the_program(top) -> None:
    program = _Program(top)
    program.model.select("arrow")
    program.model.set_enabled("undo", False)
    program.bar.refresh()
    assert program.style("lines") == "SelectedTile.TButton"
    assert program.bar.tile("undo").instate(["disabled"])
    program.bar.tile("undo").invoke()
    assert program.used == []


@pytest.mark.parametrize("before", [None, "line"])
def test_a_failing_tool_gives_the_previous_choice_back(top, before) -> None:
    program = _Program(top)
    if before:
        program.model.select(before)

    def fail(_key: str) -> None:
        raise RuntimeError("no page")

    program.bar._tools._on_use = fail
    with pytest.raises(RuntimeError):
        program.bar._tools.use("wrong")
    assert program.model.selected() == before
    assert program.style("wrong") == "Tile.TButton"


def test_the_program_may_replace_the_slots_or_close_the_bar_while_using_a_tool(top) -> None:
    program = _Program(top)
    program.bar._tools._on_use = lambda _key: program.model.set_slots(SLOTS[1:])
    program.bar.tile("wrong").invoke()
    with pytest.raises(KeyError):
        program.bar.tile("wrong")
    program.bar._tools._on_use = lambda _key: program.bar.destroy()
    program.bar._tools.use("undo")
    program.bar.refresh()  # silent end


def test_hidden_slots_leave_the_bar(top) -> None:
    program = _Program(top)
    program.model.set_hidden(["wrong", "font"])
    program.bar.refresh()
    assert list(program.bar._tiles) == ["lines", "pale", "undo"]


def test_a_low_bar_wraps_into_a_second_column_and_a_bottom_bar_is_a_row(top) -> None:
    program = _Program(top)
    assert len({tile.winfo_x() for tile in _tiles(program)}) == 1
    narrow = program.bar.winfo_width()
    top.geometry("300x120")
    top.update()
    assert len({tile.winfo_x() for tile in _tiles(program)}) > 1
    assert program.bar.winfo_width() > narrow
    top.geometry("500x400")
    program.bar.pack_configure(side="bottom", fill="x")
    program.bar.set_side("bottom")
    top.update()
    assert len({tile.winfo_y() for tile in _tiles(program)}) == 1
    with pytest.raises(ValueError):
        program.bar.set_side("top")


def test_a_right_click_names_the_slot_or_none_beside_the_tiles(top) -> None:
    program = _Program(top)
    tile = program.bar.tile("undo")
    tile.event_generate("<ButtonPress-3>", x=3, y=4, rootx=700, rooty=800)
    program.bar._flow.event_generate("<ButtonPress-3>", x=0, y=0, rootx=1, rooty=2)
    assert program.menus == [("undo", Point(700, 800)), (None, Point(1, 2))]


def test_a_theme_switch_asks_for_the_pictures_again(top) -> None:
    program = _Program(top)
    before = str(program.bar.tile("undo").cget("image"))
    configure_ttk_theme(top, "midnight_cyan")
    assert str(program.bar.tile("undo").cget("image")) != before


def test_a_face_says_exactly_one_thing_and_fits_its_tile(top) -> None:
    with pytest.raises(ValueError):
        TileFace()
    with pytest.raises(ValueError):
        TileFace(icon="undo", text="U")
    program = _Program(top)
    program.faces["wrong"] = TileFace(image=ui.PhotoImage(master=top, width=200, height=200))
    with pytest.raises(ValueError, match="200x200"):
        program.bar.refresh()
