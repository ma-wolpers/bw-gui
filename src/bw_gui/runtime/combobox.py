"""``widgets.Combobox``: a ``ttk.Combobox`` whose value the mouse wheel never changes.

The wheel policy itself lives in the scroll resolver (``scroll_resolver``, "Combobox"):
it removes Tk's ``TCombobox`` wheel binding once per interpreter and lets the wheel
scroll the enclosing ``ScrollableFrame``. This class only makes sure the resolver
exists as soon as a combobox does - also in a window without any scroll frame.
"""

from __future__ import annotations

from typing import Any

from tkinter import ttk

from .scroll_resolver import scroll_resolver_for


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
