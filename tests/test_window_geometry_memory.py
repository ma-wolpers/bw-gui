"""„Fenstergröße merken“ (``APPEARANCE_SETTINGS_CONTRACT.md``, invariant 7): restore only what is visible."""

from __future__ import annotations

import pytest

from bw_gui.contracts.screen_geometry import MonitorInfo, MonitorSource, Rect
from bw_gui.runtime import window_geometry_memory as memory_module
from bw_gui.runtime.window_geometry_memory import MAXIMIZED, WindowGeometryMemory, geometry_is_visible, parse_geometry

_SCREEN = Rect(0, 0, 1920, 1040)


@pytest.fixture
def one_monitor(monkeypatch):
    """A single 1920 x 1040 work area, whatever monitors the test machine has."""
    info = MonitorInfo(bounds=Rect(0, 0, 1920, 1080), work_area=_SCREEN, source=MonitorSource.TK_SCREEN, primary=True)
    monkeypatch.setattr(memory_module, "get_monitor_info", lambda _target, *, tk_context: info)


class Store:
    """The app's store: one string or ``None``."""

    def __init__(self, value: str | None = None, enabled: bool = True) -> None:
        self.value = value
        self.enabled = enabled
        self.saves: list[str | None] = []

    def save(self, value: str | None) -> None:
        self.value = value
        self.saves.append(value)

    def memory(self, root) -> WindowGeometryMemory:
        return WindowGeometryMemory(root, load=lambda: self.value, save=self.save, enabled=lambda: self.enabled)


@pytest.mark.parametrize(("text", "rect"), [
    ("800x600+10+20", Rect(10, 20, 810, 620)),
    ("800x600+-1910+5", Rect(-1910, 5, -1110, 605)),
    ("800x600-10-20", Rect(-10, -20, 790, 580)),
    ("garbage", None), ("0x600+0+0", None), (None, None),
])
def test_parse_geometry(text, rect) -> None:
    assert parse_geometry(text) == rect


@pytest.mark.parametrize(("text", "visible"), [
    ("800x600+100+100", True),
    ("800x600+1850+100", False),   # only 70 px on screen: the title bar is hard to grab
    ("800x600+-2500+100", False),  # a monitor that is gone (laptop without the desktop's second screen)
    ("800x600+100+1020", False),
    ("kaputt", False),
])
def test_visibility_needs_a_reachable_part(one_monitor, _shared_tk_root, text, visible) -> None:
    assert geometry_is_visible(text, tk_context=_shared_tk_root) is visible


def test_restore_applies_only_visible_enabled_geometry(one_monitor, _shared_tk_root) -> None:
    assert Store("500x300+-3000+0").memory(_shared_tk_root).restore() is False
    assert Store("500x300+50+60", enabled=False).memory(_shared_tk_root).restore() is False
    assert Store(None).memory(_shared_tk_root).restore() is False
    assert Store("500x300+50+60").memory(_shared_tk_root).restore() is True
    _shared_tk_root.update_idletasks()
    assert _shared_tk_root.geometry().startswith("500x300")
    _shared_tk_root.geometry("400x300+0+0")


def test_flush_stores_changes_and_forgets_when_switched_off(_shared_tk_root) -> None:
    store = Store(None)
    memory = store.memory(_shared_tk_root)
    memory.flush()
    assert store.value == str(_shared_tk_root.geometry())
    memory.flush()
    assert len(store.saves) == 1  # unchanged: no second write
    store.enabled = False
    memory.flush()
    assert store.value is None


def test_maximised_window_is_stored_and_restored_as_maximised(one_monitor, _shared_tk_root, monkeypatch) -> None:
    store = Store(None)
    memory = store.memory(_shared_tk_root)
    monkeypatch.setattr(_shared_tk_root, "state", lambda *args: "zoomed" if not args else None)
    memory.flush()
    assert store.value == MAXIMIZED
    calls: list[tuple] = []
    monkeypatch.setattr(_shared_tk_root, "state", lambda *args: calls.append(args))
    assert memory.restore() is True and calls == [("zoomed",)]


def test_save_errors_never_reach_tk(_shared_tk_root) -> None:
    def broken(_value) -> None:
        raise OSError("Platte voll")

    WindowGeometryMemory(_shared_tk_root, load=lambda: None, save=broken, enabled=lambda: True).flush()
