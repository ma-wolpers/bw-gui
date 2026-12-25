"""Tests for ``bw_gui.testing.window_state``: building a module must leave the window alone.

A well-behaved module (bw-gui widgets, no window-wide calls) leaves every key unchanged;
each kind of window-wide change a module could make is reported by name.
"""

from __future__ import annotations

import pytest

from bw_gui.hosting import ModuleHost
from bw_gui.runtime import BwBaseWindow, ui, widgets
from bw_gui.testing.tk_root import create_tk_root, default_root
from bw_gui.testing.window_state import SHARED_STYLE_NAMES, changed_window_wide_state, window_wide_state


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


def test_shared_styles_cover_bw_gui_surfaces_and_tree_heading():
    assert {"TButton", "Treeview", "Treeview.Heading", "Panel.TFrame", "Toolbar.TFrame"} <= set(SHARED_STYLE_NAMES)
    assert len(SHARED_STYLE_NAMES) == len(set(SHARED_STYLE_NAMES))
