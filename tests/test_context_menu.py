"""The right-click menu (real Tk, monitor mocked): opening at a point, closing, focus, no leftovers."""

from __future__ import annotations

import tkinter as tk

import pytest

import bw_gui.runtime.screen_placement as sp
from bw_gui.contracts.screen_geometry import MonitorInfo, MonitorSource, Point, Rect
from bw_gui.menu import CustomMenuBar, MenuDefinition, MenuItem, show_context_menu
from bw_gui.runtime import close_topmost, overlay_state, ui
from bw_gui.runtime.key_router import router_for
from bw_gui.runtime.overlay_stack import unregistered_visible_toplevels
from bw_gui.theming._theme_manager import get_theme
from bw_gui.theming._ttk_theme import configure_ttk_theme


@pytest.fixture
def fields(_shared_tk_root, monkeypatch):
    """Two text fields, the first with the focus; no menu is left open afterwards."""
    root = _shared_tk_root
    work = Rect(0, 0, 800, 400)
    monkeypatch.setattr(sp, "get_monitor_info", lambda *_a, **_k: MonitorInfo(work, work, MonitorSource.WIN32, True))
    # Real focus is unreliable under test, so the check for "focus elsewhere" has its own test below.
    monkeypatch.setattr("bw_gui.menu._menu_focus.MenuFocusWatch._schedule_check", lambda _self: None)
    first, second = ui.Entry(root), ui.Entry(root)
    first.pack()
    second.pack()
    root.update()
    first.focus_set()
    yield root, first, second
    while overlay_state(root).menu_open:
        assert close_topmost(root)
    first.destroy()
    second.destroy()


def _items(*calls) -> tuple[MenuItem, ...]:
    return tuple(MenuItem("command", f"Befehl {index}", command=call) for index, call in enumerate(calls))


def _rows(menu, level: int = 0) -> list[tk.Widget]:
    return [row for row, _item in menu.open_popups[level]._bw_menu_navigable_rows]


def _bindings(root) -> dict[str, str]:
    """Every script a menu could leave behind on the window, and how many observers the router has."""
    fanouts = router_for(root)._fanouts
    scripts = {sequence: str(root.tk.call("bind", str(root), sequence)) for sequence in ("<Unmap>", "<Deactivate>")}
    return scripts | {key: str(len(fanout.handlers)) for key, fanout in fanouts.items()}


def test_it_opens_with_its_corner_at_the_point_and_flips_at_the_lower_edge(fields):
    root, first, _second = fields
    menu = show_context_menu(first, _items(None, None), Point(100, 50))
    popup = menu.open_popups[0]
    root.update_idletasks()
    assert (popup.winfo_x(), popup.winfo_y()) == (100, 51)
    assert unregistered_visible_toplevels(root) == [] and overlay_state(root).menu_open
    menu.close()

    popup = show_context_menu(first, _items(None, None), Point(790, 395)).open_popups[0]
    root.update_idletasks()
    assert popup.winfo_y() + popup.winfo_height() == 395 and popup.winfo_x() + popup.winfo_width() <= 800


def test_the_command_runs_once_after_closing_with_the_focus_back(fields):
    root, first, _second = fields
    seen = []

    def command() -> None:
        seen.append((overlay_state(root).menu_open, root.focus_lastfor()))
        raise RuntimeError("aus dem Befehl")

    menu = show_context_menu(first, _items(command), Point(100, 50))
    with pytest.raises(RuntimeError, match="aus dem Befehl"):
        menu._stack._activate_keyboard_active_row(menu.open_popups[0])
    assert seen == [(False, first)] and menu.open_popups == ()


def test_a_click_elsewhere_closes_it_and_the_clicked_field_keeps_the_focus(fields):
    root, first, second = fields
    calls = []
    menu = show_context_menu(first, _items(lambda: calls.append(1)), Point(100, 50))
    second.event_generate("<Button-1>", x=3, y=3)
    assert menu.open_popups == () and calls == [] and root.focus_lastfor() is second


def test_escape_from_outside_and_close_give_the_focus_back(fields):
    root, first, _second = fields
    menu = show_context_menu(first, _items(None), Point(100, 50))
    assert close_topmost(root) and menu.open_popups == () and root.focus_lastfor() is first
    menu.close()  # closed already
    assert not overlay_state(root).menu_open


def test_focus_elsewhere_closes_it(fields, monkeypatch):
    root, first, second = fields
    menu = show_context_menu(first, _items(None), Point(100, 50))
    monkeypatch.setattr(root, "focus_displayof", lambda: menu.open_popups[0])
    menu._stack.watch._close_if_outside()
    assert menu.open_popups
    monkeypatch.setattr(root, "focus_displayof", lambda: second)
    menu._stack.watch._close_if_outside()
    assert menu.open_popups == () and root.focus_lastfor() is second


def test_nothing_is_left_behind_however_it_closes(fields):
    root, first, second = fields
    show_context_menu(first, _items(None), Point(100, 50)).close()  # creates the router's fan-outs once
    before = _bindings(root)
    for close in (
        lambda menu: menu.close(),
        lambda menu: close_topmost(root),
        lambda menu: second.event_generate("<Button-1>", x=3, y=3),
        lambda menu: menu._stack._activate_keyboard_active_row(menu.open_popups[0]),
        lambda menu: show_context_menu(second, _items(None), Point(10, 10)).close(),
        lambda menu: root.event_generate("<Deactivate>"),
    ):
        menu = show_context_menu(first, _items(None), Point(100, 50))
        assert _bindings(root) != before
        close(menu)
        assert menu.open_popups == () and _bindings(root) == before and menu._theme is None


def test_only_one_menu_is_open_also_together_with_the_menu_bar(fields):
    root, first, second = fields
    bar = CustomMenuBar(root, (MenuDefinition("f", "Datei", "d", lambda: _items(None)),), theme_key="mono_day")
    bar.build()
    try:
        one = show_context_menu(first, _items(None), Point(100, 50))
        two = show_context_menu(second, _items(None), Point(120, 50))
        assert one.open_popups == () and two.open_popups
        bar.open_top_menu(bar.definitions[0])
        assert two.open_popups == () and bar.open_popups and bar._active_key == "f"
        three = show_context_menu(first, _items(None), Point(100, 50))
        assert bar.open_popups == () and bar._active_key is None and three.open_popups
    finally:
        bar.destroy()


def test_a_submenu_and_a_description_belong_to_it(fields):
    root, first, _second = fields
    items = (
        MenuItem("submenu", "Mehr", items=_items(None)),
        MenuItem("command", "Erklärt", description="Was das tut"),
    )
    menu = show_context_menu(first, items, Point(100, 50))
    menu._stack._activate_keyboard_active_row(menu.open_popups[0])
    assert len(menu.open_popups) == 2
    assert close_topmost(root) and len(menu.open_popups) == 1  # one level back
    menu._stack._move_keyboard_active_row(menu.open_popups[0], 1)
    assert len(menu.open_popups) == 2
    assert close_topmost(root) and menu.open_popups == ()


def test_nothing_to_show_opens_nothing_and_a_wrong_letter_leaves_nothing(fields):
    root, first, _second = fields
    assert show_context_menu(first, (), Point(1, 1)) is None
    twice = (MenuItem("command", "A", mnemonic="a"), MenuItem("command", "B", mnemonic="a"))
    with pytest.raises(ValueError):
        show_context_menu(first, twice, Point(1, 1))
    assert not overlay_state(root).menu_open and root.focus_lastfor() is first


def test_an_open_menu_follows_the_theme(fields):
    root, first, _second = fields
    configure_ttk_theme(root, theme_key="mono_day")
    try:
        menu = show_context_menu(first, _items(None, None), Point(100, 50))
        configure_ttk_theme(root, theme_key="midnight_cyan")
        assert _rows(menu)[1].cget("bg") == get_theme("midnight_cyan")["bg_surface"]
        assert menu.open_popups[0].cget("bg") == get_theme("midnight_cyan")["border"]
    finally:
        configure_ttk_theme(root, theme_key="mono_day")
