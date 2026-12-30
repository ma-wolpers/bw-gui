"""Program symbol and taskbar identity (``runtime/window_icon.py``).

The WinAPI step itself is not observable headless; these tests pin the decisions
around it: Windows only, never fatal, the symbol of a standalone window and of a
``ModuleHost``, never of an embedded module (``MODULE_HOST_CONTRACT.md`` invariant 5).
"""

from __future__ import annotations

import pytest

from bw_gui.hosting import ModuleHost
from bw_gui.hosting import module_host as module_host_module
from bw_gui.runtime import BwBaseWindow, ui, window_icon
from bw_gui.runtime import base_window as base_window_module
from bw_gui.testing.tk_root import create_tk_root


class _FakeWindow:
    """Records ``iconbitmap`` calls; optionally fails like Tk with a bad file."""

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[dict] = []
        self.fail = fail

    def iconbitmap(self, **kwargs) -> None:
        self.calls.append(kwargs)
        if self.fail:
            raise ui.TclError("bitmap not defined")


@pytest.fixture
def on_windows(monkeypatch):
    """Pretend Windows and record the native step instead of calling the WinAPI."""
    native: list = []
    monkeypatch.setattr(window_icon, "_is_windows", lambda: True)
    monkeypatch.setattr(window_icon, "_apply_native_icon", lambda window, path: native.append((window, path)))
    return native


@pytest.fixture
def ico(tmp_path):
    path = tmp_path / "app.ico"
    path.write_bytes(b"\x00\x00\x01\x00")
    return path


def test_symbol_goes_to_tk_default_and_native_window(on_windows, ico):
    window = _FakeWindow()
    window_icon.apply_window_icon(window, ico)
    assert window.calls == [{"default": str(ico)}]
    assert on_windows == [(window, ico)]


@pytest.mark.parametrize("path", [None, "missing.ico"])
def test_no_or_missing_file_changes_nothing(on_windows, tmp_path, path):
    window = _FakeWindow()
    window_icon.apply_window_icon(window, None if path is None else tmp_path / path)
    assert window.calls == [] and on_windows == []


def test_tcl_error_is_not_fatal_and_skips_native_step(on_windows, ico):
    window = _FakeWindow(fail=True)
    window_icon.apply_window_icon(window, ico)
    assert on_windows == []


def test_other_platforms_are_no_ops(monkeypatch, ico):
    monkeypatch.setattr(window_icon, "_is_windows", lambda: False)
    window = _FakeWindow()
    window_icon.apply_window_icon(window, ico)
    window_icon.configure_process_identity("Test.Desktop")
    assert window.calls == []


class _App(BwBaseWindow):
    def __init__(self, icon=None) -> None:
        super().__init__(title="Symbol", geometry="300x200", start_maximized=False, icon=icon)

    def build_menu(self) -> list:
        return []

    def build_content(self, frame) -> None:
        ui.Frame(frame).pack()


def _record(monkeypatch, module) -> list:
    calls: list = []
    monkeypatch.setattr(module, "apply_window_icon", lambda window, path: calls.append(path))
    return calls


def test_standalone_window_shows_its_symbol(monkeypatch, ico):
    calls = _record(monkeypatch, base_window_module)
    app = create_tk_root(lambda: _App(icon=ico))
    try:
        assert calls == [ico]
    finally:
        app.tk_root.destroy()


def test_host_shows_its_symbol_and_embedded_modules_never_theirs(monkeypatch, ico, tmp_path):
    module_calls = _record(monkeypatch, base_window_module)
    host_calls = _record(monkeypatch, module_host_module)
    host = create_tk_root(lambda: ModuleHost(start_maximized=False, icon=ico))
    try:
        host.add_module("a", "Modul A", lambda: _App(icon=tmp_path / "module.ico"))
        host.show("a")
        assert host_calls == [ico]
        assert module_calls == []
    finally:
        host.tk_root.destroy()
