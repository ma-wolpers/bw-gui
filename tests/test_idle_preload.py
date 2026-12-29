"""Idle preload (docs/IDLE_PRELOAD_CONTRACT.md): once per key, in order, only when idle, errors logged, lifetime."""

from __future__ import annotations

import logging
import time
import tkinter as tk
from itertools import count

import pytest

from bw_gui.runtime import idle_preload, pending_preloads, preload_when_idle
from bw_gui.runtime._tk_identity import existing_runtime
from bw_gui.testing.tk_root import create_tk_root

_KEYS = count()


def _key(name: str) -> str:
    """A key unique across tests (the shared root keeps its queue between tests)."""
    return f"{name}-{next(_KEYS)}"


def _pump(root: tk.Misc, until, timeout: float = 2.0) -> None:
    """Process Tk events until *until()* is true or *timeout* seconds passed."""
    end = time.monotonic() + timeout
    while not until() and time.monotonic() < end:
        root.update()
        time.sleep(0.005)


@pytest.fixture
def idle(monkeypatch):
    """Fast timers and a controllable idle time (``state["ms"]``; ``None`` = Tk cannot tell)."""
    state = {"ms": 10_000}
    monkeypatch.setattr(idle_preload, "POLL_MS", 5)
    monkeypatch.setattr(idle_preload, "_NEXT_TASK_MS", 1)
    monkeypatch.setattr(idle_preload, "user_idle_ms", lambda _widget: state["ms"])
    return state


def test_tasks_run_once_in_order_when_idle(_shared_tk_root, idle):
    root = _shared_tk_root
    log: list[str] = []
    first, second = _key("first"), _key("second")
    preload_when_idle(root, first, lambda: log.append("first"))
    preload_when_idle(root, second, lambda: log.append("second"))
    preload_when_idle(root, first, lambda: log.append("again"))  # waiting key: ignored
    assert pending_preloads(root)[-2:] == (first, second)
    _pump(root, lambda: len(log) == 2)
    preload_when_idle(root, first, lambda: log.append("after"))  # key already ran: ignored
    _pump(root, lambda: False, timeout=0.05)
    assert log == ["first", "second"]
    assert first not in pending_preloads(root)


def test_nothing_runs_while_the_user_is_active(_shared_tk_root, idle):
    root = _shared_tk_root
    idle["ms"] = 200
    log: list[str] = []
    key = _key("busy")
    preload_when_idle(root, key, lambda: log.append("ran"))
    _pump(root, lambda: False, timeout=0.1)
    assert log == [] and key in pending_preloads(root)
    idle["ms"] = idle_preload.IDLE_AFTER_MS
    _pump(root, lambda: bool(log))
    assert log == ["ran"]


def test_a_failing_task_is_logged_and_the_next_still_runs(_shared_tk_root, idle, caplog, monkeypatch):
    root = _shared_tk_root
    reported: list[BaseException] = []
    monkeypatch.setattr(root, "report_callback_exception", lambda _t, exc, _tb: reported.append(exc))
    log: list[str] = []

    def broken() -> None:
        raise ImportError("kaputt")

    bad = _key("broken")
    preload_when_idle(root, bad, broken)
    preload_when_idle(root, _key("next"), lambda: log.append("next"))
    with caplog.at_level(logging.ERROR, logger=idle_preload.__name__):
        _pump(root, lambda: bool(log))
    assert log == ["next"] and reported == []
    assert any(bad in record.getMessage() and record.exc_info for record in caplog.records)


def test_a_task_can_queue_another_which_runs_last(_shared_tk_root, idle):
    root = _shared_tk_root
    log: list[str] = []
    inner = _key("inner")

    def outer() -> None:
        log.append("outer")
        preload_when_idle(root, inner, lambda: log.append("inner"))

    preload_when_idle(root, _key("outer"), outer)
    preload_when_idle(root, _key("middle"), lambda: log.append("middle"))
    _pump(root, lambda: len(log) == 3)
    assert log == ["outer", "middle", "inner"]


def test_unknown_idle_time_falls_back_to_a_plain_delay(_shared_tk_root, idle, monkeypatch):
    root = _shared_tk_root
    idle["ms"] = None
    monkeypatch.setattr(idle_preload, "IDLE_AFTER_MS", 60)
    log: list[str] = []
    started = time.monotonic()
    preload_when_idle(root, _key("delay"), lambda: log.append(time.monotonic() - started))
    _pump(root, lambda: bool(log))
    assert log and log[0] >= 0.05


def test_destroying_the_root_drops_queue_and_timer(idle):
    root = create_tk_root()
    root.withdraw()
    idle["ms"] = 0  # never idle: the task stays queued
    preload_when_idle(root, "stays", lambda: None)
    preload_queue = existing_runtime(root).peek("idle_preload")
    assert preload_queue.pending() == ("stays",) and preload_queue._after_id is not None
    root.destroy()
    assert preload_queue.pending() == () and preload_queue._after_id is None
