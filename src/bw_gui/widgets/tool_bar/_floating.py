"""The small window of an open drawer or toolbox, and when it closes by itself."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from typing import Any

from bw_gui.contracts.pointer import ClickEvent
from bw_gui.contracts.screen_geometry import Point, Rect, Side
from bw_gui.runtime import widgets
from bw_gui.runtime.overlay_stack import OverlayCategory, register_overlay
from bw_gui.runtime.platform import refuse_activation
from bw_gui.runtime.pointer import on_global_click
from bw_gui.runtime.screen_placement import new_overlay_window, place_overlay_now
from bw_gui.theming._theme_manager import get_theme

__all__ = ["FloatingPanel", "screen_rect"]

_WATCH_MS = 120
_GRACE_CHECKS = 3
"""So many checks in a row may find the pointer outside: a slip off the edge closes nothing."""


class FloatingPanel:
    """One window at a time beside an anchor. It never takes the keyboard focus by itself.

    It closes on Escape (``close_topmost``), a click elsewhere, if wanted when the pointer was
    inside and has left for a moment, and when the program's window is left, minimised or hides the
    anchor. While the user types in a field of the panel, leaving it with the pointer closes
    nothing; closing then gives the focus back to where it was.
    """

    def __init__(self, owner: Any, on_closed: Callable[[], object]) -> None:
        """Nothing is created yet.

        Args:
            owner: The bar; the panel goes with it.
            on_closed: Called once whenever the panel is gone, whatever closed it.
        """
        self._owner = owner
        self._on_closed = on_closed
        self._popup: tk.Toplevel | None = None
        self._beside: Any = None
        self._close_on_leave = False
        self._place: Callable[[], object] = lambda: None
        self._focus_before = ""
        self._was_inside = False
        self._outside_checks = 0
        self._watch: str | None = None

    @property
    def is_open(self) -> bool:
        """Whether the panel is shown."""
        return self._popup is not None

    @property
    def window(self) -> tk.Toplevel | None:
        """The window (for tests)."""
        return self._popup

    def open(
        self, build: Callable[[Any], widgets.Frame], at: Any, sides: tuple[Side, ...], *, close_on_leave: bool
    ) -> widgets.Frame:
        """Show a panel instead of any other one.

        Args:
            build: Creates the content in the parent it gets. If it raises, nothing opens.
            at: The widget the panel stands beside, or a point of the screen.
            sides: Where to stand, by preference.
            close_on_leave: Whether the panel closes when the pointer was inside and has left.

        Returns:
            The content.
        """
        self.close()
        window = self._owner.winfo_toplevel()
        popup = new_overlay_window(self._owner)
        try:
            popup.configure(background=get_theme()["border"])
            content = build(popup)
            content.pack(fill="both", expand=True, padx=1, pady=1)
        except BaseException:
            popup.destroy()
            raise
        popup.transient(window)
        refuse_activation(popup)
        self._popup = popup
        self._beside = None if isinstance(at, Point) else at
        self._close_on_leave = close_on_leave
        self._focus_before = self._focus()
        self._was_inside, self._outside_checks = False, 0

        def place() -> None:
            """Stand beside the anchor, wherever that is now."""
            anchor = Rect(at.x, at.y, at.x + 1, at.y + 1) if isinstance(at, Point) else screen_rect(at)
            place_overlay_now(popup, anchor=anchor, placement=sides, tk_context=window, gap=2, margin=0)

        self._place = place
        place()
        register_overlay(popup, OverlayCategory.NON_MODAL_POPUP, toplevel=popup, close=self.close)
        on_global_click(popup, self._on_click_anywhere, owner=popup)
        popup.bind("<Destroy>", self._on_destroy, add="+")
        self._watch = popup.after(_WATCH_MS, self._check)
        return content

    def close(self) -> None:
        """Close the panel; does nothing if none is open."""
        popup = self._popup
        if popup is None:
            return
        if self._holds(self._focus()):
            # Before destroying: Windows would hand the focus to another window.
            before = self._focus_before
            target = before if before and int(popup.tk.call("winfo", "exists", before)) else str(self._owner.winfo_toplevel())
            popup.tk.call("focus", target)
        popup.destroy()  # goes on in _on_destroy

    def place_again(self) -> None:
        """Stand beside the anchor again after the content changed its size."""
        if self._popup is not None:
            self._place()

    def recolour(self) -> None:
        """Take the colour of the current theme for the edge."""
        if self._popup is not None:
            self._popup.configure(background=get_theme()["border"])

    def _check(self) -> None:
        """Look every few moments whether the panel is still wanted."""
        popup = self._popup
        if popup is None:
            return
        self._watch = None
        if self._is_left(popup):
            self.close()
        else:
            self._watch = popup.after(_WATCH_MS, self._check)

    def _is_left(self, popup: tk.Toplevel) -> bool:
        """Whether the user is somewhere else: in another window, or with the pointer away from here."""
        focus = self._focus()
        if self._focus_before and not focus:
            return True  # another program; without focus at the start that says nothing
        if not (self._beside or self._owner.winfo_toplevel()).winfo_viewable():
            return True
        if not self._close_on_leave:
            return False
        x, y = popup.winfo_pointerxy()
        near = [screen_rect(popup)] + ([screen_rect(self._beside)] if self._beside is not None else [])
        if self._holds(focus) or any(rect.contains_point(x, y) for rect in near):
            self._was_inside, self._outside_checks = True, 0
            return False
        self._outside_checks += 1
        return self._was_inside and self._outside_checks >= _GRACE_CHECKS

    def _on_click_anywhere(self, event: ClickEvent) -> None:
        """A click beside the panel closes it; one on the anchor is the anchor's business."""
        if not self._holds(str(event.widget)) and str(event.widget) != str(self._beside):
            self.close()

    def _on_destroy(self, event: tk.Event) -> None:
        """The window is gone, closed here or together with the bar."""
        popup = self._popup
        if popup is None or event.widget is not popup:
            return
        if self._watch is not None:
            popup.after_cancel(self._watch)
        self._popup, self._watch = None, None
        self._on_closed()

    def _holds(self, path: str) -> bool:
        """Whether the widget of this Tk path lies in the panel (also the list of a combobox in it)."""
        return self._popup is not None and (path + ".").startswith(f"{self._popup}.")

    def _focus(self) -> str:
        """Tk path of the widget with the keyboard focus; empty while another program has it.

        The path, not ``focus_get()``: that fails for the list of a combobox.
        """
        return str(self._owner.tk.call("focus"))


def screen_rect(widget: Any) -> Rect:
    """Where the widget is on the screen, without processing events as ``widget_rect`` does."""
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    return Rect(x, y, x + widget.winfo_width(), y + widget.winfo_height())
