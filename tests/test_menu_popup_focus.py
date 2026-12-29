"""Which menu popups take keyboard focus (real Tk, monitor mocked, ``focus_set`` spied).

Regression 2026-11-09: a top-level popup whose rows were all disabled (Kartograph's
Extras menu with only a hint row) never took focus, so the click-away watchdog saw
focus outside the menu and closed it right after opening. Real focus is unreliable
under test (the test harness hands the foreground back), so the focus target is
recorded via a ``focus_set`` spy instead.
"""

from __future__ import annotations

import tkinter as tk

import pytest

import bw_gui.runtime.screen_placement as sp
from bw_gui.contracts.screen_geometry import MonitorInfo, MonitorSource, Rect
from bw_gui.menu.custom_menu_bar import CustomMenuBar
from bw_gui.menu.menu_types import MenuItem
from bw_gui.runtime import close_topmost, overlay_state, ui


@pytest.fixture
def bar(_shared_tk_root, monkeypatch):
    """A bar with a placed anchor and a spy that records every ``focus_set`` target."""
    work = Rect(0, 0, 800, 400)
    monkeypatch.setattr(
        sp, "get_monitor_info", lambda *_a, **_k: MonitorInfo(work, work, MonitorSource.WIN32, True)
    )
    focused: list[tk.Misc] = []
    real_focus_set = tk.Misc.focus_set
    monkeypatch.setattr(tk.Misc, "focus_set", lambda self: (focused.append(self), real_focus_set(self))[1])
    menu = CustomMenuBar(_shared_tk_root, (), theme_key="mono_day")
    anchor = ui.Frame(_shared_tk_root, width=40, height=20)
    anchor.place(x=10, y=10)
    _shared_tk_root.update_idletasks()
    yield menu, anchor, focused
    menu.close_popups_from_level(0)
    anchor.destroy()


def test_popup_with_only_disabled_rows_takes_focus(bar):
    menu, anchor, focused = bar
    with menu.focus_watchdog_suspended():
        menu.open_popup(anchor, (MenuItem(type="disabled", label="Nur ein Hinweis"),), 0, "extras")
        popup = menu.open_popups[0]
        assert focused[-1] is popup
        assert menu._popups.contains(focused[-1])  # the watchdog would keep it open


def _entries(root) -> tuple[ui.Entry, ui.Entry]:
    """Two text fields, the first with the focus."""
    first, second = ui.Entry(root), ui.Entry(root)
    first.pack()
    second.pack()
    root.update()
    first.focus_set()
    return first, second


def test_closing_the_menu_gives_the_focus_back_also_after_changing_the_menu(bar, _shared_tk_root):
    menu, anchor, _focused = bar
    first, second = _entries(_shared_tk_root)
    items = (MenuItem(type="command", label="Eins"),)
    with menu.focus_watchdog_suspended():
        menu.open_popup(anchor, items, 0, "datei")
        menu.open_popup(anchor, items, 0, "ansicht")  # from one menu of the bar to the next
        menu.close_popups_from_level(0)
    assert _shared_tk_root.focus_lastfor() is first
    first.destroy()
    second.destroy()


def test_a_click_into_another_field_leaves_the_focus_there(bar, _shared_tk_root, monkeypatch):
    menu, anchor, _focused = bar
    first, second = _entries(_shared_tk_root)
    with menu.focus_watchdog_suspended():
        menu.open_popup(anchor, (MenuItem(type="command", label="Eins"),), 0, "datei")
        monkeypatch.setattr(tk.Misc, "focus_displayof", lambda _self: second)  # what Windows reports after the click
        menu.close_popups_from_level(0)
    assert _shared_tk_root.focus_lastfor() is second
    first.destroy()
    second.destroy()


def test_escape_from_outside_goes_one_level_back_like_escape_inside(bar):
    """``close_topmost`` leaves no popup the bar still believes to be open."""
    menu, anchor, focused = bar
    items = (MenuItem(type="command", label="Eins"),)
    with menu.focus_watchdog_suspended():
        menu.open_popup(anchor, items, 0, "datei")
        menu.open_popup(anchor, items, 1, "datei")
        assert close_topmost(anchor) is True
        assert len(menu.open_popups) == 1 and focused[-1] is menu.open_popups[0]
        assert close_topmost(anchor) is True
        assert menu.open_popups == () and menu._active_key is None
        assert not overlay_state(anchor).menu_open


def test_escape_from_outside_closes_a_flyout_with_its_popup(bar):
    menu, anchor, _focused = bar
    with menu.focus_watchdog_suspended():
        menu.open_popup(anchor, (MenuItem(type="command", label="Eins", description="Erklärung"),), 0, "datei")
        assert len(menu.open_popups) == 2
        assert close_topmost(anchor) is True
        assert menu.open_popups == () and not overlay_state(anchor).menu_open


def test_description_flyout_never_takes_focus(bar):
    menu, anchor, focused = bar
    with menu.focus_watchdog_suspended():
        menu.open_popup(anchor, (MenuItem(type="command", label="Eins", description="Erklärung"),), 0, "datei")
        top, flyout = menu.open_popups
        assert getattr(flyout, "_bw_menu_description_flyout") is True
        assert getattr(top, "_bw_menu_description_flyout") is False
        assert flyout not in focused
        assert focused[-1] is top  # focus restored to the popup holding the hovered row
