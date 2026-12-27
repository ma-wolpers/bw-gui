"""„Fenstergröße merken“: the one flow for remembering a main window's size and position.

Rules: ``docs/APPEARANCE_SETTINGS_CONTRACT.md`` („Window geometry“, invariant 7). The app
gives three callables (``load``, ``save``, ``enabled``) and keeps the string in its own
store; bw-gui decides when to store, what to restore and whether a stored geometry is
still visible (a desktop and a laptop with other monitors share one settings folder).
Embedded windows get no memory (``BwBaseWindow.geometry_memory`` returns ``None``): the
``ModuleHost`` owns the window and has its own memory.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable

from bw_gui.contracts.screen_geometry import Rect

from .screen_placement import get_monitor_info
from .widget_events import on_resize

__all__ = ["MAXIMIZED", "WindowGeometryMemory", "geometry_is_visible", "parse_geometry"]

LOG = logging.getLogger(__name__)

MAXIMIZED = "zoomed"
"""Stored instead of a geometry while the window is maximised; restoring it keeps the window maximised."""

_GEOMETRY = re.compile(r"^\s*(\d+)x(\d+)([+-])(-?\d+)([+-])(-?\d+)\s*$")
_MIN_VISIBLE_WIDTH = 120
_MIN_VISIBLE_HEIGHT = 40
_DEBOUNCE_MS = 450


def parse_geometry(text: object) -> Rect | None:
    """``"1200x800+40+30"`` (also ``+-10`` / ``-10`` offsets) as a ``Rect``; ``None`` if invalid."""
    match = _GEOMETRY.match(str(text)) if isinstance(text, str) else None
    if match is None:
        return None
    width, height = int(match.group(1)), int(match.group(2))
    left = int(match.group(4)) * (-1 if match.group(3) == "-" else 1)
    top = int(match.group(6)) * (-1 if match.group(5) == "-" else 1)
    if width <= 0 or height <= 0:
        return None
    return Rect(left, top, left + width, top + height)


def geometry_is_visible(text: object, *, tk_context) -> bool:
    """``True`` if the geometry *text* overlaps a monitor's work area enough to grab the window.

    Asks ``get_monitor_info`` for the monitor nearest to the rectangle (multi-monitor
    aware, ``SCREEN_PLACEMENT_CONTRACT.md``) and requires at least 120 x 40 pixels of it
    inside that work area, so the title bar can be reached.

    Args:
        text: A Tk geometry string.
        tk_context: Any live widget of the interpreter.
    """
    rect = parse_geometry(text)
    if rect is None:
        return False
    try:
        area = get_monitor_info(rect, tk_context=tk_context).work_area
    except Exception:  # noqa: BLE001 - no monitor information: do not risk an unreachable window
        LOG.warning("Fenstergröße: Monitor nicht ermittelbar", exc_info=True)
        return False
    width = min(rect.right, area.right) - max(rect.left, area.left)
    height = min(rect.bottom, area.bottom) - max(rect.top, area.top)
    return width >= _MIN_VISIBLE_WIDTH and height >= _MIN_VISIBLE_HEIGHT


class WindowGeometryMemory:
    """Restore, track and store one toplevel's geometry while „Fenstergröße merken“ is on.

    Args:
        root: The toplevel (``BwBaseWindow.tk_root`` or ``ModuleHost.tk_root``).
        load: Returns the stored string (a geometry or :data:`MAXIMIZED`) or ``None``.
        save: Stores the string; ``None`` means "forget it" (the setting was switched off).
        enabled: Returns the current ``remember_window_geometry`` value.

    Exceptions of ``save`` are logged, never raised into Tk's event loop.
    """

    def __init__(self, root, *, load: Callable[[], str | None], save: Callable[[str | None], None],
                 enabled: Callable[[], bool]) -> None:
        self._root = root
        self._load = load
        self._save = save
        self._enabled = enabled
        self._after_id: str | None = None
        self._subscription = None

    def restore(self) -> bool:
        """Apply the stored geometry at the start; ``True`` if the window took it.

        Does nothing (``False``) when the setting is off, nothing is stored, the string
        is invalid or not visible on any monitor (logged): the window then opens as it
        would without the setting. :data:`MAXIMIZED` keeps the window maximised.
        """
        if not self._enabled():
            return False
        stored = self._load()
        if not stored:
            return False
        if stored == MAXIMIZED:
            self._root.state("zoomed")
            return True
        if not geometry_is_visible(stored, tk_context=self._root):
            LOG.info("Fenstergröße %r liegt auf keinem Bildschirm; Fenster öffnet maximiert", stored)
            return False
        self._root.state("normal")  # a geometry only wins over "zoomed" in the normal state
        self._root.geometry(stored)
        return True

    def start_tracking(self) -> None:
        """Store the geometry 450 ms after the last resize or move (only while enabled)."""
        if self._subscription is None:
            self._subscription = on_resize(self._root, self._schedule)

    def _schedule(self, _event=None) -> None:
        """Debounce: restart the timer on every ``<Configure>`` of the toplevel."""
        if not self._enabled():
            return
        if self._after_id is not None:
            self._root.after_cancel(self._after_id)
        self._after_id = self._root.after(_DEBOUNCE_MS, self.flush)

    def current(self) -> str:
        """The string to store now: the geometry, or :data:`MAXIMIZED` while maximised."""
        if str(self._root.state()) == "zoomed":
            return MAXIMIZED
        return str(self._root.geometry())

    def flush(self) -> None:
        """Store the current geometry now (for ``on_close``); forget it when the setting is off."""
        if self._after_id is not None:
            try:
                self._root.after_cancel(self._after_id)
            except Exception:  # noqa: BLE001 - the timer may already have fired
                pass
            self._after_id = None
        try:
            if not self._enabled():
                if self._load() is not None:
                    self._save(None)
                return
            geometry = self.current()
            if geometry != self._load():
                self._save(geometry)
        except Exception:  # noqa: BLE001 - storing must never break closing or Tk's loop
            LOG.exception("Fenstergröße speichern fehlgeschlagen")
