"""Contract tests for Checkbox and Switch (docs/TOGGLE_CONTRACT.md, section "API")."""

from __future__ import annotations

import pytest

from bw_gui.runtime import ui
from bw_gui.theming import configure_ttk_theme
from bw_gui.theming._theme_manager import DEFAULT_THEME
from bw_gui.widgets import Checkbox, Switch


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


def _display(widget) -> bool:
    return bool(widget._display.get())


def _alternate(widget) -> bool:
    return widget.instate(["alternate"])


# --- constructor ----------------------------------------------------------------------

def test_switch_requires_on_change(root) -> None:
    var = ui.BooleanVar(master=root)
    with pytest.raises(TypeError):
        Switch(root, text="x", variable=var)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Switch(root, text="x", variable=var, on_change=None)  # type: ignore[arg-type]


@pytest.mark.parametrize("option", ["command", "style", "onvalue", "offvalue"])
def test_reserved_options_are_rejected(root, option: str) -> None:
    var = ui.BooleanVar(master=root)
    with pytest.raises(TypeError):
        Checkbox(root, text="x", variable=var, **{option: "a"})
    box = Checkbox(root, text="x", variable=var)
    with pytest.raises(TypeError):
        box.configure(**{option: "a"})
    with pytest.raises(TypeError):
        box[option] = "a"


def test_variable_must_be_booleanvar_and_text_non_empty(root) -> None:
    with pytest.raises(TypeError):
        Checkbox(root, text="x", variable=ui.IntVar(master=root))
    with pytest.raises(ValueError):
        Checkbox(root, text="  ", variable=ui.BooleanVar(master=root))


# --- click sequence -------------------------------------------------------------------

def test_click_sequence_trace_sees_only_requested_and_mixed_is_cleared(root) -> None:
    var = ui.BooleanVar(master=root, value=False)
    seen_by_trace: list[bool] = []
    var.trace_add("write", lambda *_: seen_by_trace.append(var.get()))
    inside: list[tuple[bool, bool, bool]] = []
    switch = Switch(root, text="x", variable=var,
                    on_change=lambda requested: inside.append((requested, var.get(), switch.is_mixed())))
    switch.invoke()
    assert inside == [(True, True, False)]
    assert seen_by_trace == [True]
    assert _display(switch) is True and var.get() is True


@pytest.mark.parametrize("cls, target", [(Switch, False), (Checkbox, True)])
def test_click_while_mixed_resolves_to_default_target(root, cls, target: bool) -> None:
    for start in (False, True):
        var = ui.BooleanVar(master=root, value=start)
        received: list[bool] = []
        kwargs = {"on_change": received.append} if cls is Switch else {"on_select": received.append}
        widget = cls(root, text="x", variable=var, mixed=True, **kwargs)
        widget.invoke()
        assert received == [target]
        assert var.get() is target and _display(widget) is target
        assert not widget.is_mixed() and not _alternate(widget)


def test_custom_mixed_click_target(root) -> None:
    var = ui.BooleanVar(master=root, value=False)
    received: list[bool] = []
    switch = Switch(root, text="x", variable=var, on_change=received.append, mixed=True, mixed_click_target=True)
    switch.invoke()
    assert received == [True]


def test_checkbox_without_on_select_still_toggles(root) -> None:
    var = ui.BooleanVar(master=root, value=False)
    box = Checkbox(root, text="x", variable=var)
    box.invoke()
    assert var.get() is True and _display(box) is True


# --- programmatic changes -------------------------------------------------------------

@pytest.mark.parametrize("mixed", [False, True])
def test_variable_set_fires_no_widget_callback_but_external_traces(root, mixed: bool) -> None:
    var = ui.BooleanVar(master=root, value=False)
    received: list[bool] = []
    external: list[bool] = []
    var.trace_add("write", lambda *_: external.append(var.get()))
    switch = Switch(root, text="x", variable=var, on_change=received.append, mixed=mixed)
    var.set(True)
    switch.set_mixed(not mixed)
    switch.set_mixed(mixed)
    assert received == []
    assert external == [True]
    assert _display(switch) is True


def test_callback_setting_variable_causes_no_recursion(root) -> None:
    var = ui.BooleanVar(master=root, value=False)
    calls: list[bool] = []

    def on_change(requested: bool) -> None:
        calls.append(requested)
        var.set(False)  # e.g. the effect was rejected by a domain rule

    switch = Switch(root, text="x", variable=var, on_change=on_change)
    switch.invoke()
    assert calls == [True]
    assert var.get() is False and _display(switch) is False


# --- mixed invariant ------------------------------------------------------------------

def test_mixed_and_variable_are_not_synchronised(root) -> None:
    var = ui.BooleanVar(master=root, value=True)
    switch = Switch(root, text="x", variable=var, on_change=lambda _: None, mixed=True)
    var.set(False)
    assert switch.is_mixed() and _alternate(switch)          # set keeps mixed
    var.set(True)
    switch.set_mixed(False)
    assert var.get() is True                                  # set_mixed keeps the value
    assert not _alternate(switch) and switch.instate(["selected"])


@pytest.mark.parametrize("cls", [Switch, Checkbox])
@pytest.mark.parametrize("state", ["normal", "disabled"])
def test_mixed_survives_the_state_option(root, cls, state: str) -> None:
    """Tk's compatibility option ``-state`` rewrites the state bits; mixed must stay visible."""
    var = ui.BooleanVar(master=root, value=False)
    kwargs = {"on_change": lambda _: None} if cls is Switch else {}
    widget = cls(root, text="x", variable=var, mixed=True, **kwargs)
    widget.configure(state=state)
    assert _alternate(widget)
    widget["state"] = "normal"
    assert _alternate(widget) and widget.instate(["!disabled"])
    widget.set_mixed(False)
    widget.configure(state=state)
    assert not _alternate(widget)


# --- re-entrancy ----------------------------------------------------------------------

@pytest.mark.parametrize("start_mixed", [False, True])
def test_reentrant_invoke_changes_nothing(root, start_mixed: bool) -> None:
    var = ui.BooleanVar(master=root, value=False)
    calls: list[bool] = []
    snapshots: list[tuple] = []

    def on_change(requested: bool) -> None:
        calls.append(requested)
        before = (_display(switch), switch.is_mixed(), _alternate(switch), var.get())
        switch.invoke()  # re-entrant
        after = (_display(switch), switch.is_mixed(), _alternate(switch), var.get())
        snapshots.append((before, after))

    switch = Switch(root, text="x", variable=var, on_change=on_change, mixed=start_mixed,
                    mixed_click_target=True)
    switch.invoke()
    assert len(calls) == 1
    before, after = snapshots[0]
    assert before == after
    assert _display(switch) == var.get()


# --- exceptions -----------------------------------------------------------------------

@pytest.mark.parametrize("start_mixed", [False, True])
def test_exception_rolls_back_value_and_mixed(root, start_mixed: bool) -> None:
    var = ui.BooleanVar(master=root, value=False)

    def failing(requested: bool) -> None:
        var.set(requested)  # changed before failing: rollback must still apply
        raise RuntimeError("effect failed")

    switch = Switch(root, text="x", variable=var, on_change=failing, mixed=start_mixed, mixed_click_target=True)
    switch.invoke()
    assert [type(exc) for exc in root.reported] == [RuntimeError]
    assert var.get() is False and _display(switch) is False
    assert switch.is_mixed() is start_mixed and _alternate(switch) is start_mixed


# --- disabled and lifecycle -----------------------------------------------------------

@pytest.mark.parametrize("mixed", [False, True])
def test_disabled_ignores_invoke(root, mixed: bool) -> None:
    var = ui.BooleanVar(master=root, value=False)
    received: list[bool] = []
    switch = Switch(root, text="x", variable=var, on_change=received.append, mixed=mixed)
    switch.state(["disabled"])
    switch.invoke()
    assert received == [] and var.get() is False
    assert switch.is_mixed() is mixed and _alternate(switch) is mixed


# --- Supercheck and group action (R9) --------------------------------------------------

CTRL, SHIFT, ALT_WIN32 = 0x4, 0x1, 0x20000


def _click(root, widget, state: int = 0) -> None:
    """A synthetic mouse click on the mapped widget with the given modifier state."""
    widget.event_generate("<Enter>", x=2, y=2)
    widget.event_generate("<ButtonPress-1>", x=2, y=2, state=state)
    widget.event_generate("<ButtonRelease-1>", x=2, y=2, state=state | 0x100)
    root.update()


@pytest.fixture
def shown(root):
    """The shared root mapped (mouse events need a real size), withdrawn again afterwards."""
    root.deiconify()
    yield root
    root.withdraw()


def test_supercheck_renders_user1_only_as_a_flag_and_fires_nothing(root) -> None:
    var = ui.BooleanVar(master=root, value=True)
    received: list = []
    box = Checkbox(root, text="x", variable=var, on_select=received.append, on_select_all=lambda: received.append("all"))
    box.set_all_selected(True)
    assert box.is_all_selected() and box.instate(["user1", "selected"])
    var.set(False)
    assert box.instate(["user1", "!selected"])          # the flag stays; the image needs both
    box.configure(state="disabled")
    assert box.instate(["user1"])                       # survives the state option like mixed
    box.set_all_selected(False)
    assert not box.instate(["user1"]) and received == [] and var.get() is False


@pytest.mark.parametrize("state", [CTRL, CTRL | SHIFT])
def test_ctrl_click_calls_only_the_group_action(shown, state: int) -> None:
    var = ui.BooleanVar(master=shown, value=False)
    received: list = []
    box = Checkbox(shown, text="x", variable=var, on_select=received.append, on_select_all=lambda: received.append("all"))
    box.pack()
    shown.update()
    _click(shown, box, state)
    assert received == ["all"] and var.get() is False and not box.instate(["pressed"])
    _click(shown, box)
    assert received == ["all", True] and var.get() is True


def test_ctrl_alt_and_missing_group_action_stay_plain_clicks(shown) -> None:
    received: list = []
    grouped = Checkbox(shown, text="a", variable=ui.BooleanVar(master=shown), on_select=received.append,
                       on_select_all=lambda: received.append("all"))
    plain = Checkbox(shown, text="b", variable=ui.BooleanVar(master=shown), on_select=received.append)
    grouped.pack()
    plain.pack()
    shown.update()
    _click(shown, grouped, CTRL | ALT_WIN32)  # AltGr on a German keyboard
    _click(shown, plain, CTRL)
    assert received == [True, True]


def test_group_action_on_a_disabled_box_does_nothing(shown) -> None:
    received: list = []
    box = Checkbox(shown, text="x", variable=ui.BooleanVar(master=shown), on_select=received.append,
                   on_select_all=lambda: received.append("all"))
    box.pack()
    box.configure(state="disabled")
    shown.update()
    _click(shown, box, CTRL)
    _click(shown, box)
    assert received == []


def test_group_action_blocks_reentrant_clicks_and_reports_exceptions(shown) -> None:
    var = ui.BooleanVar(master=shown, value=False)
    received: list = []

    def group() -> None:
        received.append("all")
        box.invoke()                 # re-entrant plain click: neutralised
        _click(shown, box, CTRL)     # re-entrant group click: ignored
        raise RuntimeError("group failed")

    box = Checkbox(shown, text="x", variable=var, on_select=received.append, on_select_all=group)
    box.pack()
    shown.update()
    _click(shown, box, CTRL)
    assert received == ["all"] and var.get() is False and not _display(box)
    assert [type(exc) for exc in shown.reported] == [RuntimeError]
    box.invoke()                     # the flag is reset after the exception
    assert received == ["all", True]


def test_destroy_removes_mirror_trace(root) -> None:
    var = ui.BooleanVar(master=root, value=False)
    traces_before = len(var.trace_info())
    switch = Switch(root, text="x", variable=var, on_change=lambda _: None)
    assert len(var.trace_info()) == traces_before + 1
    switch.destroy()
    assert len(var.trace_info()) == traces_before
    var.set(True)  # must not touch the destroyed widget


def test_matrix_cell_hides_text_but_keeps_label(root) -> None:
    box = Checkbox(root, text="Mathe · Verstecken", variable=ui.BooleanVar(master=root), show_text=False)
    assert box.cget("text") == ""
    assert box.label == "Mathe · Verstecken"
    with pytest.raises(ValueError):
        Checkbox(root, text="", variable=ui.BooleanVar(master=root), show_text=False)


def test_takes_keyboard_focus(root) -> None:
    switch = Switch(root, text="x", variable=ui.BooleanVar(master=root), on_change=lambda _: None)
    assert str(switch.cget("takefocus")) in ("", "ttk::takefocus")


def test_modified_space_is_no_toggle_activation_class_binding(root) -> None:
    Switch(root, text="x", variable=ui.BooleanVar(master=root), on_change=lambda _: None)
    for sequence in ("<Control-Key-space>", "<Alt-Key-space>"):
        script = str(root.tk.call("bind", "TCheckbutton", sequence))
        assert script and "break" not in script  # no-op, the key travels on to app shortcuts


@pytest.mark.parametrize("cls", [Switch, Checkbox])
def test_space_toggles_but_ctrl_space_reaches_app_shortcuts_instead(root, cls) -> None:
    """With the focus on a toggle, plain Space activates it; Ctrl+Space does not, and the
    application-wide (``all``) binding still sees the key."""
    calls: list[bool] = []
    app_keys: list[str] = []
    kwargs = {"on_change": calls.append} if cls is Switch else {"on_select": calls.append}
    toggle = cls(root, text="x", variable=ui.BooleanVar(master=root), **kwargs)
    toggle.pack()
    root.bind_all("<Control-Key-space>", lambda _e: app_keys.append("ctrl+space"), add="+")
    try:
        root.deiconify()
        root.update()
        toggle.focus_force()
        root.update()
        if root.focus_get() is not toggle:
            pytest.skip("no OS keyboard focus available")
        toggle.event_generate("<Control-Key-space>", when="now")
        root.update()
        assert calls == [] and app_keys == ["ctrl+space"]
        toggle.event_generate("<Key-space>", when="now")
        root.update()
        assert calls == [True]
    finally:
        root.unbind_all("<Control-Key-space>")
        root.withdraw()
