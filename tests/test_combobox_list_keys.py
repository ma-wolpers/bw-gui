"""Keys typed in a combobox's open list stay there, and the focus afterwards (real Tk).

Contracts: ``KEYBINDING_CONTRACT.md``, "Open combobox list"; ``WIDGET_EVENTS_CONTRACT.md``,
"Focus after a combobox list".

The keys are fed through the router's Tcl entry with the path of Tk's popdown listbox,
so no keyboard focus is needed; the ``FOCUS_ONLY`` tests are the opt-in check with a
really open list (``TK_FOCUS_TESTS=1``).
"""

from __future__ import annotations

import os

import pytest

from bw_gui.contracts import EventResult, Key, KeySpec, Mod, TkBackend
from bw_gui.runtime import ApplicationShortcutBinder, on_combobox_select, release_focus_after_list, ui, widgets
from bw_gui.runtime.key_router import ROLE_MENU_MNEMONIC, ROLE_OBSERVER, router_for

CONTROL, ALT_WIN32 = 0x0004, 0x20000
FOCUS_ONLY = pytest.mark.skipif(
    os.environ.get("TK_FOCUS_TESTS") != "1",
    reason="opens a list and takes the keyboard focus; run with TK_FOCUS_TESTS=1",
)


@pytest.fixture
def combo(_shared_tk_root):
    """A read-only combobox with its popdown window created (not shown) and an application binder logging its hits."""
    window = ui.Toplevel(_shared_tk_root)
    combobox = widgets.Combobox(window, values=("a", "b", "c"), state="readonly")
    combobox.pack()
    combobox.current(0)
    window.update()
    popdown = str(window.tk.call("ttk::combobox::PopdownWindow", combobox))
    hits: list[str] = []
    binder = ApplicationShortcutBinder(_shared_tk_root, backend=TkBackend.WIN32)
    for name, spec in (("down", KeySpec(Key.DOWN)), ("escape", KeySpec(Key.ESCAPE)), ("ctrl_s", KeySpec.char("s", {Mod.CTRL}))):
        binder.bind(spec, lambda _e, name=name: (hits.append(name), EventResult.HANDLED)[1], binding_id=name, intent="i")
    yield combobox, f"{popdown}.f.l", hits
    binder.dispose()
    window.destroy()


def _press(widget, path: str, keysym: str, char: str = "", state: int = 0) -> str:
    return router_for(widget).channel._dispatch_from_tcl(path, keysym, char, str(state))


def test_open_list_keeps_its_keys_closed_combobox_does_not(combo):
    combobox, listbox, hits = combo
    for keysym, char, state in (("Down", "", 0), ("Escape", "", 0), ("s", "\x13", CONTROL)):
        assert _press(combobox, listbox, keysym, char, state) == ""  # not consumed: Tk's defaults still follow
    assert hits == []

    assert _press(combobox, str(combobox), "Down") == "handled"
    assert _press(combobox, str(combobox), "s", "\x13", CONTROL) == "handled"
    assert hits == ["down", "ctrl_s"]


def test_observers_still_see_keys_of_the_list_mnemonics_do_not(combo):
    combobox, listbox, _hits = combo
    seen: list[str] = []
    router = router_for(combobox)
    subscriptions = [
        router.register(ROLE_OBSERVER, lambda item: seen.append(f"observer {item.from_combobox_list}")),
        router.register(ROLE_MENU_MNEMONIC, lambda _item: seen.append("mnemonic")),
    ]
    try:
        _press(combobox, listbox, "d", "d", ALT_WIN32)
        _press(combobox, str(combobox), "d", "d", ALT_WIN32)
    finally:
        for subscription in subscriptions:
            subscription.remove()
    assert seen == ["observer True", "observer False", "mnemonic"]


@FOCUS_ONLY
def test_real_keys_in_the_open_list(combo):
    combobox, listbox, hits = combo
    tcl = combobox.tk
    combobox.focus_force()
    combobox.update()
    tcl.call("ttk::combobox::Post", combobox)
    combobox.update()
    if str(tcl.call("focus")) != listbox:
        pytest.skip("no OS keyboard focus available")
    for key in ("Down", "Return"):
        tcl.call("event", "generate", listbox, f"<{key}>")
        combobox.update()
    assert combobox.get() == "b" and hits == []
    tcl.call("ttk::combobox::Post", combobox)
    combobox.update()
    tcl.call("event", "generate", listbox, "<Escape>")
    combobox.update()
    assert hits == [] and not int(tcl.call("winfo", "ismapped", listbox))


def _open_and_close(combobox, *keys: str) -> None:
    """Open the list with the real focus, press *keys* in it; skip without the OS keyboard focus."""
    tcl = combobox.tk
    combobox.focus_force()
    combobox.update()
    tcl.call("ttk::combobox::Post", combobox)
    combobox.update()
    if "popdown" not in str(tcl.call("focus")):
        pytest.skip("no OS keyboard focus available")
    for key in keys:
        tcl.call("event", "generate", tcl.call("focus"), f"<{key}>")
        combobox.update()


@FOCUS_ONLY
@pytest.mark.parametrize("keys", [("Return",), ("Down", "Return"), ("Escape",)], ids=["same", "other", "none"])
def test_release_focus_after_every_way_of_closing_the_list(combo, keys):
    combobox, _listbox, _hits = combo
    subscription = release_focus_after_list(combobox)
    _open_and_close(combobox, *keys)
    assert combobox.focus_get() is combobox.winfo_toplevel()

    subscription.remove()
    _open_and_close(combobox, *keys)
    assert combobox.focus_get() is combobox  # Tk's own behaviour


@FOCUS_ONLY
def test_release_focus_leaves_the_focus_a_pick_handler_set_and_a_tabbed_combobox(combo):
    combobox, _listbox, _hits = combo
    entry = widgets.Entry(combobox.winfo_toplevel())
    entry.pack()
    release_focus_after_list(combobox)
    combobox.focus_force()
    combobox.update()
    assert combobox.focus_get() is combobox  # list never open

    on_combobox_select(combobox, lambda _change: entry.focus_set())
    _open_and_close(combobox, "Down", "Return")
    assert combobox.focus_get() is entry


@FOCUS_ONLY
def test_release_focus_survives_a_pick_handler_that_destroys_the_combobox(combo, monkeypatch):
    combobox, _listbox, _hits = combo
    root, errors = combobox.nametowidget("."), []
    monkeypatch.setattr(root, "report_callback_exception", lambda *error: errors.append(error))
    release_focus_after_list(combobox)
    on_combobox_select(combobox, lambda _change: combobox.after_idle(combobox.destroy))
    tcl = combobox.tk
    combobox.focus_force()
    combobox.update()
    tcl.call("ttk::combobox::Post", combobox)
    combobox.update()
    if "popdown" not in str(tcl.call("focus")):
        pytest.skip("no OS keyboard focus available")
    for key in ("Down", "Return"):
        tcl.call("event", "generate", tcl.call("focus"), f"<{key}>")
        root.update()
    assert not combobox.winfo_exists() and errors == []


@FOCUS_ONLY
def test_release_focus_after_a_click_beside_the_list_and_tab_moves_on(combo):
    combobox, _listbox, _hits = combo
    entry = widgets.Entry(combobox.winfo_toplevel())
    entry.pack()
    release_focus_after_list(combobox)
    _open_and_close(combobox)
    combobox.tk.call("ttk::combobox::Unpost", combobox)  # what a click beside the list runs
    for _round in range(5):
        combobox.update()
    assert combobox.focus_get() is combobox.winfo_toplevel()

    _open_and_close(combobox, "Tab")
    for _round in range(5):
        combobox.update()
    assert combobox.focus_get() is entry
