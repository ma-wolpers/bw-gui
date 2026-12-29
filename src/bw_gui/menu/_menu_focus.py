"""``MenuFocusWatch``: closes a menu when the user clicks or goes elsewhere (private to bw-gui)."""

from __future__ import annotations

from contextlib import contextmanager
import tkinter as tk
from typing import Callable, Iterator

from bw_gui.contracts.subscription import CompositeSubscription
from bw_gui.runtime._removable_bind import bind_removable
from bw_gui.runtime.key_router import router_for


class MenuFocusWatch:
    """Watches clicks, focus and the window for one menu while it is open."""

    def __init__(
        self,
        root: tk.Misc,
        *,
        is_open: Callable[[], bool],
        contains: Callable[[tk.Misc | None], bool],
        close: Callable[[], None],
    ) -> None:
        """Store what to ask; nothing is bound before :meth:`start`.

        Args:
            root: The window the menu belongs to.
            is_open: Whether there is anything to close.
            contains: Whether a widget belongs to the menu.
            close: Closes the whole menu.
        """
        self.root = root
        self._is_open = is_open
        self._contains = contains
        self._close = close
        self._check_after_id: str | None = None
        self._suspend_depth = 0
        self._bindings: CompositeSubscription | None = None

    @contextmanager
    def suspended(self) -> Iterator[None]:
        """Reentrant context manager: suspends the click-away watchdog for internal focus juggling.

        A single logical operation here (opening/replacing a popup, showing a
        description flyout, going back a level) can call `.focus_set()` more
        than once as it moves focus between this menu's own popups -- e.g.
        `close_from` reclaiming it for `root` before destroying a
        focused popup (Windows destroy-while-focused hazard), followed by
        landing it on whichever popup should end up with it. Each individual
        hop looks, from `_close_if_outside`'s point of view,
        identical to the user genuinely clicking away to dismiss the menu --
        without suspension it would (and did: reported immediately after
        shipping keyboard navigation) snap the menu shut mid-hop, before the
        user could even pick a different row.

        Reentrant via a depth counter so a wrapped method calling another
        wrapped method (e.g. `_show_item_description` calling `open`)
        composes correctly: the watchdog stays suspended for the outermost
        call's whole duration, and is re-armed with one fresh check against
        the truly final focus state only once every nested call has returned.
        """
        self._suspend_depth += 1
        try:
            yield
        finally:
            self._suspend_depth -= 1
            if self._suspend_depth == 0 and self._is_open():
                self._schedule_check()

    def start(self) -> None:
        """Bind global click, focus and deactivate handlers (once only, until :meth:`stop`)."""
        if self._bindings is not None:
            return

        # The `all` tag belongs to the per-interpreter router (KEYBINDING_CONTRACT.md):
        # click/focus handlers are its observers.
        router = router_for(self.root)
        window = str(self.root)
        self._bindings = CompositeSubscription(
            [
                router.register_event("<Button-1>", self._on_global_click),
                router.register_event("<FocusIn>", self._on_focus_change),
                router.register_event("<FocusOut>", self._on_focus_change),
                bind_removable(self.root, window, "<Unmap>", self._on_deactivate),
                bind_removable(self.root, window, "<Deactivate>", self._on_deactivate),
            ]
        )

    def stop(self) -> None:
        """Take every handler away again and drop a pending check, for a menu that is gone for good."""
        self.cancel()
        if self._bindings is not None:
            self._bindings.remove()
            self._bindings = None

    def _on_deactivate(self, _event=None) -> None:
        """Close all popups when the window loses focus or is unmapped."""
        if self._is_open():
            self._close()

    def _on_focus_change(self, _event=None) -> None:
        """Schedule a focus-outside check when any focus event fires with popups open."""
        if not self._is_open():
            return
        self._schedule_check()

    def _schedule_check(self) -> None:
        """Schedule ``_close_if_outside()`` to run after idle."""
        self.cancel()
        try:
            self._check_after_id = self.root.after_idle(self._close_if_outside)
        except tk.TclError:
            self._check_after_id = None

    def cancel(self) -> None:
        """Cancel a pending after_idle focus-check callback."""
        if not self._check_after_id:
            return
        try:
            self.root.after_cancel(self._check_after_id)
        except tk.TclError:
            pass
        self._check_after_id = None

    def _close_if_outside(self) -> None:
        """Close all popups if the currently focused widget is not inside the menu.

        Skips the check entirely while `_suspend_depth` is nonzero
        (see `suspended`): an internal focus hop between this
        menu's own popups is in progress, and a reading taken mid-hop can look
        "outside" the menu without the user having clicked away at all. Whichever
        operation is holding the suspension re-arms this check itself once it
        finishes, against the operation's actual final focus state -- this only
        ever runs against a settled state, real or user-caused.
        """
        self._check_after_id = None
        if not self._is_open() or self._suspend_depth:
            return
        try:
            focused = self.root.focus_displayof()
        except tk.TclError:
            self._close()
            return
        if focused is None or not self._contains(focused):
            self._close()

    def _on_global_click(self, event) -> None:
        """Close all popups when the user clicks outside the menu area."""
        if not self._is_open():
            return
        if self._contains(getattr(event, "widget", None)):
            return
        self._close()
