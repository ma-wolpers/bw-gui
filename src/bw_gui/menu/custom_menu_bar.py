"""Themed custom menubar replacing the native Tk menubar.

``CustomMenuBar`` renders a horizontal strip of ``tk.Button`` widgets at the top of
the root window. Clicking a button opens a floating ``tk.Toplevel`` popup with the
section's items. Submenus open as nested popups to the right.

This replaces the native ``tk.Menu`` / ``root.config(menu=...)`` approach entirely, which
allows the menubar to be fully themed (colors, fonts, borders) using the same token
system as the rest of the application.

Any ``MenuItem`` may also carry a ``description`` — see ``MenuItem`` for the exact
contract. On hover it opens a non-interactive, submenu-positioned flyout that is a
popup level like every other.

Every popup with at least one navigable row is keyboard-operable once open: Up/Down
move the highlighted row (wrapping), Enter/Return activates it (opens a submenu or
runs its command), Right opens a highlighted submenu, and Left/Escape closes back to
the parent popup (or closes everything at the top level). The first row is
highlighted and the popup takes keyboard focus as soon as it opens, from a mouse
click or from keyboard activation alike.

Typical usage::

    from bw_gui.menu.custom_menu_bar import CustomMenuBar, MenuItem, MenuDefinition

    defs = (
        MenuDefinition("file", "Datei", "d", items_provider=my_file_items),
    )
    bar = CustomMenuBar(root, defs, theme_key="mono_day")
    bar.build()
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Iterable
import tkinter as tk

from bw_gui.contracts.events import EventResult
from bw_gui.contracts.key_spec import Mod
from bw_gui.contracts.subscription import Subscription
from bw_gui.runtime._key_channel import KeyDispatch
from bw_gui.runtime.key_router import ROLE_MENU_MNEMONIC, router_for
from bw_gui.theming._theme_manager import get_theme

from .menu_types import MenuDefinition, MenuItem  # noqa: F401 — re-exported for callers
from ._menu_mnemonics import check_unique_section_mnemonics, normalize_mnemonic
from ._menu_popups import MenuPopupStack


class CustomMenuBar:
    """Themed menu strip widget with popup stack management and mnemonic access.

    Low-level API — not exported from ``bw_gui`` top-level. Use ``BwBaseWindow`` instead.

    Renders as a ``tk.Frame`` strip packed at the top of the root window, containing
    one ``tk.Button`` per registered menu definition. Clicking a button opens a
    styled ``tk.Toplevel`` popup. Submenus open recursively as additional Toplevels.

    The popups themselves, their keyboard and closing them on a click elsewhere belong to
    the ``MenuPopupStack`` the bar owns; the bar adds strip, sections and Alt letters.

    Theme changes are applied via ``refresh_theme()`` which re-colors the strip,
    buttons, and any currently open popup frames without rebuilding the widget tree.

    Attributes:
        root: The root Tk widget that owns this menubar.
        definitions: Ordered tuple of ``MenuDefinition`` objects to render.
        theme_key: The currently active theme key.
        strip: The tk.Frame strip widget, or None before ``build()`` is called.
    """

    def __init__(self, root: tk.Misc, definitions: Iterable[MenuDefinition], *, theme_key: str):
        """Store configuration but do not create any widgets yet.

        Call ``build()`` after construction to create the strip and buttons.

        Args:
            root: The root or host Tk window to attach the strip to.
            definitions: Ordered menu definitions to render.
            theme_key: Initial theme key for colors and styling.
        """
        self.root = root
        self.definitions = tuple(definitions)
        check_unique_section_mnemonics(self.definitions)
        self.theme_key = theme_key
        self.strip: tk.Frame | None = None
        self._buttons: dict[str, tk.Button] = {}
        self._active_key: str | None = None
        self._popups = MenuPopupStack(
            root, theme_key=lambda: self.theme_key, area=lambda: self.strip, on_all_closed=self._on_all_closed
        )
        self._alt_letters: Subscription | None = None

    def set_definitions(self, definitions: Iterable[MenuDefinition]) -> None:
        """Replace the menu definitions and rebuild the strip if it already exists.

        Use this to update the menubar after the root window's sections change
        (e.g. after a plugin adds a new menu).

        Args:
            definitions: New ordered menu definitions.
        """
        self.definitions = tuple(definitions)
        check_unique_section_mnemonics(self.definitions)
        if self.strip is not None and self.strip.winfo_exists():
            self.build()

    def build(self) -> None:
        """Create or recreate the strip frame and all menu buttons.

        Destroys any existing strip before building. Inserts the strip before
        the first existing child of ``root`` so it always appears at the top.
        Binds the global click, Alt-key, and focus handlers on the first call.
        """
        self.destroy()
        theme = get_theme(self.theme_key)
        strip = tk.Frame(
            self.root,
            bg=theme["bg_surface"],
            highlightthickness=1,
            highlightbackground=theme["border"],
            bd=0,
        )
        children = [child for child in self.root.winfo_children() if child is not strip]
        if children:
            strip.pack(fill="x", side="top", before=children[0])
        else:
            strip.pack(fill="x", side="top")
        self.strip = strip

        for definition in self.definitions:
            underline_index = self._underline_index(definition.label, definition.alt)
            button = tk.Button(
                strip,
                text=definition.label,
                underline=underline_index,
                relief="flat",
                bd=0,
                padx=10,
                pady=5,
                bg=theme["bg_surface"],
                fg=theme["fg_primary"],
                activebackground=theme["accent_soft"],
                activeforeground=theme["fg_primary"],
                command=lambda d=definition: self.open_top_menu(d),
            )
            button.pack(side="left", padx=(0, 2))
            self._buttons[definition.key] = button

        self._bind_handlers()
        self._refresh_button_states()

    def refresh_theme(self, theme_key: str) -> None:
        """Apply a new theme to the strip, buttons, and any open popup frames.

        Does nothing if the strip has not been built or has been destroyed.

        Args:
            theme_key: The theme key to switch to.
        """
        self.theme_key = theme_key
        if self.strip is None or not self.strip.winfo_exists():
            return
        theme = get_theme(theme_key)
        self.strip.configure(bg=theme["bg_surface"], highlightbackground=theme["border"])
        self._refresh_button_states()
        self._popups.refresh_theme()

    def destroy(self) -> None:
        """Close all open popups and destroy the strip frame, resetting all state."""
        self._popups.watch.cancel()
        self.close_all_popups()
        if self.strip is not None and self.strip.winfo_exists():
            self.strip.destroy()
        self.strip = None
        self._buttons = {}

    @property
    def open_popups(self) -> tuple[tk.Toplevel, ...]:
        """The open popups from the outermost to the deepest level, flyouts included (a copy)."""
        return self._popups.popups

    def focus_watchdog_suspended(self) -> AbstractContextManager[None]:
        """Keep the popups open while the focus leaves the menu, e.g. for a test window.

        The check for "clicked elsewhere" is made up for when the block ends.
        """
        return self._popups.watch.suspended()

    def close_all_popups(self) -> None:
        """Close every open menu popup and clear the active key highlight."""
        self._popups.close_all()

    def _on_all_closed(self) -> None:
        """Take the highlight off the strip once no popup is open any more."""
        self._active_key = None
        self._refresh_button_states()

    def close_popups_from_level(self, level: int) -> None:
        """Close all popups from depth *level* on (0 = the one below a strip button)."""
        self._popups.close_from(level)

    def open_popup(self, anchor_widget: tk.Widget, items: tuple[MenuItem, ...], level: int, top_key: str) -> None:
        """Open *items* at *anchor_widget* and highlight the section they belong to.

        Args:
            anchor_widget: Level 0 opens below it, deeper levels to its right.
            items: The rows of the popup.
            level: Depth in the menu (0 = from a strip button); this and deeper levels close first.
            top_key: ``MenuDefinition.key`` of the section, for its strip button.
        """
        self._popups.open(anchor_widget, items, level)
        self._active_key = top_key
        self._refresh_button_states()

    def open_top_menu(self, definition: MenuDefinition) -> None:
        """Toggle the top-level popup for one strip button.

        If the same button's popup is already open, this closes it (toggle behavior).
        Otherwise, opens the popup below the button.

        Args:
            definition: The menu definition whose popup to open.
        """
        button = self._buttons.get(definition.key)
        if button is None or not button.winfo_exists():
            return

        if self._active_key == definition.key and self.open_popups:
            self.close_all_popups()
            return

        self.open_popup(button, tuple(definition.items_provider()), 0, definition.key)

    def _bind_handlers(self) -> None:
        """Watch for clicks elsewhere and take Alt letters (once, also across a rebuild)."""
        self._popups.watch.start()
        if self._alt_letters is None:
            self._alt_letters = router_for(self.root).register(ROLE_MENU_MNEMONIC, self._on_alt_keypress, owner=self)

    def _on_alt_keypress(self, dispatch: KeyDispatch) -> EventResult:
        """Open the section whose mnemonic matches an Alt+character press (router role).

        Matches the logical character of the key (``KeyIdentity.character``), never
        ``KeyEvent.text``, which is ``None`` for Alt+character. Case-insensitive like
        before; additional modifiers (Shift, Ctrl) are tolerated as with the former
        ``<Alt-KeyPress>`` binding.
        """
        identity = dispatch.identity
        modifiers = identity.modifiers
        if not isinstance(modifiers, frozenset) or Mod.ALT not in modifiers or not identity.character:
            return EventResult.NOT_HANDLED
        key = normalize_mnemonic(identity.character)
        for definition in self.definitions:
            if definition.alt and normalize_mnemonic(definition.alt) == key:
                return self._on_mnemonic(definition)
        return EventResult.NOT_HANDLED

    def _on_mnemonic(self, definition: MenuDefinition) -> EventResult:
        """Open the top menu for the matched definition; the key press is consumed."""
        self.open_top_menu(definition)
        return EventResult.HANDLED

    def _refresh_button_states(self) -> None:
        """Re-color all strip buttons to reflect which menu is currently open."""
        if self.strip is None or not self.strip.winfo_exists():
            return
        theme = get_theme(self.theme_key)
        for key, button in self._buttons.items():
            if not button.winfo_exists():
                continue
            active = key == self._active_key and bool(self.open_popups)
            button.configure(
                bg=theme["accent_soft"] if active else theme["bg_surface"],
                fg=theme["fg_primary"],
                activebackground=theme["accent_soft"],
                activeforeground=theme["fg_primary"],
            )

    @staticmethod
    def _underline_index(label: str, mnemonic: str) -> int:
        """Return the index of the mnemonic character in the label, or -1 if not found.

        Args:
            label: The button label text to search.
            mnemonic: Single character to find (case-insensitive).

        Returns:
            Zero-based index of the first occurrence, or -1.
        """
        if not label or not mnemonic:
            return -1
        lowered = label.lower()
        target = mnemonic.lower()
        return lowered.find(target)
