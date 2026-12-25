"""``widgets.Combobox``: a ``ttk.Combobox`` whose value the mouse wheel never changes.

The wheel policy itself lives in the scroll resolver (``scroll_resolver``, "Combobox"):
it removes Tk's ``TCombobox`` wheel binding once per interpreter and lets the wheel
scroll the enclosing ``ScrollableFrame``. This class only makes sure the resolver
exists as soon as a combobox does - also in a window without any scroll frame.

``release_focus_after_list`` covers the other Tk habit: a closed list leaves the keyboard
focus on the combobox (``docs/WIDGET_EVENTS_CONTRACT.md``, "Focus after a combobox list").
"""

from __future__ import annotations

from typing import Any

from tkinter import ttk

from bw_gui.contracts.subscription import Subscription

from ._tk_identity import interpreter_root
from .scroll_resolver import scroll_resolver_for
from .widget_events import on_focus_change


class Combobox(ttk.Combobox):
    """``ttk.Combobox`` with the bw-gui wheel policy (same constructor and API)."""

    def __init__(self, master: Any = None, **kwargs: Any) -> None:
        """Create the combobox, then ensure the interpreter's scroll resolver (quiets the wheel).

        Args:
            master: Parent widget (Tk's default root when ``None``).
            **kwargs: Forwarded to ``ttk.Combobox``.
        """
        super().__init__(master, **kwargs)
        scroll_resolver_for(self)


def release_focus_after_list(combobox: Any) -> Subscription:
    """Give the keyboard focus back to the window whenever *combobox*'s list closes.

    For comboboxes that only navigate ("go to page ..."): Tk focuses the combobox when its
    list closes, so the window's arrow keys seem dead and Down opens the list again. It
    applies to every way of closing the list, also when the same entry was picked (which
    ``on_combobox_select`` does not report) or none.

    The hand-over waits for idle, after the pick handler: if that focused another widget,
    the focus stays there. A combobox reached with Tab keeps the focus until its list was
    open. Closing with Tab moves on to the next widget as usual.

    Args:
        combobox: The ``widgets.Combobox``.

    Returns:
        Subscription; ``remove()`` restores Tk's behaviour, destroying the widget ends it.
    """
    root = interpreter_root(combobox)
    list_open = False

    def _on_lost(_change: Any) -> None:
        """Note whether the focus went to the own list: ttk sets ``pressed`` while that is open."""
        nonlocal list_open
        list_open = combobox.instate(["pressed"])

    def _on_gained(_change: Any) -> None:
        """Focus is back after the list was open: hand it over once pending events are done."""
        nonlocal list_open
        if list_open:
            list_open = False
            root.after_idle(_release)

    def _release() -> None:
        """Focus the window if the combobox still exists, is closed and still has the focus."""
        if combobox.winfo_exists() and combobox.instate(["focus", "!pressed"]):
            combobox.winfo_toplevel().focus_set()

    return on_focus_change(combobox, on_gained=_on_gained, on_lost=_on_lost)
