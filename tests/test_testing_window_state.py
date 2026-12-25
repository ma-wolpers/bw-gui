"""Tests for ``bw_gui.testing.window_state``: building a module must leave the window alone.

A well-behaved module (bw-gui widgets, no window-wide calls) leaves every key unchanged;
each kind of window-wide change a module could make is reported by name.
"""

from __future__ import annotations

import pytest

from bw_gui.hosting import ModuleHost
from bw_gui.runtime import BwBaseWindow, ui, widgets
from bw_gui.testing.tk_root import create_tk_root, default_root
from bw_gui.testing.window_state import (
    bw_gui_style_names,
    bw_gui_style_overrides,
    changed_window_wide_state,
    window_wide_state,
)
from bw_gui.theming import configure_ttk_theme


class _App(BwBaseWindow):
    """Minimal module: a label and a button; *on_build* may misbehave on purpose."""

    def __init__(self, on_build=None) -> None:
        self._on_build = on_build
        super().__init__(title="Demo", geometry="640x480", start_maximized=False)

    def build_content(self, frame) -> None:
        widgets.Label(frame, text="Demo").pack()
        widgets.Button(frame, text="OK").pack()
        if self._on_build is not None:
            self._on_build(self)


@pytest.fixture
def host():
    instance = create_tk_root(lambda: ModuleHost(start_maximized=False))
    # Tk keeps ``tk scaling`` per display, not per interpreter: a test that changes it
    # would leave every later Tk root of this process scaled, even after destroy().
    scaling = instance.tk_root.tk.call("tk", "scaling")
    with default_root(instance.tk_root):
        yield instance
        try:
            instance.tk_root.tk.call("tk", "scaling", scaling)
            instance.tk_root.destroy()
        except ui.TclError:
            pass


def _changes_of(host, on_build=None) -> list[str]:
    """Changed window-wide keys after building and showing one module."""
    before = window_wide_state(host.tk_root)
    host.add_module("demo", "Demo", lambda: _App(on_build))
    host.show("demo")
    host.tk_root.update()
    return changed_window_wide_state(before, window_wide_state(host.tk_root))


def test_a_well_behaved_module_changes_nothing(host):
    assert _changes_of(host) == []


@pytest.mark.parametrize(("misbehaviour", "key"), [
    (lambda app: widgets.Style(app.tk_root).configure("TButton", padding=(10, 6)), "style TButton"),
    (lambda app: widgets.Style(app.tk_root).map("Treeview", foreground=[("selected", "#000000")]), "style Treeview"),
    (lambda app: widgets.Style(app.tk_root).configure("Panel.TFrame", background="#123456"), "style Panel.TFrame"),
    (lambda app: widgets.Style(app.tk_root).configure("Action.Primary.TButton", background="#123456"),
     "style Action.Primary.TButton"),
    (lambda app: widgets.Style(app.tk_root).theme_use("default"), "ttk theme"),
    (lambda app: app.tk_root.tk.call("tk", "scaling", 2.5), "tk scaling"),
    (lambda app: app.tk_root.tk.call("font", "configure", "BwTextFont", "-size", 19), "text font"),
    (lambda app: app.tk_root.protocol("WM_DELETE_WINDOW", lambda: None), "close handler"),
    (lambda app: setattr(app.tk_root, "report_callback_exception", lambda *exc: None), "callback error handler"),
])
def test_each_window_wide_change_is_reported(host, misbehaviour, key):
    keys = [line.split(":", 1)[0] for line in _changes_of(host, misbehaviour)]
    if key == "ttk theme":  # another ttk theme brings its own style values: those change with it
        assert key in keys
    else:
        assert keys == [key]


def test_bw_gui_style_names_are_recorded_from_bw_gui_itself():
    names = bw_gui_style_names()
    assert {".", "TButton", "Treeview", "Treeview.Heading", "Panel.TFrame", "Toolbar.TFrame",
            "Action.Primary.TButton", "Segmented.TButton", "Checkbox.TCheckbutton"} <= set(names)
    assert len(names) == len(set(names))


def test_recording_the_names_leaves_the_callers_interpreter_alone(host):
    """The names come from a hidden interpreter: the caller's styles stay untouched."""
    style = widgets.Style(host.tk_root)
    style.configure("Own.TButton", background="#123456")
    bw_gui_style_names.cache_clear()
    bw_gui_style_names()
    assert str(style.lookup("Own.TButton", "background")) == "#123456"


def _own_theme(root, theme_key):
    """A well-behaved app theme: bw-gui first, then a style under its own name."""
    configure_ttk_theme(root, theme_key)
    widgets.Style(root).configure("Lesson.Own.TButton", background="#7C3AED")


def test_an_app_theme_with_own_names_overrides_nothing(host):
    assert bw_gui_style_overrides(host.tk_root, _own_theme, "mono_night") == []


@pytest.mark.parametrize("name", ["Action.Primary.TButton", "TButton", "Panel.TFrame", "."])
def test_an_app_theme_that_changes_a_bw_gui_style_is_reported(host, name):
    def theme(root, theme_key):
        _own_theme(root, theme_key)
        widgets.Style(root).configure(name, padding=(17, 9))

    changes = bw_gui_style_overrides(host.tk_root, theme, "mono_night")
    assert [line.split(":", 1)[0] for line in changes] == [f"style {name}"]


def test_a_changed_state_map_is_reported(host):
    def theme(root, theme_key):
        _own_theme(root, theme_key)
        widgets.Style(root).map("Action.Danger.TButton", background=[("active", "#000000")])

    changes = bw_gui_style_overrides(host.tk_root, theme, "mono_night")
    assert [line.split(":", 1)[0] for line in changes] == ["style Action.Danger.TButton"]
