"""ModuleHost (``docs/MODULE_HOST_CONTRACT.md``): one test per invariant, ported from the Schulpilot spike.

The demo app is an ordinary ``BwBaseWindow`` with plain ``WindowShortcutBinder`` /
``ApplicationShortcutBinder``: embedding must work without any app change. Key presses
are headless (``bw_gui.testing.keys.press_key``); the modal grab itself needs the
visible GUI test.
"""

from __future__ import annotations

import pytest

from bw_gui.contracts import EventResult, KeySpec
from bw_gui.dialogs import ScrollablePopupWindow
from bw_gui.files import app_context, apply_export_settings, configure_app, current_export_settings
from bw_gui.files.context import reset_app_context
from bw_gui.hosting import ModuleHost
from bw_gui.menu import CustomMenuBar, MenuItem, section_spec
from bw_gui.runtime import ApplicationShortcutBinder, BwBaseWindow, WindowShortcutBinder, blocking, ui
from bw_gui.runtime._module_slot import SLOT_BUILT, SLOT_FAILED, SLOT_NEW, MenuSink
from bw_gui.testing.keys import press_key
from bw_gui.testing.theme_audit import audit_theme, format_findings
from bw_gui.testing.tk_root import create_tk_root
from bw_gui.theming import THEME_ORDER, theme_text
from bw_gui.theming._theme_manager import get_theme, is_dark_color

CONTROL = 0x0004
ALT = 0x20000  # Tk's Alt bit on win32 (bw_gui.testing.keys.press_key)


class NotesApp(BwBaseWindow):
    """Minimal app: text field, edit menu, the same Ctrl+Z and F5 in every instance."""

    def __init__(self, name: str, *, veto_close: bool = False, fail_after_binding: bool = False,
                 on_build=None) -> None:
        self.name = name
        self.undo_keys = 0
        self.refreshes = 0
        self.close_asked = 0
        self.themes: list[str] = []
        self.veto_close = veto_close
        self._fail_after_binding = fail_after_binding
        self._on_build = on_build
        super().__init__(title=name, geometry="800x600", on_close=self._on_close, start_maximized=False)

    def build_menu(self) -> list:
        return [section_spec("edit", lambda: [MenuItem(type="command", label="Rückgängig", command=self.undo)])]

    def build_content(self, frame) -> None:
        self.text = ui.Text(frame, undo=True)
        self.text.pack(fill="both", expand=True)
        theme_text(self.text, self.theme_key)
        dialog_open = blocking(self.tk_root)
        self.window_keys = WindowShortcutBinder(self, dialog_open=dialog_open)
        self.window_keys.bind(KeySpec.parse("Ctrl+Z"), self._on_undo_key, binding_id=f"{self.name}.undo",
                              intent="undo", allow_when_text_input=True)
        self.app_keys = ApplicationShortcutBinder(self.tk_root, dialog_open=dialog_open)
        self.app_keys.bind(KeySpec.parse("F5"), self._on_refresh_key, binding_id=f"{self.name}.refresh",
                           intent="refresh", allow_when_text_input=True)
        if self._on_build is not None:
            self._on_build(self)
        if self._fail_after_binding:
            raise RuntimeError("Demo: Aufbau nach dem Binden abgebrochen")

    def apply_theme(self, theme_key: str) -> None:
        super().apply_theme(theme_key)
        self.themes.append(theme_key)
        theme_text(self.text, theme_key)

    def open_dialog(self) -> ScrollablePopupWindow:
        return ScrollablePopupWindow(self.tk_root, title=f"{self.name}: Dialog", geometry="320x200",
                                     minsize=(200, 120), theme_key=self.theme_key)

    def undo(self) -> None:
        try:
            self.text.edit_undo()
        except ui.TclError:
            pass

    def _on_undo_key(self, _event) -> EventResult:
        self.undo_keys += 1
        self.undo()
        return EventResult.HANDLED

    def _on_refresh_key(self, _event) -> EventResult:
        self.refreshes += 1
        return EventResult.HANDLED

    def _on_close(self) -> bool:
        self.close_asked += 1
        return not self.veto_close


def _alive(root) -> bool:
    try:
        return bool(root.winfo_exists())
    except ui.TclError:
        return False


def _new_host(*modules, **options) -> ModuleHost:
    host = create_tk_root(lambda: ModuleHost(start_maximized=False, **options))  # retries the Tcl init race
    for key, label, factory in modules:
        host.add_module(key, label, factory)
    return host


@pytest.fixture
def host():
    instance = _new_host(("a", "Modul A", lambda: NotesApp("A")), ("b", "Modul B", lambda: NotesApp("B")))
    yield instance
    if _alive(instance.tk_root):
        instance.tk_root.destroy()


def _shown(host, *keys):
    for key in keys:
        host.show(key)
    return [host.slots[key].window for key in dict.fromkeys(keys)]


def test_standalone_window_is_unchanged():
    app = create_tk_root(lambda: NotesApp("Allein"))
    try:
        assert app._module_slot is None
        assert app.tk_root.title() == "Allein"
        assert isinstance(app._menu_bar, CustomMenuBar)
        assert press_key(app.text, "z", state=CONTROL) is True and app.undo_keys == 1
    finally:
        app.tk_root.destroy()


def test_embedded_window_adopts_host_root_shell_and_menu(host):
    (a,) = _shown(host, "a")
    assert a.tk_root is host.tk_root
    assert isinstance(a._menu_bar, MenuSink)
    assert a.theme_key == host.theme_key
    assert host.tk_root.title() == "Schulpilot – Modul A"  # the module's own title is ignored
    with pytest.raises(RuntimeError, match="event loop"):
        a.run()


def test_lazy_build_and_switch_keep_text_and_undo_history(host):
    (a,) = _shown(host, "a")
    assert host.slots["b"].state == SLOT_NEW
    a.text.insert("1.0", "Hallo A")
    a.text.edit_separator()
    host.show("b")
    assert host.tk_root.title() == "Schulpilot – Modul B"
    assert host.menu_bar.definitions == host.slots["b"].menu_definitions
    assert host.module_bar.selected == "b"
    host.show("a")
    assert a.text.get("1.0", "end-1c") == "Hallo A"
    assert press_key(a.text, "z", state=CONTROL) is True
    assert a.text.get("1.0", "end-1c") == ""


def test_shortcuts_reach_only_the_active_module(host):
    a, b = _shown(host, "a", "b")  # both bound Ctrl+Z and F5 without ValueError
    assert press_key(b.text, "z", state=CONTROL) is True
    assert press_key(b.text, "F5") is True
    assert press_key(a.text, "z", state=CONTROL) is True  # shared window channel: reaches active B
    assert (a.undo_keys, b.undo_keys, a.refreshes, b.refreshes) == (0, 2, 0, 1)


def test_switch_keeps_focus_out_of_hidden_modules(host):
    host.tk_root.update()
    a, _b = _shown(host, "a", "b")
    host.show("a")
    a.text.focus_set()
    host.show("b")
    assert str(host.tk_root.focus_lastfor()) == str(host.slots["b"].frame)
    host.show("a")
    assert host.tk_root.focus_lastfor() is a.text


def test_alt_digits_switch_modules_and_stay_reserved(host):
    (a,) = _shown(host, "a")
    assert press_key(a.text, "2", state=ALT) is True
    assert host.active_key == "b"
    assert press_key(a.text, "9", state=ALT) is False  # no ninth module: the key falls through
    with pytest.raises(ValueError, match="Keybinding conflict"):
        a.window_keys.bind(KeySpec.parse("Alt+1"), lambda _e: None, binding_id="a.steal", intent="x")
    a.window_keys.bind(KeySpec.parse("Ctrl+1"), lambda _e: None, binding_id="a.view", intent="x")  # apps keep Ctrl+N


def test_modal_dialog_is_seen_by_every_module(host):
    a, b = _shown(host, "b", "a")
    dialog = a.open_dialog()
    host.tk_root.update_idletasks()
    assert blocking(b.tk_root)() is True
    assert str(host.tk_root) not in dialog.content.bindtags()
    assert press_key(dialog.content, "z", state=CONTROL) is False
    assert press_key(dialog.content, "2", state=ALT) is False
    assert host.active_key == "a"
    dialog._popup_window.destroy()
    host.tk_root.update_idletasks()
    assert blocking(b.tk_root)() is False


def test_close_asks_every_built_module_and_a_no_keeps_everything():
    host = _new_host(("a", "Modul A", lambda: NotesApp("A")),
                     ("b", "Modul B", lambda: NotesApp("B", veto_close=True)),
                     ("c", "Modul C", lambda: NotesApp("C")))  # never built: never asked
    try:
        a, b = _shown(host, "a", "b")
        a.text.insert("1.0", "ungespeichert")
        assert host.close() is False
        assert _alive(host.tk_root) and a.text.get("1.0", "end-1c") == "ungespeichert"
        assert (a.close_asked, b.close_asked) == (1, 1)
        b.veto_close = False
        a.close()  # "Beenden" of a module goes through the host
        assert not _alive(host.tk_root)
        assert (a.close_asked, b.close_asked) == (2, 2)
    finally:
        if _alive(host.tk_root):
            host.tk_root.destroy()


def test_the_hub_closes_last_and_can_keep_the_window_open():
    """``ModuleHost(on_close=...)`` runs after every module agreed; ``False`` keeps the window (invariant 7)."""
    asked: list[str] = []
    answer = {"value": False}

    def hub_close():
        asked.append("hub")
        return answer["value"]

    host = _new_host(("a", "Modul A", lambda: NotesApp("A")), on_close=hub_close)
    try:
        (a,) = _shown(host, "a")
        a.veto_close = True
        assert host.close() is False and asked == []  # a module said no: the hub is not asked
        a.veto_close = False
        assert host.close() is False and asked == ["hub"]  # the hub said no
        answer["value"] = None
        assert host.close() is True and asked == ["hub", "hub"]
    finally:
        if _alive(host.tk_root):
            host.tk_root.destroy()


def test_first_no_stops_asking(host):
    a, b = _shown(host, "a", "b")
    a.veto_close = True
    assert host.close() is False
    assert (a.close_asked, b.close_asked) == (1, 0)


def test_failing_module_is_isolated_and_leaves_nothing_behind(host):
    host.add_module("c", "Modul C", lambda: NotesApp("C", fail_after_binding=True))
    (a,) = _shown(host, "a")
    assert host.show("c") is None
    slot = host.slots["c"]
    assert slot.state == SLOT_FAILED and slot.window is None and slot.binders == []
    labels = [w for w in slot.frame.winfo_children() if w.winfo_class() == "TLabel"]
    assert labels and "konnte nicht geladen werden" in labels[0].cget("text")
    assert press_key(slot.frame, "F5") is False  # C's binders were disposed although C is active
    assert [d.key for d in host.menu_bar.definitions] == ["file", "view"]  # host menus: Beenden, themes
    host.show("a")
    assert host.slots["a"].state == SLOT_BUILT
    assert press_key(a.text, "z", state=CONTROL) is True


def test_factory_without_window_counts_as_failure(host):
    host.add_module("x", "Kein Fenster", lambda: None)
    host.show("x")
    assert host.slots["x"].state == SLOT_FAILED


def test_show_during_build_is_refused(host):
    host.add_module("r", "Wechselt selbst", lambda: NotesApp("R", on_build=lambda _app: host.show("a")))
    host.show("r")
    slot = host.slots["r"]
    assert slot.state == SLOT_FAILED
    labels = [w for w in slot.frame.winfo_children() if w.winfo_class() == "TLabel"]
    assert "being built" in labels[0].cget("text")


def test_duplicate_module_key_is_refused(host):
    with pytest.raises(ValueError, match="already registered"):
        host.add_module("a", "Noch einmal A", lambda: NotesApp("A2"))


def test_menu_rebuild_of_active_module_reaches_host_bar(host):
    (a,) = _shown(host, "a")
    new_definitions = host.slots["b"].menu_definitions or host.menu_bar.definitions[:1]
    a._menu_bar.set_definitions(new_definitions)
    assert host.menu_bar.definitions == tuple(new_definitions)


def test_theme_switch_from_a_module_reaches_every_module_without_system_colours(host):
    a, b = _shown(host, "a", "b")
    dark = next(k for k in THEME_ORDER if is_dark_color(get_theme(k)["bg_main"]) and k != host.theme_key)
    a._builtin_theme_items()[THEME_ORDER.index(dark)].command()  # radio in a module's Ansicht menu
    host.tk_root.update_idletasks()
    assert host.theme_key == a.theme_key == b.theme_key == dark
    assert dark in a.themes and dark in b.themes
    findings = audit_theme(host.tk_root, get_theme(dark).values())
    assert findings == [], format_findings(findings)


def test_raising_on_close_aborts_the_close(host):
    a, _b = _shown(host, "a", "b")

    def broken_close():
        raise RuntimeError("Prüfung kaputt")

    host.slots["a"].on_close = broken_close
    with pytest.raises(RuntimeError, match="Prüfung kaputt"):
        host.close()
    assert _alive(host.tk_root)


def test_theme_error_in_one_module_still_themes_the_others(host, monkeypatch):
    a, b = _shown(host, "a", "b")
    target = next(k for k in THEME_ORDER if k != host.theme_key)

    def broken_apply(theme_key):
        raise RuntimeError("Umfärben kaputt")

    monkeypatch.setattr(a, "apply_theme", broken_apply)
    with pytest.raises(RuntimeError, match="Umfärben kaputt"):
        host.set_theme(target)
    assert host.theme_key == target and b.themes[-1] == target


def test_theme_changes_are_reported_after_the_modules_are_themed():
    reported: list[tuple[str, list[str]]] = []
    host = _new_host(("a", "Modul A", lambda: NotesApp("A")),
                     on_theme_changed=lambda key: reported.append((key, list(a.themes))))
    try:
        a = host.show("a")
        assert reported == []  # the initial theme is not a change
        target = next(k for k in THEME_ORDER if k != host.theme_key)
        a._builtin_theme_items()[THEME_ORDER.index(target)].command()  # a module's Ansicht radio
        assert [key for key, _ in reported] == [target]  # reported once ...
        assert reported[0][1][-1] == target  # ... after the module was themed
    finally:
        host.tk_root.destroy()


def test_theme_change_is_reported_even_if_a_module_fails(monkeypatch):
    reported: list[str] = []
    host = _new_host(("a", "Modul A", lambda: NotesApp("A")), on_theme_changed=reported.append)
    try:
        a = host.show("a")
        monkeypatch.setattr(a, "apply_theme", lambda _key: (_ for _ in ()).throw(RuntimeError("kaputt")))
        target = next(k for k in THEME_ORDER if k != host.theme_key)
        with pytest.raises(RuntimeError, match="kaputt"):
            host.set_theme(target)
        assert reported == [target]  # the window's theme did change
    finally:
        host.tk_root.destroy()


@pytest.fixture
def clean_files_context():
    reset_app_context()
    yield
    reset_app_context()


def _configuring(name: str, kinds: tuple[str, ...], open_after: bool, **app_kwargs):
    """Factory that configures the files context like an app's composition root, then builds."""
    def factory():
        configure_app(name, kinds)
        apply_export_settings({"export_open_after": open_after})
        return NotesApp(name, **app_kwargs)

    return factory


def test_files_context_follows_the_active_module(clean_files_context):
    host = _new_host(("k", "Korrektor", _configuring("Korrektor", ("pdf", "csv"), True)),
                     ("b", "Blattwerk", _configuring("Blattwerk", ("pdf",), False)))
    try:
        host.show("k")
        assert app_context().app_id == "Korrektor" and current_export_settings().open_after_export is True
        host.show("b")
        assert app_context().app_id == "Blattwerk" and current_export_settings().open_after_export is False
        host.show("k")
        assert app_context().export_kinds == {"pdf", "csv"} and current_export_settings().open_after_export is True
        apply_export_settings({"export_open_after": False})  # Korrektor's settings dialog saved
        host.show("b")
        host.show("k")
        assert current_export_settings().open_after_export is False  # the change stayed Korrektor's
    finally:
        host.tk_root.destroy()


def test_failed_build_leaves_no_half_configured_files_context(clean_files_context):
    host = _new_host(("k", "Korrektor", _configuring("Korrektor", ("pdf",), True)),
                     ("x", "Kaputt", _configuring("Kaputt", ("png",), False, fail_after_binding=True)))
    try:
        host.show("k")
        host.show("x")
        assert host.slots["x"].state == SLOT_FAILED
        assert app_context().app_id == "Korrektor"
    finally:
        host.tk_root.destroy()


def test_window_geometry_belongs_to_the_host_when_embedded(host):
    """Embedded, ``geometry_memory`` is ``None``: a module never remembers the host window's size."""
    (a,) = _shown(host, "a")
    assert a.geometry_memory(load=lambda: "640x480+10+10", save=lambda _g: None, enabled=lambda: True) is None


def test_window_geometry_standalone_is_remembered_and_restored():
    """Standalone, ``geometry_memory`` restores a visible geometry and leaves the maximized state."""
    app = create_tk_root(lambda: NotesApp("Allein"))
    try:
        memory = app.geometry_memory(load=lambda: "640x480+30+40", save=lambda _g: None, enabled=lambda: True)
        memory.restore()
        app.tk_root.update_idletasks()
        assert app.tk_root.state() == "normal"
        assert app.tk_root.geometry().startswith("640x480")
    finally:
        app.tk_root.destroy()


def test_is_embedded_tells_module_from_standalone(host):
    (a,) = _shown(host, "a")
    assert a.is_embedded is True
    app = create_tk_root(lambda: NotesApp("Allein"))
    try:
        assert app.is_embedded is False
    finally:
        app.tk_root.destroy()


def test_text_font_settings_apply_standalone_only(host):
    from bw_gui.theming._text_font import ensure_text_font

    a, = _shown(host, "a")
    before = ensure_text_font(host.tk_root).cget("size")
    other_size = 14 if int(before) != 14 else 12
    assert a.apply_text_font_settings({"text_font_size": other_size})[1] == int(before)  # embedded: unchanged
    assert int(ensure_text_font(host.tk_root).cget("size")) == int(before)

    app = create_tk_root(lambda: NotesApp("Allein"))
    try:
        assert app.apply_text_font_settings({"text_font_size": other_size})[1] == other_size
        assert int(ensure_text_font(app.tk_root).cget("size")) == other_size
    finally:
        app.tk_root.destroy()
