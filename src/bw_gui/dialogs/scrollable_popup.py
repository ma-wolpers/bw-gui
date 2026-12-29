from __future__ import annotations

from collections.abc import Callable

from bw_gui.runtime import ui, widgets
from bw_gui.contracts.popup import PopupPolicy
from bw_gui.runtime.overlay_stack import OverlayCategory, overlay_state, register_overlay
from bw_gui.runtime.platform import center_window_over_parent
from bw_gui.widgets.scrollable_frame import ScrollableFrame


class ScrollablePopupWindow:
    """Reusable popup host with a scrollable content surface and modal helpers.

    The default popup type per `docs/SCROLLABILITY_CONTRACT.md`: builds its
    scrollable content area directly on `bw_gui.widgets.ScrollableFrame`
    (the shared scroll SSOT) instead of maintaining its own parallel
    Canvas/Scrollbar/mousewheel implementation - only Toplevel lifecycle
    (creation, geometry, theme injection, modal focus, Escape/close
    handling) lives here.
    """


    def __getattr__(self, name: str):
        """Delegate unknown attributes to the composed ``ui.Toplevel`` window."""
        return getattr(self._popup_window, name)

    def __str__(self) -> str:
        """Expose the popup Tk widget path for APIs that stringify owners."""
        return str(self._popup_window)

    def __init__(
        self,
        master,
        *,
        title: str,
        geometry: str,
        minsize: tuple[int, int],
        theme_key: str | None = None,
        scrollable: bool = True,
        apply_window_theme: Callable[[ui.Misc, str | None], None] | None = None,
        configure_ttk_theme: Callable[[ui.Misc, str | None], None] | None = None,
        request_close_confirmation: Callable[[], bool] | None = None,
        overlay_category: OverlayCategory = OverlayCategory.MODAL_DIALOG,
    ):
        """Build the popup chrome, optionally wrapping the content area in its own scroll surface.

        Args:
            scrollable: When ``True`` (default, unchanged behavior for existing
                callers), the whole content area is a ``bw_gui.widgets.ScrollableFrame``
                (vertical Canvas+Scrollbar, mousewheel handled anywhere inside it,
                including nested child widgets - see that class) -- suited for
                simple forms whose content can exceed the window height.
                Set to ``False`` for a popup that already manages its own
                internal scrolling (e.g. a canvas-based graph plus a
                separately scrollable sidebar) -- a second, window-wide
                scroll layer around such content only produces competing
                mousewheel captures. When ``False``, ``self.content`` is a
                plain Frame packed directly into the popup, and no
                ``ScrollableFrame``/mousewheel handler is created at all.
            overlay_category: How the popup registers in the interpreter's overlay
                stack (``OVERLAY_STACK_CONTRACT.md``). ``MODAL_DIALOG`` (default) for
                dialogs that block the main window's shortcuts; ``NON_MODAL_POPUP``
                for tool windows the user works next to (e.g. a graph the main window
                keeps editing alongside) -- those gate shortcuts only under the
                ``include_non_modal`` preset. Escape handling and ``active_popup()``
                are the same for both.

        Raises:
            ValueError: *overlay_category* is ``MENU`` or ``TRANSIENT`` (not a popup window).
        """
        overlay_category = OverlayCategory(overlay_category)
        if overlay_category not in (OverlayCategory.MODAL_DIALOG, OverlayCategory.NON_MODAL_POPUP):
            raise ValueError(f"ScrollablePopupWindow registers as MODAL_DIALOG or NON_MODAL_POPUP, not {overlay_category}")
        self._popup_window = ui.Toplevel(master)
        self.title(title)
        self.geometry(geometry)
        self.minsize(*minsize)
        self.transient(master)
        # geometry above is size-only ("WxH"); without this, Tk/Windows places an
        # un-positioned Toplevel on the primary monitor even when master lives elsewhere.
        center_window_over_parent(self._popup_window, master)

        self.theme_key = theme_key
        self._apply_window_theme = apply_window_theme
        self._configure_ttk_theme = configure_ttk_theme
        self._request_close_confirmation = request_close_confirmation
        self._closing = False
        self._scroll: ScrollableFrame | None = None
        self._canvas: ui.Canvas | None = None

        if scrollable:
            # Canvas/Scrollbar/scrollregion/resize/mousewheel mechanics all
            # live in ScrollableFrame (the bw-gui scroll SSOT, see its
            # module docstring) - this class only owns Toplevel lifecycle.
            # `self._canvas` stays as a thin alias to `self._scroll.canvas`
            # purely for any external/private-attribute access; nothing in
            # this repo or its known consumers (korrektor, Kursplaner) uses
            # it, but it costs nothing to keep.
            self._scroll = ScrollableFrame(self)
            self._scroll.pack(fill="both", expand=True)
            self.content = self._scroll.content
            self._canvas = self._scroll.canvas
        else:
            self.content = widgets.Frame(self)
            self.content.pack(fill="both", expand=True)

        self._bind_escape()
        self.protocol("WM_DELETE_WINDOW", self._on_window_close)

        # The interpreter's overlay stack is the single source of "which popup is open"
        # (OVERLAY_STACK_CONTRACT.md); the registration ends on <Destroy>.
        setattr(self._popup_window, "_bw_scrollable_popup", self)
        self._overlay = register_overlay(
            self._popup_window,
            overlay_category,
            toplevel=self._popup_window,
            policy=PopupPolicy(policy_id="bw_gui.scrollable_popup"),
            close=self._handle_escape_request,  # asks request_close_confirmation, unlike destroy()
        )
        self.after_idle(self._activate_modal_focus)
        self.after(80, self._activate_modal_focus)

    def _bind_escape(self) -> None:
        """Close on Escape through a window binder on the popup (keyboard contract).

        Escape tolerates additionally held modifiers like the former Tk ``<Escape>``
        binding and also works while a text field has focus; it is consumed.
        """
        from bw_gui.contracts.events import EventResult
        from bw_gui.contracts.key_spec import Key, KeySpec, Mod
        from bw_gui.runtime.shortcuts import WindowShortcutBinder

        def _on_escape(_event) -> EventResult:
            self._on_escape_close()
            return EventResult.HANDLED

        WindowShortcutBinder(self._popup_window).bind(
            KeySpec(Key.ESCAPE, (), (Mod.CTRL, Mod.ALT, Mod.SHIFT)),
            _on_escape,
            binding_id="bw_gui.scrollable_popup.escape",
            intent="bw_gui.popup.close",
            allow_when_text_input=True,
        )

    @classmethod
    def active_popup(cls) -> "ScrollablePopupWindow | None":
        """Return the most recently opened, still open popup of the default interpreter."""
        root = ui._default_root
        if root is None:
            return None
        for entry in reversed(overlay_state(root).entries):
            popup = getattr(entry.toplevel, "_bw_scrollable_popup", None) if entry.toplevel is not None else None
            if isinstance(popup, cls) and popup.winfo_exists():
                return popup
        return None

    @classmethod
    def has_active_popup(cls) -> bool:
        return cls.active_popup() is not None

    @classmethod
    def close_active_popup(cls) -> bool:
        """Close the currently active popup and return whether one was closed."""
        popup = cls.active_popup()
        if popup is None:
            return False
        popup._handle_escape_request()
        return True

    def _activate_modal_focus(self) -> None:
        if not self.winfo_exists():
            return
        active_popup = getattr(type(self), "active_popup", ScrollablePopupWindow.active_popup)
        if active_popup() is not self:
            return
        try:
            self.lift()
            focused = self.focus_get()
            if not self._is_descendant_of_popup(focused):
                self.focus_force()
        except ui.TclError:
            return
        try:
            if self.grab_current() is None:
                self.grab_set()
        except ui.TclError:
            return

    def _is_descendant_of_popup(self, widget: ui.Misc | None) -> bool:
        if widget is None:
            return False
        popup_window = getattr(self, "_popup_window", self)
        current = widget
        while current is not None:
            if current is self or current is popup_window:
                return True
            try:
                parent_name = current.winfo_parent()
            except ui.TclError:
                return False
            if not parent_name:
                return False
            try:
                current = current.nametowidget(parent_name)
            except KeyError:
                return False
            except ui.TclError:
                return False
        return False

    def _request_close(self) -> None:
        """Close the popup, idempotently.

        Reachable from multiple paths (window-close protocol, Escape) that
        could in principle fire in quick succession before the first
        ``destroy()`` has fully run — the ``_closing`` guard makes a second
        call a no-op instead of risking a ``TclError`` on an already-torn-down
        widget. ``withdraw()`` hides the window immediately, before
        ``destroy()`` tears down its (possibly deeply nested/scrollable)
        child widget tree, so no intermediate teardown layout is visible.
        """
        if self._closing:
            return
        if self._request_close_confirmation is not None:
            should_close = bool(self._request_close_confirmation())
            if not should_close:
                return
        self._closing = True
        try:
            self.withdraw()
        except ui.TclError:
            pass
        self.destroy()

    def _handle_escape_request(self) -> None:
        """Close the popup on Escape, unconditionally.

        Previously this refocused instead of closing when an editable widget had
        focus, via ``self.focus_force()`` on the already-focused popup window — which
        does not actually change which widget holds keyboard focus, so it had no
        observable effect and Escape appeared to do nothing while typing.
        """
        self._request_close()

    def _on_escape_close(self, _event=None) -> None:
        """Escape on this popup: close it unless another popup is the active one (the binder consumes the key)."""
        if self.active_popup() is not self:
            return
        self._handle_escape_request()

    def _on_window_close(self):
        self._request_close()

    def apply_theme(self) -> None:
        """Apply optional shared theme callbacks and keep canvas chrome consistent.

        No-ops the canvas chrome step when constructed with ``scrollable=False``
        (no ``self._scroll`` exists in that case) - canvas/scrollregion/
        resize/mousewheel mechanics live in ``ScrollableFrame`` now
        (``self._scroll``), this only asks it to reapply its chrome.
        """
        if self._apply_window_theme is not None:
            self._apply_window_theme(self, self.theme_key)
        if self._configure_ttk_theme is not None:
            self._configure_ttk_theme(self, self.theme_key)
        if self._scroll is not None:
            self._scroll.refresh_chrome()
