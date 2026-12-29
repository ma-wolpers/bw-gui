"""``show_context_menu``: the menu a right click opens (``docs/CONTEXT_MENU_CONTRACT.md``).

The same popups as the menu bar's, opened at a point instead of below a button. A native
``tk.Menu`` would show Windows' own colours and font next to a themed program.
"""

from __future__ import annotations

from typing import Iterable
import tkinter as tk

from bw_gui.contracts.screen_geometry import Point, Rect
from bw_gui.contracts.subscription import Subscription
from bw_gui.theming._theme_listeners import ThemeChange, register_theme_listener

from ._menu_popups import MenuPopupStack
from .menu_types import MenuItem


class ContextMenu:
    """One opened context menu. It watches for clicks elsewhere only while it is open."""

    def __init__(self, widget: tk.Misc) -> None:
        """Prepare a menu for the window *widget* lies in; :meth:`open` shows it."""
        self._stack = MenuPopupStack(
            widget.winfo_toplevel(), theme_key=lambda: None, on_all_closed=self._on_closed, gives_focus_back=True
        )
        self._theme: Subscription | None = None

    @property
    def open_popups(self) -> tuple[tk.Toplevel, ...]:
        """The open popups from the outermost to the deepest level; empty once the menu is closed (a copy)."""
        return self._stack.popups

    def open(self, items: tuple[MenuItem, ...], at: Point) -> None:
        """Show *items* with a corner at the screen position *at*, on that monitor and never beyond its edge."""
        self._stack.open(Rect(at.x, at.y, at.x + 1, at.y + 1), items)
        self._stack.watch.start()
        self._theme = register_theme_listener(self._on_theme, owner=self, widget=self._stack.root)

    def close(self) -> None:
        """Close the menu without running anything; does nothing if it is closed already."""
        if self._stack.popups:
            self._stack.close_all()

    def _on_theme(self, _change: ThemeChange) -> None:
        """Colour the open popups for the new theme."""
        self._stack.refresh_theme()

    def _on_closed(self) -> None:
        """Leave no binding behind, however the menu was closed."""
        self._stack.watch.stop()
        if self._theme is not None:
            self._theme.remove()
            self._theme = None


def show_context_menu(widget: tk.Misc, items: Iterable[MenuItem], at: Point) -> ContextMenu | None:
    """Open a menu at a point of the screen, e.g. where the user pressed the right button.

    Any other open menu closes first. The menu closes before the chosen command runs, and
    the focus is back where it was by then; an exception from the command therefore meets a
    closed menu. Escape, a click elsewhere or leaving the window close it without a command.

    Args:
        widget: The widget the menu belongs to; its window is the menu's owner.
        items: The rows, as in the menu bar.
        at: Screen position, usually ``Point(event.x_root, event.y_root)``.

    Returns:
        The open menu, or ``None`` if *items* is empty (nothing opens then).

    Raises:
        ValueError: The mnemonics of *items* are not unique or not valid (see ``MenuItem``).
    """
    rows = tuple(items)
    if not rows:
        return None
    menu = ContextMenu(widget)
    menu.open(rows, at)
    return menu
