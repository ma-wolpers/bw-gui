"""A row of segmented toggle buttons - exactly one is active (``SegmentedButtons``).

The bw-gui building block for "pick one of a few views" in a toolbar: a view
mode, a panel layout, a row of tabs. Each option is a small button in the
``Segmented.TButton`` style; the selected one uses ``SegmentedActive.TButton``
(full accent, bold - ``bw_gui.theming``). An option may show a drawn icon instead
of its label (``SegmentOption.icon``, ``docs/ICON_CONTRACT.md``); its tooltip then
names it. Never use font glyphs as labels: many are missing from Segoe UI and
show up tiny.

Contract (``docs/TOGGLE_CONTRACT.md``, immediate effect like a ``Switch``):

* ``selected`` is read-only; ``set_selected(key)`` changes it programmatically
  **without** calling ``on_select``.
* ``on_select(key)`` runs only on a click (or ``select(key)``) on an option that
  is not selected yet. If it raises, the previous selection is shown again and
  the exception is re-raised (Tk's ``report_callback_exception``).
* ``set_options`` replaces the buttons (e.g. tabs that come and go); a selection
  that is no longer offered becomes ``None``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import NamedTuple

from bw_gui.runtime import widgets
from bw_gui.theming._icons import refresh_button_icon, set_button_icon

from .hover_tooltip import HoverTooltip

__all__ = ["SegmentedButtons", "SegmentOption"]

class SegmentOption(NamedTuple):
    """One option; a plain ``(key, label, tooltip)`` tuple is accepted as well.

    Attributes:
        key:     Unique key reported to ``on_select``.
        label:   Button text (the button's name when an icon is shown).
        tooltip: Hover text (``None`` = none); name the option when it shows an icon.
        icon:    Drawn icon (``bw_gui.theming.ICON_NAMES``) shown instead of the label.
    """

    key: str
    label: str
    tooltip: str | None = None
    icon: str | None = None

STYLE = "Segmented.TButton"
ACTIVE_STYLE = "SegmentedActive.TButton"


class SegmentedButtons(widgets.Frame):
    """Buttons side by side, one of them active.

    Example::

        layout = SegmentedButtons(toolbar, options=[SegmentOption("stack", "Untereinander", "Module untereinander", "layout_stack"),
                                                    SegmentOption("columns", "Nebeneinander", "Module nebeneinander", "layout_columns")],
                                  selected="stack", on_select=apply_layout)
        layout.pack(side="right")
    """

    def __init__(
        self,
        parent,
        *,
        options: Sequence[SegmentOption],
        selected: str | None = None,
        on_select: Callable[[str], object] | None = None,
        button_width: int | None = None,
        gap: int = 4,
        **frame_kwargs,
    ) -> None:
        """Create the row.

        Args:
            parent:         Parent widget.
            options:        ``SegmentOption`` (or ``(key, label, tooltip)``) in display order; keys must be unique.
            selected:       Initially active key (``None`` = none active).
            on_select:      Receives the clicked key; raise to reject (selection rolled back).
            button_width:   Fixed width in characters (``None`` = fit the label).
            gap:            Space in pixels between two buttons.
            **frame_kwargs: Further ``ttk.Frame`` options (``style``, ``padding``...).
        """
        super().__init__(parent, **frame_kwargs)
        self._on_select = on_select
        self._button_width = button_width
        self._gap = gap
        self._buttons: dict[str, widgets.Button] = {}
        self._tooltips: list[HoverTooltip] = []
        self._selected: str | None = None
        self.set_options(options, selected=selected)

    @property
    def selected(self) -> str | None:
        """The active key (read-only; ``set_selected`` changes it)."""
        return self._selected

    @property
    def keys(self) -> tuple[str, ...]:
        """The offered keys in display order."""
        return tuple(self._buttons)

    def button(self, key: str) -> widgets.Button:
        """The button of ``key`` (for tests and focus handling)."""
        return self._buttons[key]

    def set_options(self, options: Sequence[SegmentOption], *, selected: str | None = None) -> None:
        """Replace all buttons; ``selected`` (or the current one, if still offered) stays active."""
        options = [SegmentOption(*option) for option in options]
        keys = [option.key for option in options]
        if len(set(keys)) != len(keys):
            raise ValueError(f"duplicate segment keys: {keys}")
        for button in self._buttons.values():
            button.destroy()
        self._buttons.clear()
        self._tooltips.clear()
        for position, (key, label, tooltip, icon) in enumerate(options):
            button = widgets.Button(self, text=label, style=STYLE, command=lambda key=key: self.select(key), takefocus=False)
            if self._button_width is not None:
                button.configure(width=self._button_width)
            if icon is not None:
                set_button_icon(button, icon)
            button.pack(side="left", padx=(0 if position == 0 else self._gap, 0))
            if tooltip:
                self._tooltips.append(HoverTooltip(button, tooltip))
            self._buttons[key] = button
        wanted = selected if selected is not None else self._selected
        self.set_selected(wanted if wanted in self._buttons else None)

    def set_selected(self, key: str | None) -> None:
        """Make ``key`` the active option - **without** calling ``on_select``.

        Raises:
            KeyError: for a key that is not offered.
        """
        if key is not None and key not in self._buttons:
            raise KeyError(key)
        self._selected = key
        for option, button in self._buttons.items():
            button.configure(style=ACTIVE_STYLE if option == key else STYLE)
            refresh_button_icon(button)  # the icon takes the colour of the new style's text

    def select(self, key: str) -> None:
        """Activate ``key`` like a click: calls ``on_select`` (no-op if already active); rolls back if it raises."""
        if key == self._selected:
            return
        previous = self._selected
        self.set_selected(key)
        if self._on_select is None:
            return
        try:
            self._on_select(key)
        except BaseException:
            self.set_selected(previous if previous in self._buttons else None)
            raise
