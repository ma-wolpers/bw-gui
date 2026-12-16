"""Ctrl+click group action of the ``Checkbox`` (private; ``docs/TOGGLE_CONTRACT.md``, R9).

A Checkbox that stands for one member of a group (an expectation ticked for the
current person, while the same expectation exists for every person) may offer a
*group action*: Ctrl+click asks the consumer to apply the tick to the whole group.
The widget does not know the group, so it neither computes nor sets a value: it
calls ``on_select_all()`` and the consumer decides the direction from its domain
state, then refreshes ``variable`` and ``set_all_selected``.

Mechanism (verified by a spike on Tk 8.6, Windows): two widget-level bindings run
before the ``TCheckbutton`` class bindings. A group click returns ``"break"`` on
press (so ttk never enters ``pressed``) and on release (so ttk never invokes), and
calls the callback on release while the pointer is still over the widget - the
same rule ttk applies to a normal click. Modifiers are read through bw-gui's
modifier contract instead of ``<Control-...>`` patterns, whose minimum-set
matching would also fire for Ctrl+Alt (AltGr on German keyboards): Ctrl, with
Shift tolerated, is a group click; any Alt/Command, or an undecodable state, is
not, and the click stays a normal one.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from bw_gui._toggle_flow import ToggleFlow
from bw_gui.contracts.key_modifiers import UNKNOWN_MODIFIERS, modifiers_from_event

GroupCallback = Callable[[], None]


def is_group_click(event: tk.Event) -> bool:
    """True for a click with Ctrl held (Shift tolerated, no Alt/Command, known state)."""
    modifiers = modifiers_from_event(event)
    if modifiers is UNKNOWN_MODIFIERS:
        return False
    return modifiers.control and not modifiers.alt and not modifiers.command


def install_group_click(widget: tk.Widget, flow: ToggleFlow, callback: GroupCallback) -> None:
    """Bind Ctrl+click on *widget* to *callback* (see the module docstring).

    Contract details (R9):

    * Only a user click on an **enabled** widget calls *callback*; a disabled widget
      swallows the group click without effect (it would not react to a plain click
      either).
    * ``variable``, the mixed flag and the Supercheck flag stay untouched by the
      widget - there is no optimistic value, hence nothing to roll back. An
      exception from *callback* propagates to Tk's ``report_callback_exception``.
    * Re-entrancy: while *callback* or the widget's own ``on_select`` runs
      (``flow.in_callback``), a further group click does nothing; while *callback*
      runs, ``invoke()``/a plain click are neutralised by the same flag.
    * Lifecycle: the bindings belong to the widget and die with it.

    Args:
        widget:   The checkbox (a ``ttk.Checkbutton``).
        flow:     Its ``ToggleFlow`` (shared re-entrancy flag).
        callback: Called without arguments for each accepted group click.
    """

    def on_press(event: tk.Event) -> str | None:
        """Keep ttk from entering ``pressed`` for a group click."""
        return "break" if is_group_click(event) else None

    def on_release(event: tk.Event) -> str | None:
        """Run the group action on release over the widget; never let ttk invoke."""
        if not is_group_click(event):
            return None
        inside = 0 <= event.x < widget.winfo_width() and 0 <= event.y < widget.winfo_height()
        if inside and widget.instate(["!disabled"]) and not flow.in_callback:
            flow.in_callback = True
            try:
                callback()
            finally:
                flow.in_callback = False
        return "break"

    widget.bind("<ButtonPress-1>", on_press, add="+")
    widget.bind("<ButtonRelease-1>", on_release, add="+")
