"""``CountBox``: a tick that may be set several times (``docs/TOGGLE_CONTRACT.md``, "Counting").

Where a ``Checkbox`` says "this item is ticked", a CountBox says "this happened *n*
times": a deduction per mistake, a bonus per correct item. It looks like a checkbox
(same box, same colours, same states) and shows the count as a number on the
filled box; 0 is the empty box.

* **Click** (or ``invoke()``) counts +1; after ``maximum`` it wraps to 0.
  **Shift+click** counts -1 (from 0 to ``maximum``). Ctrl and Alt do not change a
  click: a CountBox has no group action (R9 is Checkbox only).
* The callback ``on_change`` receives the **requested** count. Like the toggles,
  the widget sets ``variable`` optimistically first, never fires on a programmatic
  ``variable.set``, does nothing while its own callback runs (re-entrancy), and rolls
  ``variable`` back when the callback raises; the exception goes to Tk's
  ``report_callback_exception``, for a click and for ``invoke()`` alike.
* **Disabled**: ``state(["disabled"])`` greys box, number and caption and ignores
  clicks and ``invoke()``; ``instate(["disabled"])`` asks for it.

Mechanism: a transparent ``Frame`` holding two labels of ``bw_gui.runtime.widgets``
(they sit on the background of their surface). The number label shows the box
through an image spec generated from the toggle state table (``image_spec``), with
the count as text centred on it (``compound="center"``); ttk's ``selected`` (count >
0), ``active`` (hover) and ``disabled`` states choose the image and the text colour.
GRENZE: not focusable and no own key - an app offers keys itself (Korrektor: digit
keys call ``invoke()``). GRENZE: no menu surface.
"""

from __future__ import annotations

import sys
import tkinter as tk
from typing import Callable

from bw_gui.contracts.key_modifiers import UNKNOWN_MODIFIERS, modifiers_from_event
from bw_gui.runtime import widgets
from bw_gui.theming._toggle_styles import COUNT_CAPTION_STYLE, COUNT_STYLE, image_spec

CountCallback = Callable[[int], None]


class CountBox(widgets.Frame):
    """A box that counts 0..``maximum`` per click (see the module docstring).

    Example::

        mistakes = ui.IntVar(value=0)
        CountBox(panel, text="Je falsch nummeriertes Kästchen (−0,5 P)", variable=mistakes,
                 maximum=6, on_change=lambda count: save_mistakes(count))
    """

    def __init__(
        self,
        parent: tk.Misc,
        *,
        text: str,
        variable: tk.IntVar,
        maximum: int,
        on_change: CountCallback | None = None,
        **options,
    ) -> None:
        """Create a count box.

        Args:
            parent:    Parent widget.
            text:      Non-empty caption (part of the click target).
            variable:  ``IntVar`` holding the count (UI state; the consumer keeps
                       the domain state and may write it back at any time).
            maximum:   Highest count (>= 1); one more click wraps to 0.
            on_change: Optional; receives the requested count on user interaction
                       and applies it. Raise to reject: the widget rolls back.
            **options: Further ``ttk.Frame`` layout options.

        Raises:
            TypeError:  *variable* is not an ``IntVar`` or *maximum* is not an int.
            ValueError: Empty *text* or *maximum* below 1.
        """
        if not isinstance(variable, tk.IntVar):
            raise TypeError(f"CountBox needs a tkinter.IntVar, got {type(variable).__name__}")
        if isinstance(maximum, bool) or not isinstance(maximum, int):
            raise TypeError(f"CountBox needs an int maximum, got {type(maximum).__name__}")
        if maximum < 1:
            raise ValueError(f"CountBox needs a maximum of at least 1, got {maximum}")
        if not str(text).strip():
            raise ValueError("CountBox needs a non-empty text label")
        super().__init__(parent, **options)
        self.label = str(text)
        self._variable = variable
        self._maximum = maximum
        self._on_change = on_change
        self._in_callback = False
        self._pressed = False
        self._number = widgets.Label(self, style=COUNT_STYLE, image=image_spec(self, "countbox"), compound="center")
        self._caption = widgets.Label(self, style=COUNT_CAPTION_STYLE, text=self.label)
        self._number.pack(side="left")
        self._caption.pack(side="left")
        for part in (self, self._number, self._caption):
            part.bind("<ButtonPress-1>", self._on_press, add="+")
            part.bind("<ButtonRelease-1>", self._on_release, add="+")
            part.bind("<Enter>", lambda _event: self._number.state(["active"]), add="+")
            part.bind("<Leave>", lambda _event: self._number.state(["!active"]), add="+")
        self._trace_id: str | None = variable.trace_add("write", lambda *_args: self._render())
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._render()

    # -- public API ------------------------------------------------------------------

    @property
    def maximum(self) -> int:
        """Highest count; the click after it wraps to 0."""
        return self._maximum

    def count(self) -> int:
        """The current count from ``variable``, clamped to ``0..maximum`` (an unreadable value is 0)."""
        try:
            value = int(self._variable.get())
        except (tk.TclError, ValueError):
            value = 0
        return min(max(value, 0), self._maximum)

    def invoke(self, step: int = 1) -> None:
        """Count by *step* as a user interaction would (wrapping within ``0..maximum``).

        Sequence: ignored while disabled or while the own callback runs; else
        ``variable.set(requested)`` (optimistic), then ``on_change(requested)``. If
        the callback raises, ``variable`` goes back to the previous count and the
        exception is reported through ``report_callback_exception`` (not raised).

        Args:
            step: +1 (click, digit key) or -1 (Shift+click); any int is allowed.
        """
        if self.instate(["disabled"]) or self._in_callback:
            return
        previous = self.count()
        requested = (previous + step) % (self._maximum + 1)
        self._variable.set(requested)
        if self._on_change is None:
            return
        self._in_callback = True
        try:
            self._on_change(requested)
        except Exception:
            self._variable.set(previous)
            self._root().report_callback_exception(*sys.exc_info())
        finally:
            self._in_callback = False

    def state(self, statespec=None):
        """``ttk`` ``state`` for the whole box: the number and the caption follow (``disabled`` greys both)."""
        result = super().state(statespec)
        if statespec is not None:
            self._number.state(statespec)
            self._caption.state(statespec)
            self._render()
        return result

    # -- internals -------------------------------------------------------------------

    def _render(self) -> None:
        """Show the count: the number on the filled box (ttk ``selected``), nothing on the empty box."""
        if not self.winfo_exists():
            return
        count = self.count()
        self._number.configure(text=str(count) if count else "")
        self._number.state(["selected" if count else "!selected"])

    def _on_press(self, _event: tk.Event) -> None:
        """Remember a press on the box; the count changes on release over it (like a button)."""
        self._pressed = not self.instate(["disabled"])

    def _on_release(self, event: tk.Event) -> str:
        """Count on release over the box: Shift = -1, otherwise +1 (Ctrl/Alt ignored)."""
        pressed, self._pressed = self._pressed, False
        if pressed and self._contains(event):
            modifiers = modifiers_from_event(event)
            backwards = modifiers is not UNKNOWN_MODIFIERS and modifiers.shift
            self.invoke(-1 if backwards else 1)
        return "break"

    def _contains(self, event: tk.Event) -> bool:
        """True if the pointer of *event* (relative to the part it arrived at) is over the whole box."""
        x = event.widget.winfo_rootx() + event.x - self.winfo_rootx()
        y = event.widget.winfo_rooty() + event.y - self.winfo_rooty()
        return 0 <= x < self.winfo_width() and 0 <= y < self.winfo_height()

    def _on_destroy(self, event: tk.Event) -> None:
        """Remove the trace from the consumer variable when this widget dies."""
        if event.widget is self and self._trace_id is not None:
            self._variable.trace_remove("write", self._trace_id)
            self._trace_id = None
