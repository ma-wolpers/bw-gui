"""What the menu bar does as a whole: strip, popups and the ways to close them (real Tk).

Written before ``MenuPopupStack`` was taken out of the bar and unchanged since, so it shows
that the bar behaves as before. Only public access: strip buttons, ``open_popups`` and events.
"""

from __future__ import annotations

import pytest

from bw_gui.menu.custom_menu_bar import CustomMenuBar
from bw_gui.menu.menu_types import MenuDefinition, MenuItem
from bw_gui.runtime import overlay_state, ui
from bw_gui.testing.keys import press_key
from bw_gui.theming._theme_manager import get_theme

THEME = "mono_day"


@pytest.fixture
def menu(_shared_tk_root):
    """A built bar with two sections; ``ran`` lists commands with the popups open at that time."""
    root = _shared_tk_root
    ran: list[tuple[str, int]] = []

    def _command(name: str) -> MenuItem:
        return MenuItem(type="command", label=name, command=lambda: ran.append((name, len(bar.open_popups))))

    file_items = (_command("Neu"), MenuItem(type="submenu", label="Mehr", items=(_command("Tief"),)))
    bar = CustomMenuBar(
        root,
        (
            MenuDefinition("file", "Datei", "d", items_provider=lambda: file_items),
            MenuDefinition("edit", "Bearbeiten", "b", items_provider=lambda: (_command("Kopieren"),)),
        ),
        theme_key=THEME,
    )
    page = ui.Frame(root, width=60, height=40)
    page.pack()
    bar.build()
    root.update()
    bar.ran = ran
    bar.page = page
    with bar.focus_watchdog_suspended():
        yield bar
        bar.destroy()
    page.destroy()


def _button(bar, index: int):
    return bar.strip.winfo_children()[index]


def _rows(popup):
    return [row for row, _item in popup._bw_menu_navigable_rows]


def _highlighted(bar) -> list[bool]:
    active = get_theme(bar.theme_key)["accent_soft"]
    return [str(button.cget("bg")) == active for button in bar.strip.winfo_children()]


def test_button_opens_switches_and_closes(menu):
    _button(menu, 0).invoke()
    assert len(menu.open_popups) == 1 and _highlighted(menu) == [True, False]
    _button(menu, 1).invoke()
    assert len(menu.open_popups) == 1 and _highlighted(menu) == [False, True]
    _button(menu, 1).invoke()
    assert menu.open_popups == () and _highlighted(menu) == [False, False]
    assert not overlay_state(menu.root).menu_open


def test_a_submenu_keeps_its_section_highlighted_and_runs_after_everything_closed(menu):
    _button(menu, 0).invoke()
    _rows(menu.open_popups[0])[1].event_generate("<Button-1>")
    assert len(menu.open_popups) == 2 and _highlighted(menu) == [True, False]
    _rows(menu.open_popups[1])[0].event_generate("<Button-1>")
    assert menu.ran == [("Tief", 0)]
    assert menu.open_popups == () and _highlighted(menu) == [False, False]


def test_keyboard_walks_into_the_submenu_and_back(menu):
    _button(menu, 0).invoke()
    top = menu.open_popups[0]
    press_key(top, "Down")
    press_key(top, "Right")
    assert len(menu.open_popups) == 2
    press_key(menu.open_popups[1], "Left")
    assert menu.open_popups == (top,)
    press_key(top, "Escape")
    assert menu.open_popups == () and _highlighted(menu) == [False, False]
    assert menu.ran == []


def test_a_click_elsewhere_closes_and_one_in_the_menu_does_not(menu):
    _button(menu, 0).invoke()
    menu.open_popups[0]._bw_menu_body.event_generate("<Button-1>")
    menu.strip.event_generate("<Button-1>")
    assert len(menu.open_popups) == 1
    menu.page.event_generate("<Button-1>")
    assert menu.open_popups == () and _highlighted(menu) == [False, False]


@pytest.mark.parametrize("event", ["<Unmap>", "<Deactivate>"])
def test_leaving_the_window_closes(menu, event):
    _button(menu, 0).invoke()
    menu.root.event_generate(event)
    assert menu.open_popups == ()


def test_a_theme_switch_colours_the_open_popup(menu):
    _button(menu, 0).invoke()
    popup = menu.open_popups[0]
    menu.refresh_theme("mono_night")
    theme = get_theme("mono_night")
    assert menu.open_popups == (popup,)
    assert str(popup.cget("bg")) == theme["border"]
    assert str(popup._bw_menu_body.cget("bg")) == theme["bg_surface"]
    assert {str(row.cget("fg")) for row in _rows(popup)} == {get_theme(THEME)["fg_primary"]}  # as built


def test_new_definitions_close_the_popup_and_leave_one_set_of_handlers(menu):
    _button(menu, 0).invoke()
    menu.set_definitions(menu.definitions[:1])
    assert menu.open_popups == () and len(menu.strip.winfo_children()) == 1
    _button(menu, 0).invoke()
    assert len(menu.open_popups) == 1  # a second set would toggle or close it again
    menu.page.event_generate("<Button-1>")
    assert menu.open_popups == ()


def test_alt_letter_opens_and_closes_its_section(menu):
    """With a letter of its own: bars of earlier tests on the shared root still answer to theirs."""
    items = (MenuItem(type="command", label="Eins"),)
    menu.set_definitions((*menu.definitions, MenuDefinition("x", "Extras", "x", items_provider=lambda: items)))
    assert press_key(menu.page, "x", state=0x20000) is True
    assert _highlighted(menu) == [False, False, True]
    press_key(menu.page, "x", state=0x20000)
    assert menu.open_popups == ()
