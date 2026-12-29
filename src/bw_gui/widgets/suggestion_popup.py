"""``SuggestionPopup``: a list of suggestions beside a text field (``docs/SUGGESTION_POPUP_CONTRACT.md``).

The keyboard focus stays in the text field the whole time, so the user goes on typing. The
list therefore binds no keys: the program's own key table calls ``move``, ``accept`` and
``hide``. What to suggest, in which order, and what accepting inserts is the program's business.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from bw_gui.contracts.events import EventResult
from bw_gui.contracts.pointer import ClickEvent, WheelEvent
from bw_gui.contracts.screen_geometry import Rect, Side
from bw_gui.contracts.subscription import Subscription
from bw_gui.contracts.widget_events import HoverEvent
from bw_gui.runtime import widgets
from bw_gui.runtime.overlay_stack import OverlayCategory, register_overlay
from bw_gui.runtime.platform import refuse_activation
from bw_gui.runtime.pointer import bind_click, bind_wheel
from bw_gui.runtime.pointer_hover import bind_hover
from bw_gui.runtime.screen_placement import new_overlay_window, place_overlay_now
from bw_gui.runtime.selection import listbox_selection
from bw_gui.theming._theme_listeners import register_theme_listener
from bw_gui.theming._theme_manager import get_theme
from bw_gui.theming._widget_utils import theme_listbox

MAX_ROWS = 8
"""So many suggestions are shown at once; the list scrolls to the others."""
_ROWS_PER_NOTCH = 3
_CARET_GAP_PX = 2
_DETAIL_WIDTH_PX = 280

SuggestionWidth = Literal["compact", "normal", "wide"]
_WIDTHS: dict[SuggestionWidth, tuple[int, int]] = {"compact": (32, 72), "normal": (40, 90), "wide": (46, 110)}
"""Fewest and most characters of the list; between them it follows the longest label."""


@dataclass(frozen=True)
class Suggestion:
    """One row: its label, what it stands for and, if there is more to say, an explanation beside the list."""

    label: str
    value: Any = None
    detail_title: str = ""
    detail_text: str = ""


def caret_rect(text: tk.Text) -> Rect | None:
    """Where the caret of a text field is on the screen; ``None`` if it is scrolled out of view."""
    box = text.bbox("insert")
    if box is None:
        return None
    x, y = int(text.winfo_rootx()) + box[0], int(text.winfo_rooty()) + box[1]
    return Rect(x, y, x + max(1, box[2]), y + box[3])


class SuggestionPopup:
    """Suggestions in a small window at the caret; created at the first ``show``, then only hidden and shown again."""

    def __init__(
        self, owner: tk.Misc, on_accept: Callable[[Suggestion], object], *, preselect: bool = True, click_accepts: bool = False
    ) -> None:
        """Prepare the list; nothing is created yet.

        Args:
            owner: Any widget of the window the text field lies in; the list belongs to that window.
            on_accept: Gets the picked suggestion exactly once, after the list has closed. It may
                call :meth:`show` again. An exception from it goes to the caller.
            preselect: ``True`` marks the first row at once, so accepting needs no arrow key.
                ``False`` marks none until the user picks one: for fields where Enter must stay
                a new line.
            click_accepts: ``True``: one click takes a suggestion. ``False``: a click marks it, so its
                explanation can be read, and a double click takes it.
        """
        self._owner = owner
        self._on_accept = on_accept
        self._preselect = preselect
        self._click_accepts = click_accepts
        self._items: tuple[Suggestion, ...] = ()
        self._near: Rect | None = None
        self._resting_pointer: tuple[int, int] | None = None
        self._overlay: Subscription | None = None
        self._popup: tk.Toplevel | None = None
        self._list: tk.Listbox
        self._detail: tk.Frame
        self._detail_title: Any
        self._detail_text: Any

    # -- what is shown ---------------------------------------------------------------

    @property
    def visible(self) -> bool:
        """Whether the list is open. The only answer to that question; there are suggestions only while it is."""
        return bool(self._items)

    @property
    def items(self) -> tuple[Suggestion, ...]:
        """The suggestions shown, from the top; empty while the list is closed."""
        return self._items

    @property
    def selected(self) -> Suggestion | None:
        """The marked suggestion."""
        index = self._selected_index()
        return None if index is None else self._items[index]

    def show(self, items: Iterable[Suggestion], near: Rect, *, width: SuggestionWidth = "wide") -> None:
        """Show these suggestions instead of any shown before; without any the list closes.

        Args:
            items: The suggestions in the order the user sees them.
            near: What to open at, usually ``caret_rect(text)``: below it, or above if there is no room.
            width: How wide the list may get.
        """
        shown = tuple(items)
        if not shown:
            self.hide()
            return
        popup = self._popup if self._popup is not None else self._build()
        self._items, self._near = shown, near
        self._resting_pointer = popup.winfo_pointerxy()
        least, most = _WIDTHS[width]
        longest = max(len(item.label) for item in shown)
        self._list.configure(width=min(most, max(least, longest + 2)), height=min(MAX_ROWS, len(shown)))
        self._list.delete(0, "end")
        self._list.insert("end", *(item.label for item in shown))
        self._mark(0 if self._preselect else None)
        if self._overlay is None:
            self._overlay = register_overlay(popup, OverlayCategory.MENU, toplevel=popup, close=self.hide)

    def hide(self) -> None:
        """Close the list and forget its suggestions; does nothing if it is closed."""
        self._items = ()
        if self._overlay is not None:
            self._overlay.remove()
            self._overlay = None
        if self._popup is not None:
            self._popup.withdraw()

    # -- commands for the program's keys -----------------------------------------------

    def move(self, step: int) -> bool:
        """Mark the row *step* further down (negative: up); the ends stop.

        Returns:
            ``True`` if the key was meant for the list. ``False`` if it is closed, or if no row
            is marked and the step goes up: the caret then moves as usual. Without
            ``preselect``, going up from the first row takes the mark off again.
        """
        if not self.visible or step == 0:
            return False
        current = self._selected_index()
        if current is None:
            if step < 0:
                return False
            self._mark(min(step, len(self._items)) - 1)
        elif current + step < 0 and not self._preselect:
            self._mark(None)
        else:
            self._mark(min(max(0, current + step), len(self._items) - 1))
        return True

    def accept(self) -> bool:
        """Close the list and report the marked suggestion; ``False`` (and nothing happens) if none is marked."""
        chosen = self.selected
        if chosen is None:
            return False
        self.hide()
        self._on_accept(chosen)
        return True

    # -- mouse ---------------------------------------------------------------------------

    def _on_press(self, event: ClickEvent) -> EventResult:
        """Mark the pressed row, and take it if one click is enough here."""
        self._mark(self._list.nearest(event.y))
        if self._click_accepts:
            self.accept()
        return EventResult.HANDLED

    def _on_second_press(self, event: ClickEvent) -> EventResult:
        """A double click takes the suggestion."""
        self._mark(self._list.nearest(event.y))
        self.accept()
        return EventResult.HANDLED

    def _on_motion(self, event: HoverEvent) -> None:
        """Mark the row under the pointer, as in a menu.

        Not while the pointer only rests where the list opened: Enter would then take a
        suggestion the user never pointed at.
        """
        if (event.x_root, event.y_root) == self._resting_pointer:
            return
        self._resting_pointer = None
        index = self._list.nearest(event.y)
        if self.visible and index >= 0 and index != self._selected_index():
            self._mark(index)

    def _on_wheel(self, event: WheelEvent) -> EventResult:
        """Scroll the list; the marked row stays."""
        self._list.yview_scroll(event.whole_steps * _ROWS_PER_NOTCH, "units")
        return EventResult.HANDLED

    # -- drawing ----------------------------------------------------------------------------

    def _selected_index(self) -> int | None:
        """Row of the marked suggestion."""
        selection = self._list.curselection() if self.visible else ()
        return int(selection[0]) if selection else None

    def _mark(self, index: int | None) -> None:
        """Mark one row or none, show what belongs to it and fit the window to it."""
        listbox_selection.set(self._list, () if index is None else (index,))
        self._list.see(index or 0)
        if index is not None:
            self._list.activate(index)
        self._show_detail()

    def _show_detail(self) -> None:
        """Show the explanation of the marked row; without one there is no empty column."""
        item = self.selected
        if item is None or not (item.detail_title or item.detail_text):
            self._detail.pack_forget()
        else:
            self._detail_title.configure(text=item.detail_title)
            self._detail_text.configure(text=item.detail_text)
            self._detail.pack(side="left", fill="y", padx=8, pady=4)
        assert self._popup is not None and self._near is not None
        place_overlay_now(
            self._popup, anchor=self._near, placement=(Side.BELOW, Side.ABOVE), tk_context=self._owner, gap=_CARET_GAP_PX, margin=0
        )

    def _build(self) -> tk.Toplevel:
        """Create the window once: the list, and beside it the column for the explanation."""
        window = self._owner.winfo_toplevel()
        popup = self._popup = new_overlay_window(window)
        popup.transient(window)
        popup.bind("<Destroy>", self._on_destroy, add="+")
        refuse_activation(popup)

        content = self._content = tk.Frame(popup, bd=0, highlightthickness=0)
        content.pack(fill="both", expand=True, padx=1, pady=1)
        # exportselection: the marked row must not take the selection away from the text field.
        self._list = tk.Listbox(content, activestyle="none", exportselection=False, takefocus=0, bd=0, relief="flat")
        self._list.pack(side="left", fill="both", expand=True)
        # Without Tk's own listbox behaviour: a press would give the list the focus, a drag mark rows past us.
        self._list.bindtags(tuple(tag for tag in self._list.bindtags() if tag != "Listbox"))
        bind_click(self._list, self._on_press)
        bind_click(self._list, self._on_second_press, count=2)
        bind_hover(self._list, on_motion=self._on_motion)
        bind_wheel(self._list, self._on_wheel)

        self._detail = tk.Frame(content, bd=0, highlightthickness=0)
        self._detail_title = widgets.Label(
            self._detail, style="Muted.TLabel", font=("TkDefaultFont", 9, "bold"), justify="left", anchor="nw"
        )
        self._detail_text = widgets.Label(
            self._detail, style="Muted.TLabel", wraplength=_DETAIL_WIDTH_PX, justify="left", anchor="nw"
        )
        self._detail_title.pack(side="top", fill="x", anchor="nw")
        self._detail_text.pack(side="top", fill="x", anchor="nw", pady=(2, 0))

        self._apply_theme()
        register_theme_listener(self._apply_theme, owner=self, widget=popup)
        return popup

    def _apply_theme(self, _change: object = None) -> None:
        """Colour the window for the current theme, also while it is hidden."""
        theme = get_theme()
        assert self._popup is not None
        self._popup.configure(background=theme["border"])
        self._content.configure(background=theme["bg_surface"])
        self._detail.configure(background=theme["bg_surface"])
        theme_listbox(self._list)
        self._list.configure(highlightthickness=0)

    def _on_destroy(self, event: tk.Event) -> None:
        """The window went away with its owner: the list is closed, the next ``show`` builds a new one."""
        if event.widget is self._popup:
            self._items, self._overlay, self._popup = (), None, None
