"""Run optional warm-up work (deferred imports, font registration) once the user is idle.

Contract: ``docs/IDLE_PRELOAD_CONTRACT.md``. In short: one queue per Tk
interpreter, each key at most once, one task per check on the main thread,
only while ``user_idle_ms`` reports at least ``IDLE_AFTER_MS`` of quiet input;
errors are logged and swallowed; destroying the root drops everything.

Typical use, next to a lazy import at first use::

    preload_when_idle(window, "korrektor.mark_renderer",
                      lambda: importlib.import_module("korrektor.infrastructure.rendering.mark_renderer"))

GRENZE: A running task blocks the UI for its duration (keep each task to one
step); idle is system-wide, so preloading waits while the user works in
another program.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from ._tk_identity import InterpreterRuntime, runtime_for
from .user_idle import user_idle_ms

IDLE_AFTER_MS = 3000
POLL_MS = 500
_NEXT_TASK_MS = 50
_PART = "idle_preload"
_LOG = logging.getLogger(__name__)


class _PreloadQueue:
    """The preload queue of one interpreter (see the module docstring for the rules)."""

    def __init__(self, runtime: InterpreterRuntime) -> None:
        """Start empty and without timer; register the teardown with *runtime*.

        Args:
            runtime: The interpreter runtime whose root owns the ``after`` timer.
        """
        self._root = runtime.root
        self._tasks: dict[str, Callable[[], Any]] = {}
        self._seen: set[str] = set()
        self._after_id: str | None = None
        self._first_queued: float | None = None
        runtime.on_destroy(self._dispose)

    def add(self, key: str, task: Callable[[], Any]) -> None:
        """Queue *task* under *key* unless the key is waiting or already ran; start checking."""
        if key in self._seen:
            return
        self._seen.add(key)
        self._tasks[key] = task
        if self._first_queued is None:
            self._first_queued = time.monotonic()
        self._schedule(POLL_MS)

    def pending(self) -> tuple[str, ...]:
        """Keys still waiting, in run order."""
        return tuple(self._tasks)

    def _schedule(self, delay_ms: int) -> None:
        """Arrange one check after *delay_ms* unless one is pending already."""
        if self._after_id is None and self._tasks:
            self._after_id = self._root.after(delay_ms, self._check)

    def _is_idle(self) -> bool:
        """Whether input has been quiet long enough (plain delay where Tk cannot tell)."""
        idle = user_idle_ms(self._root)
        if idle is not None:
            return idle >= IDLE_AFTER_MS
        waited_ms = (time.monotonic() - (self._first_queued or time.monotonic())) * 1000
        return waited_ms >= IDLE_AFTER_MS

    def _check(self) -> None:
        """Run the next task if the user is idle, then arrange the next check."""
        self._after_id = None
        if not self._tasks:
            return
        if not self._is_idle():
            self._schedule(POLL_MS)
            return
        key = next(iter(self._tasks))
        task = self._tasks.pop(key)
        try:
            task()
        except Exception:  # noqa: BLE001 - a preload is optional; the real path does the work
            _LOG.exception("Vorladen von %r fehlgeschlagen", key)
        if not self._tasks:
            self._first_queued = None
        self._schedule(_NEXT_TASK_MS)

    def _dispose(self) -> None:
        """Cancel the pending check and drop the queue (root destroyed)."""
        if self._after_id is not None:
            try:
                self._root.after_cancel(self._after_id)
            except Exception:  # noqa: BLE001 - the interpreter may already be gone
                pass
        self._after_id = None
        self._tasks.clear()


def preload_when_idle(widget: Any, key: str, task: Callable[[], Any]) -> None:
    """Queue *task* to run once the user has been idle for ``IDLE_AFTER_MS``.

    Args:
        widget: Any widget of the program (selects the interpreter's queue).
        key:    Name of the warm-up, unique per interpreter, e.g. the module
                name it imports. A key that is waiting or already ran is ignored.
        task:   Callable without arguments; optional and idempotent (the program
                must work the same without it). Its exceptions are logged.
    """
    queue: _PreloadQueue = runtime_for(widget).part(_PART, _PreloadQueue)
    queue.add(key, task)


def pending_preloads(widget: Any) -> tuple[str, ...]:
    """Return the keys still waiting in *widget*'s interpreter, in run order (empty without queue)."""
    queue = runtime_for(widget).peek(_PART)
    return queue.pending() if queue is not None else ()
