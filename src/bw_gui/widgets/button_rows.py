"""``ButtonRows``: a short list of lines to click, each a button (ready texts, a history)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from bw_gui.runtime import widgets

from .hover_tooltip import HoverTooltip

__all__ = ["ButtonRow", "ButtonRows"]

_STYLES = {False: "Row.Tile.TButton", True: "Row.SelectedTile.TButton"}


@dataclass(frozen=True)
class ButtonRow:
    """One line.

    Attributes:
        label: What stands there.
        run: What a click does.
        tooltip: Shown while the pointer rests on the line, e.g. the whole text of a shortened label.
        marked: Highlighted, because it is the one in use.
    """

    label: str
    run: Callable[[], object]
    tooltip: str = ""
    marked: bool = False


class ButtonRows(widgets.Frame):
    """The lines below each other, all as wide as the frame. For a handful: it does not scroll.

    The buttons never take the focus, so the keys of the program keep working.
    """

    def __init__(self, parent: Any, *, empty: str = "", **frame_kwargs: Any) -> None:
        """Nothing is shown before :meth:`show`.

        Args:
            parent: Parent widget.
            empty: What stands there when there are no lines; without it nothing does.
            **frame_kwargs: Further ``ttk.Frame`` options.
        """
        super().__init__(parent, **frame_kwargs)
        self._empty = empty
        self._shown: list[tuple[str, str]] | None = None
        self.buttons: list[widgets.Button] = []

    def show(self, rows: Iterable[ButtonRow]) -> None:
        """Show these lines instead of the old ones.

        The buttons stay as long as the words do. So the program may call this from ``run``, and
        a list that is the same again does not flicker.
        """
        rows = list(rows)
        words = [(row.label, row.tooltip) for row in rows]
        if words != self._shown:
            self._shown = words
            self._build(rows)
        for button, row in zip(self.buttons, rows, strict=True):
            button.configure(command=row.run, style=_STYLES[row.marked])

    def _build(self, rows: list[ButtonRow]) -> None:
        """New buttons for other words."""
        for child in self.winfo_children():
            child.destroy()
        self.configure(height=1)  # an empty frame would keep the height of what was in it
        self.buttons = []
        for row in rows:
            button = widgets.Button(self, text=row.label, takefocus=False)
            button.pack(fill="x", pady=(0, 2))
            if row.tooltip:
                HoverTooltip(button, row.tooltip)
            self.buttons.append(button)
        if not rows and self._empty:
            widgets.Label(self, text=self._empty, style="Muted.TLabel").pack(anchor="w", padx=4, pady=2)
