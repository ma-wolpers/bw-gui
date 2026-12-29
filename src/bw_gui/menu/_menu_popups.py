"""``MenuPopupStack``: the open popups of one menu, what their rows do and their keyboard.

Private to bw-gui. ``CustomMenuBar`` owns one, every ``ContextMenu`` another; the stack knows
neither strip nor buttons nor Alt letters, only the popups themselves. Closing on a click or
focus elsewhere is ``MenuFocusWatch``, which each stack owns in turn; what rows look like is
``_menu_rows``. At most one stack per interpreter has open popups (``_OpenMenu``).
"""

from __future__ import annotations

from typing import Callable
import tkinter as tk

from bw_gui.contracts.screen_geometry import Rect, Side, Size
from bw_gui.runtime._tk_identity import runtime_for
from bw_gui.runtime.screen_placement import new_overlay_window, place_overlay_now, widget_rect
from bw_gui.theming._theme_manager import get_theme

from ._menu_focus import MenuFocusWatch
from ._menu_mnemonics import collect_mnemonics
from ._menu_rows import build_rows, highlight_row, recolor_rows
from ._toggle_glyphs import menu_item_command
from .menu_types import MenuItem


def _is_description_slot_replaceable(popup_stack: list, target_level: int) -> bool:
    """Pure decision (no Tk needed): may a description flyout occupy ``target_level``?

    Yes if nothing is open there yet, or if what's open there is itself a
    previously shown description flyout (tagged ``_bw_menu_description_flyout``).
    No if a real, click-opened submenu occupies that level — hovering a sibling row
    must never tear down a submenu the user explicitly opened.
    """
    if len(popup_stack) <= target_level:
        return True
    return bool(getattr(popup_stack[target_level], "_bw_menu_description_flyout", False))


class _OpenMenu:
    """Which menu of the interpreter is open; opening another one closes it."""

    def __init__(self) -> None:
        """No menu has been opened yet."""
        self._stack: MenuPopupStack | None = None

    def take_over(self, stack: MenuPopupStack) -> None:
        """Make *stack* the open menu and close the one that was open, if it is another."""
        previous, self._stack = self._stack, stack
        if previous is not None and previous is not stack and previous.popups:
            previous.close_all()


class MenuPopupStack:
    """The popups of one menu: level 0, submenus and description flyouts, in opening order.

    The index in the stack is the level. Everything that moves the focus between popups runs
    with ``watch`` suspended, so the menu never takes its own steps for a click elsewhere.
    """

    def __init__(
        self,
        root: tk.Misc,
        *,
        theme_key: Callable[[], str | None],
        area: Callable[[], tk.Misc | None] = lambda: None,
        on_all_closed: Callable[[], None] = lambda: None,
        gives_focus_back: bool = False,
    ) -> None:
        """Create an empty stack; ``watch.start()`` begins to watch for clicks elsewhere.

        Args:
            root: The window the popups belong to.
            theme_key: Asked whenever something is coloured, so the owner's key stays the only one
                (``None`` = the program's current theme).
            area: A widget outside the popups that still counts as the menu (the bar's strip).
            on_all_closed: Called after :meth:`close_all`, also if nothing was open.
            gives_focus_back: The focus returns to the widget that had it, or stays where the
                user clicked. Otherwise it goes to *root*.

        BAUSTELLE(menue-fokus): the menu bar does not use ``gives_focus_back`` yet, so a click
        into a text field while a menu is open closes the menu but takes the focus away again.
        """
        self.root = root
        self._theme_key = theme_key
        self._area = area
        self._on_all_closed = on_all_closed
        self._gives_focus_back = gives_focus_back
        self._popups: list[tk.Toplevel] = []
        self.watch = MenuFocusWatch(
            root, is_open=lambda: bool(self._popups), contains=self.contains, close=self.close_all
        )

    @property
    def popups(self) -> tuple[tk.Toplevel, ...]:
        """The open popups from the outermost to the deepest level (a copy)."""
        return tuple(self._popups)

    def contains(self, widget: tk.Misc | None) -> bool:
        """Return whether *widget* lies in an open popup or in the owner's ``area``.

        Walks the widget hierarchy upwards; ``None`` and unknown widgets are outside.
        """
        if widget is None:
            return False
        area = self._area()
        roots = [area] if area is not None and area.winfo_exists() else []
        roots.extend(popup for popup in self._popups if popup.winfo_exists())
        current = widget
        while current is not None:
            if any(current == root for root in roots):
                return True
            parent_name = current.winfo_parent()
            if not parent_name:
                break
            try:
                current = current._nametowidget(parent_name)
            except Exception:
                break
        return False

    def close_all(self) -> None:
        """Close every popup and tell the owner."""
        self.close_from(0)
        self._on_all_closed()

    def close_from(self, level: int) -> None:
        """Close all submenus deeper than ``level``.

        Level 0 means the top-level popup from a strip button. Level 1 is the
        first submenu, and so on. Closing level N destroys levels N, N+1, ...

        If anything will actually be destroyed, keyboard focus is reclaimed
        for ``root`` (or its owner, see ``_focus_home``) *first*: whichever popup here currently holds keyboard
        focus (see ``open``'s ``focus_set()``) is destroyed below, and
        destroying a Toplevel that still holds keyboard focus is unsafe on
        Windows -- it can leave the *whole application's* keyboard input
        stuck (no editor cursor, no typing anywhere) until the user switches
        window focus away and back. This single chokepoint covers every
        caller (mouse-click submenu replacement, `_on_menu_back_key`,
        `close_all`, a hovered description flyout replacing a sibling)
        without each needing to reason about it separately. A caller that
        wants focus to land somewhere more specific afterward (the parent
        popup on Left/Escape, a freshly built popup at the end of
        `open`) sets that itself right after calling this.

        Args:
            level: The popup depth to close from (inclusive). Popups below this
                level are preserved.
        """
        stack = list(self._popups)
        if len(stack) > level:
            try:
                self._focus_home(level).focus_set()
            except tk.TclError:
                pass
        while len(stack) > level:
            popup = stack.pop()
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except tk.TclError:
                pass
        self._popups = stack

    def _focus_home(self, level: int) -> tk.Misc:
        """The widget that gets the focus when the popups from *level* on close.

        Between two levels always ``root``: the menu goes on, and a text field that got the
        focus for a moment would take it for the user coming back. When the whole menu closes
        and ``gives_focus_back`` is set, a widget outside the menu that has the focus keeps it
        (the user clicked there), else the last one of the window gets it back.
        """
        if level > 0 or not self._gives_focus_back:
            return self.root
        try:
            focused = self.root.focus_displayof()
        except KeyError:  # tkinter does not know the widget, e.g. the list of a combobox
            focused = None
        if focused is not None and not self.contains(focused):
            return focused
        return self.root.focus_lastfor() or self.root

    def refresh_theme(self) -> None:
        """Re-color all open popup frames without closing or rebuilding them."""
        theme = get_theme(self._theme_key())
        for popup in list(self._popups):
            try:
                if not popup.winfo_exists():
                    continue
                popup.configure(bg=theme["border"])
                body = getattr(popup, "_bw_menu_body", None)
                if body is not None and body.winfo_exists():
                    recolor_rows(body, theme)
            except tk.TclError:
                continue

    def open(
        self,
        anchor: tk.Widget | Rect,
        items: tuple[MenuItem, ...],
        level: int = 0,
        *,
        description_flyout: bool = False,
    ) -> None:
        """Render one popup level as a styled Toplevel window.

        Positions level-0 popups below ``anchor`` (the strip button, or a place on the screen).
        Positions level-1+ popups to the right of their anchor row.
        Closes any deeper levels before opening this one. The popup stays hidden
        until it sits at its final position (``new_overlay_window`` /
        ``place_overlay_now``), so it never flashes in the top-left screen corner.

        Every real popup gets keyboard navigation (Up/Down/Enter/Right/Left/Escape)
        and keyboard focus, even one whose rows are all disabled (e.g. a single
        hint row): the click-away watchdog treats focus outside the menu as "user
        clicked elsewhere", so a popup without focus would close right after
        opening. Only a description flyout (``description_flyout=True``, see
        ``_show_item_description``) is non-interactive and never takes focus.

        Runs with ``watch`` suspended (``MenuFocusWatch.suspended``): closing a
        previous popup here to make room, then focusing the new one, is exactly
        the kind of internal focus juggling the click-away watchdog must not
        mistake for the user clicking elsewhere.

        Args:
            anchor: Widget or screen rectangle to anchor the popup position to.
            items: The items to render in this popup.
            level: Depth in the popup stack (0 = top-level; closes another open menu).
            description_flyout: True only for the hover description flyout; tags
                the popup (``_bw_menu_description_flyout``) and keeps it focus-free.
        """
        with self.watch.suspended():
            self._open(anchor, items, level, description_flyout)

    def _open(
        self,
        anchor: tk.Widget | Rect,
        items: tuple[MenuItem, ...],
        level: int,
        description_flyout: bool,
    ) -> None:
        """The actual body of :meth:`open`, run while ``watch`` is suspended."""
        # Validates the whole subtree (duplicates, invalid letters) before anything opens or closes.
        mnemonics = collect_mnemonics(items)
        if level == 0:
            runtime_for(self.root).part("open_menu", lambda _runtime: _OpenMenu()).take_over(self)
        self.close_from(level)

        theme = get_theme(self._theme_key())
        popup = new_overlay_window(self.root)
        setattr(popup, "_bw_menu_popup", True)
        setattr(popup, "_bw_menu_description_flyout", description_flyout)
        from bw_gui.runtime.overlay_stack import OverlayCategory, register_overlay

        register_overlay(popup, OverlayCategory.MENU, toplevel=popup, close=lambda: self._close_on_escape(popup))
        popup.transient(self.root)
        popup.configure(bg=theme["border"], bd=1, highlightthickness=0)

        # Rows live in a ScrollableFrame so a popup taller than the work area can be
        # capped and scrolled (screen-placement contract, max_size_policy below)
        # instead of running off the monitor. The canvas is sized to the body.
        from bw_gui.widgets.scrollable_frame import ScrollableFrame  # local: avoids a circular import

        scroll_host = ScrollableFrame(popup, style="Surface.TFrame")
        scroll_host.pack(fill="both", expand=True, padx=1, pady=1)
        body = tk.Frame(scroll_host.content, bg=theme["bg_surface"], bd=0, highlightthickness=0)
        body.pack(fill="both", expand=True)
        setattr(popup, "_bw_menu_body", body)
        setattr(popup, "_bw_menu_scroll_host", scroll_host)

        navigable_rows = build_rows(body, items, theme)
        for index, (row, item) in enumerate(navigable_rows):
            self._bind_row(popup, row, item, index, level)

        setattr(popup, "_bw_menu_mnemonics", mnemonics)
        setattr(popup, "_bw_menu_navigable_rows", navigable_rows)
        setattr(popup, "_bw_menu_active_index", -1)
        setattr(popup, "_bw_menu_level", level)

        self._place_menu_popup(popup, anchor, level)

        # `popup` must already be in the stack at its correct index before
        # `_set_keyboard_active_index` runs below: highlighting row 0 may itself
        # trigger a description flyout (`_show_item_description`), which opens a
        # *nested* popup one level deeper via a re-entrant `open` call. That
        # nested call relies on `_popups[level]` already being this popup --
        # appending afterwards would let the deeper flyout land before it in the
        # stack, breaking the level == stack-index invariant every other method here
        # (`close_from`, `contains`, ...) relies on.
        self._popups.append(popup)

        if not description_flyout:
            self._bind_popup_navigation(popup)
            popup.focus_set()
            self._set_keyboard_active_index(popup, 0)  # no-op without navigable rows

    def _bind_row(self, popup: tk.Toplevel, row: tk.Widget, item: MenuItem, index: int, level: int) -> None:
        """Let the mouse highlight, explain and run one pickable row of *popup*."""
        theme = get_theme(self._theme_key())

        def _hover_on(_event) -> None:
            highlight_row(row, theme, True)
            setattr(popup, "_bw_menu_active_index", index)

        row.bind("<Enter>", _hover_on)
        row.bind("<Leave>", lambda _event: highlight_row(row, theme, False))
        if item.description:
            row.bind("<Enter>", lambda _event: self._show_item_description(row, item.description, level), add="+")
        if item.type == "submenu":
            row.bind("<Button-1>", lambda _event: self.open(row, item.items, level + 1))
        else:
            command = menu_item_command(item)
            row.bind("<Button-1>", lambda _event: self._execute_menu_command(command))

    def _bind_popup_navigation(self, popup: tk.Toplevel) -> None:
        """Bind the popup's keyboard navigation through a window binder on the popup.

        The keys tolerate additionally held modifiers, as the former Tk bindings
        (``<Down>`` etc. match regardless of extra modifiers) did. The handlers return
        ``None`` (not handled), so propagation is unchanged.
        """
        from bw_gui.contracts.key_spec import Key, KeySpec, Mod
        from bw_gui.runtime.shortcuts import WindowShortcutBinder

        tolerate = (Mod.CTRL, Mod.ALT, Mod.SHIFT)
        binder = WindowShortcutBinder(popup)
        bindings = (
            ("down", Key.DOWN, lambda _e: self._move_keyboard_active_row(popup, 1)),
            ("up", Key.UP, lambda _e: self._move_keyboard_active_row(popup, -1)),
            ("enter", Key.ENTER, lambda _e: self._activate_keyboard_active_row(popup)),
            ("right", Key.RIGHT, lambda _e: self._on_menu_right_key(popup)),
            ("left", Key.LEFT, lambda _e: self._on_menu_back_key(popup)),
            ("escape", Key.ESCAPE, lambda _e: self._on_menu_back_key(popup)),
        )
        for name, key, handler in bindings:
            binder.bind(
                KeySpec(key, (), tolerate),
                handler,
                binding_id=f"menu.popup.{name}",
                intent=f"menu.popup.{name}",
                allow_when_text_input=True,
            )
        for letter, item in getattr(popup, "_bw_menu_mnemonics", {}).items():
            self._bind_popup_mnemonic(binder, letter, item)

    def _bind_popup_mnemonic(self, binder, letter: str, item: MenuItem) -> None:
        """Bind one ``MenuItem.mnemonic`` letter on the popup's window binder.

        Shift is part of a character key (``KeySpec`` contract), so the lower- and
        the upper-case form are bound separately; Alt is tolerated, so a user still
        holding Alt from opening the menu (Alt+I, then Alt+T) hits the item. The
        handler returns ``HANDLED``: the popup binder sits before the ``all``
        router, so the letter never also reaches the strip's Alt mnemonics (Alt+A
        inside an open popup runs the item instead of opening another section).
        """
        from bw_gui.contracts.events import EventResult
        from bw_gui.contracts.key_spec import KeySpec, Mod

        def _run(_event, chosen=item):
            self._execute_menu_command(menu_item_command(chosen))
            return EventResult.HANDLED

        for variant in sorted({letter.lower(), letter.upper()}):
            binder.bind(
                KeySpec.char(variant, (), (Mod.ALT,)),
                _run,
                binding_id=f"menu.popup.mnemonic.{variant}",
                intent="menu.popup.mnemonic",
                allow_when_text_input=True,
            )

    def _place_menu_popup(self, popup: tk.Toplevel, anchor: tk.Widget | Rect, level: int) -> None:
        """Size the scroll host to its rows and position the popup on the anchor's monitor.

        Level 0 opens below its anchor (flipping above if it does not fit);
        deeper levels and description flyouts open right of their anchor row
        (flipping left), overlapping it by one pixel as before. If the popup is
        taller than the work area, its height is capped and the rows scroll; the
        placement is then recomputed for the final size (``place_overlay_now``).
        """
        scroll_host = getattr(popup, "_bw_menu_scroll_host")
        body = getattr(popup, "_bw_menu_body")
        popup.update_idletasks()
        scroll_host.canvas.configure(width=body.winfo_reqwidth(), height=body.winfo_reqheight())

        def _cap_height(max_size: Size) -> None:
            # Chrome around the canvas (popup border, host padding) is measured, not
            # assumed, so the capped popup's requested height equals max_size.height.
            chrome = int(popup.winfo_reqheight()) - int(scroll_host.canvas.winfo_reqheight())
            scroll_host.canvas.configure(height=max(1, max_size.height - chrome))

        # The popup is still withdrawn (new_overlay_window); place_overlay_now maps
        # and lifts it only once it sits at its final position.
        placement = (Side.BELOW, Side.ABOVE) if level == 0 else (Side.RIGHT, Side.LEFT)
        place_overlay_now(
            popup,
            anchor=anchor if isinstance(anchor, Rect) else widget_rect(anchor),
            placement=placement,
            tk_context=self.root,
            gap=0 if level == 0 else -1,
            margin=0,
            max_size_policy=_cap_height,
        )

    def _set_keyboard_active_index(self, popup: tk.Toplevel, index: int) -> None:
        """Moves the keyboard-highlighted row of ``popup`` to ``index`` (wraps around).

        Un-highlights the previously active row (if any) via its stored
        ``_bw_menu_base_fg``, highlights the new one the same way mouse hover
        does, and — like mouse hover — triggers the row's description flyout
        (`_show_item_description`) when it has one, so keyboard and mouse
        navigation feel identical.
        """
        rows = getattr(popup, "_bw_menu_navigable_rows", [])
        if not rows:
            return

        theme = get_theme(self._theme_key())
        previous_index = getattr(popup, "_bw_menu_active_index", -1)
        if 0 <= previous_index < len(rows):
            highlight_row(rows[previous_index][0], theme, False)

        index = index % len(rows)
        row, item = rows[index]
        highlight_row(row, theme, True)
        setattr(popup, "_bw_menu_active_index", index)

        if item.description:
            self._show_item_description(row, item.description, getattr(popup, "_bw_menu_level", 0))

    def _move_keyboard_active_row(self, popup: tk.Toplevel, delta: int) -> None:
        """Moves the keyboard-highlighted row by ``delta`` (Up/Down), wrapping at the ends."""
        rows = getattr(popup, "_bw_menu_navigable_rows", [])
        if not rows:
            return
        current_index = getattr(popup, "_bw_menu_active_index", 0)
        if not (0 <= current_index < len(rows)):
            current_index = 0
        self._set_keyboard_active_index(popup, current_index + delta)

    def _activate_keyboard_active_row(self, popup: tk.Toplevel) -> None:
        """Activates the keyboard-highlighted row (Enter): opens a submenu, or runs a command."""
        rows = getattr(popup, "_bw_menu_navigable_rows", [])
        index = getattr(popup, "_bw_menu_active_index", -1)
        if not (0 <= index < len(rows)):
            return
        row, item = rows[index]
        if item.type == "submenu":
            self.open(row, item.items, getattr(popup, "_bw_menu_level", 0) + 1)
        else:
            self._execute_menu_command(menu_item_command(item))

    def _on_menu_right_key(self, popup: tk.Toplevel) -> None:
        """Right opens the highlighted row's submenu (no-op on a leaf row)."""
        rows = getattr(popup, "_bw_menu_navigable_rows", [])
        index = getattr(popup, "_bw_menu_active_index", -1)
        if 0 <= index < len(rows) and rows[index][1].type == "submenu":
            self._activate_keyboard_active_row(popup)

    def _on_menu_back_key(self, popup: tk.Toplevel) -> None:
        """Left/Escape closes back to the parent popup, or closes everything at the top level.

        ``popup`` currently holds keyboard focus (it just received the
        Left/Escape key event); `close_from` reclaims focus for
        `root` before destroying it (Windows destroy-while-focused hazard,
        see its docstring), so refocusing the parent popup afterward here is
        a normal, safe transfer between two still-live widgets. Runs under
        `watch.suspended` for the same reason `open` does.
        """
        with self.watch.suspended():
            level = getattr(popup, "_bw_menu_level", 0)
            if level <= 0:
                self.close_all()
                return
            self.close_from(level)
            if self._popups:
                try:
                    self._popups[-1].focus_set()
                except tk.TclError:
                    pass

    def _close_on_escape(self, popup: tk.Toplevel) -> None:
        """Close *popup* when Escape comes from outside the menu (``close_topmost``).

        Same as Escape inside the menu. A description flyout never has the keyboard, so
        there the key belongs to the popup whose row it explains.
        """
        if getattr(popup, "_bw_menu_description_flyout", False):
            level = getattr(popup, "_bw_menu_level", 0)
            popup = self._popups[level - 1]
        self._on_menu_back_key(popup)

    def _show_item_description(self, anchor_row: tk.Widget, description: str, level: int) -> None:
        """Shows or replaces the non-interactive description flyout for a hovered row.

        Renders at ``level + 1`` — the same popup level a click-opened submenu of
        ``anchor_row`` would occupy — never as an extra level of its own. Reuses
        ``open`` itself (with a single synthetic ``type="description"`` item)
        so the flyout gets the exact same positioning, theming, and popup-stack
        lifecycle as every other popup level; ``description_flyout=True`` tags it
        (``_bw_menu_description_flyout``) at creation so later calls can tell it
        apart from a real, click-opened submenu.

        If a real submenu is already open at ``level + 1`` (the user clicked into
        it), this does nothing — hovering a sibling row must never close a submenu
        the user explicitly opened. If a description flyout is already open there
        (from a previously hovered sibling), ``open``'s own
        ``close_from`` call replaces it immediately in the same step —
        no intermediate state where both are visible, no delay.

        Restores keyboard focus to the popup that contains ``anchor_row`` (at
        ``level``) once the flyout is built: `open`'s `close_from`
        call reclaims focus for `root` before destroying the previous flyout (see its
        docstring), and a description flyout never claims focus back for itself since
        it must stay fully non-interactive — left alone, focus would stay stranded on
        `root`, which the global click-outside watchdog (`MenuFocusWatch`)
        would then misread as "clicked outside the menu" and close everything. This
        runs on every hover/keyboard move over a described row, so leaving it stranded
        would close the menu almost immediately after opening it. Runs under
        `watch.suspended` (composes correctly with the nested call to
        `open`, itself also suspended — see that context manager's docstring)
        so the watchdog only ever sees this operation's truly final focus state,
        never one of its internal hand-offs.
        """
        with self.watch.suspended():
            target_level = level + 1
            if not _is_description_slot_replaceable(self._popups, target_level):
                return

            self.open(
                anchor_row,
                (MenuItem(type="description", label=description),),
                target_level,
                description_flyout=True,
            )

            if 0 <= level < len(self._popups):
                try:
                    self._popups[level].focus_set()
                except tk.TclError:
                    pass

    def _execute_menu_command(self, command: Callable[[], None] | None) -> None:
        """Close all popups, then invoke the command if it is callable."""
        with self.watch.suspended():
            self.close_all()
        if callable(command):
            command()
