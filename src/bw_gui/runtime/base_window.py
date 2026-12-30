"""BwBaseWindow — the standard entry point for all Blattwerk-family programs.

Subclass, implement the three hooks, and call run()::

    class MyApp(BwBaseWindow):
        def __init__(self) -> None:
            super().__init__(title="My App", geometry="900x600")

        def build_menu(self) -> list:
            return [section_spec("file", self._file_items)]

        def build_content(self, frame) -> None:
            widgets.Label(frame, text="Hello!").pack()

        def open_settings(self) -> None:
            self._orchestrator.open(self)

    if __name__ == "__main__":
        MyApp().run()

BwBaseWindow automatically ends the Datei menu with ``Einstellungen`` (calling
``open_settings()``) and ``Beenden`` (calling ``close()``, i.e. the normal close path
with the ``on_close`` check), and adds a theme radio group at the bottom of the
Ansicht menu. Programs therefore list neither item themselves.

Embedded in a ``bw_gui.hosting.ModuleHost`` (``docs/MODULE_HOST_CONTRACT.md``) the same
class builds into the host: while the host builds a module, ``__init__`` adopts the
host's root, hands its close check and menu definitions to the module's slot and
builds into the slot's frame. Title, geometry, minimum size, maximising and the
close protocol belong to the host window then; the theme is the host's (one window,
one theme). App constructors stay unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Callable

from bw_gui.menu import CustomMenuBar, MenuItem, section_spec
from bw_gui.menu.standard_menu import build_standard_menu_definitions
from bw_gui.theming import DEFAULT_THEME, THEME_ORDER
from bw_gui.theming._theme_manager import get_theme

from ._module_slot import EmbeddedShell, MenuSink, ModuleSlot, building_slot
from .app_shell import AppShellConfig, TkinterAppShell
from .primitives import widgets
from .window_icon import apply_window_icon
from .root_host import TkRootHost


class BwBaseWindow(TkRootHost):
    """Standard window base class for all Blattwerk-family programs.

    Subclass and override ``build_menu()``, ``build_content(frame)``, and
    ``open_settings()``.  Constructor parameters are passed to
    ``TkinterAppShell`` and forwarded to the underlying ``tk.Tk`` root.

    Store instance state *before* calling ``super().__init__()``, because
    ``__init__`` immediately calls ``build_menu()`` and ``build_content(frame)``
    on the subclass instance.

    Attributes:
        _module_slot: The host slot when embedded in a ``ModuleHost``, else ``None``.
    """

    _module_slot: ModuleSlot | None = None

    def __init__(
        self,
        *,
        title: str,
        geometry: str,
        min_width: int = 600,
        min_height: int = 400,
        theme_key: str = DEFAULT_THEME,
        on_close: Callable[[], bool | None] | None = None,
        start_maximized: bool = True,
        appearance: Mapping[str, object] | None = None,
        icon: Path | None = None,
    ) -> None:
        """Initialise the window, menu bar, and content frame.

        Calls ``build_menu()`` and ``build_content(frame)`` on the concrete
        subclass immediately, so subclass state must be set before
        ``super().__init__(...)`` is called.

        Embedded (a ``ModuleHost`` is building this window's slot) only three
        steps differ: the host root is adopted, an ``EmbeddedShell`` replaces the
        shell (``title``, ``geometry``, ``min_width``, ``min_height``,
        ``theme_key`` and ``start_maximized`` are then ignored; ``on_close`` goes
        to the host), and a ``MenuSink`` replaces the menu bar. The content is
        built into the slot's frame, which the host packs when it shows the module.

        Args:
            title:      Window title bar text.
            geometry:   Tk geometry string, e.g. ``"1200x800"``.
            min_width:  Minimum resizable width in pixels.
            min_height: Minimum resizable height in pixels.
            theme_key:  Initial theme; falls back to ``DEFAULT_THEME``.
            on_close:   Optional callback invoked before the window closes.
                        Return ``False`` to cancel the close.
            start_maximized: Open the main window maximized (default).
                ``geometry`` remains the size used after un-maximizing.
                Pass ``False`` for a window that must open at ``geometry``.
            appearance: The app's stored appearance values (``bw_gui.dialogs.appearance_settings``;
                raw, normalised here). Standalone they act before the theme creates the
                first ttk style: ``tk scaling`` (which can only act at the start,
                ``APPEARANCE_SETTINGS_CONTRACT.md``), theme intensity, text font and
                reduce motion. The theme itself comes from ``theme_key``. Ignored embedded
                (the host decides them).
            icon:       The program's ``.ico`` (``runtime.window_icon.apply_window_icon``):
                title bar, dialogs and taskbar. ``None`` keeps Tk's symbol. Ignored
                embedded (the symbol is the host's, invariant 5).
        """
        slot = building_slot()
        if slot is None:
            super().__init__()
            if appearance is not None:
                from bw_gui.dialogs.appearance_settings import (
                    apply_appearance_values,
                    apply_startup_scaling,
                    normalize_appearance_settings,
                )

                apply_startup_scaling(self.tk_root, appearance)
                apply_appearance_values(self.tk_root, normalize_appearance_settings(appearance))
            self._shell = TkinterAppShell(
                self.tk_root,
                AppShellConfig(
                    title=title,
                    geometry=geometry,
                    min_width=min_width,
                    min_height=min_height,
                    theme_key=theme_key,
                    start_maximized=start_maximized,
                ),
                on_close=on_close,
            )
            apply_window_icon(self.tk_root, icon)
        else:
            super().__init__(slot.host.tk_root)
            self._module_slot = slot
            slot.window = self
            self._shell = EmbeddedShell(slot, on_close)

        user_sections = self.build_menu()

        file_spec = next((s for s in user_sections if s.key == "file"), None)
        edit_spec = next((s for s in user_sections if s.key == "edit"), None)
        view_spec = next((s for s in user_sections if s.key == "view"), None)
        help_spec = next((s for s in user_sections if s.key == "help"), None)
        extra_specs = [s for s in user_sections if s.key not in ("file", "edit", "view", "help")]

        merged_file = section_spec(
            "file",
            self._make_file_provider(file_spec.items_provider if file_spec else None),
            label=file_spec.label if file_spec else None,
            alt=file_spec.alt if file_spec else None,
        )
        merged_view = section_spec(
            "view",
            self._make_view_provider(view_spec.items_provider if view_spec else None),
            label=view_spec.label if view_spec else None,
            alt=view_spec.alt if view_spec else None,
        )

        definitions = build_standard_menu_definitions(
            file_section=merged_file,
            edit_section=edit_spec,
            view_section=merged_view,
            help_section=help_spec,
            extra_sections=extra_specs,
        )

        if slot is None:
            self._menu_bar = CustomMenuBar(self.tk_root, definitions, theme_key=theme_key)
            self._menu_bar.build()
            content_frame = widgets.Frame(self.tk_root)
            content_frame.pack(fill="both", expand=True)
        else:
            self._menu_bar = MenuSink(slot, definitions)
            content_frame = slot.frame

        self.build_content(content_frame)

    # ── Hooks for subclasses ─────────────────────────────────────────────────

    def build_menu(self) -> list:
        """Return program-specific ``MenuSectionSpec`` objects.

        BwBaseWindow appends ``Einstellungen`` and ``Beenden`` to the file
        section and theme radios to the view section automatically — do not
        add them here.
        """
        return []

    def build_content(self, frame) -> None:
        """Build program widgets inside *frame*.  Override in subclass."""

    def open_settings(self) -> None:
        """Open the settings dialog.  Override in subclass to implement."""

    def apply_theme(self, theme_key: str) -> None:
        """Apply *theme_key*.  Override in subclass for widget recoloring, but call super().

        Embedded, the window has one theme for all modules: a *theme_key* other
        than the host's switches the host (``ModuleHost.set_theme``), which themes
        the root and menu bar and then calls ``apply_theme`` of every built module
        with the new key. That inner call takes the normal path; the base part is a
        no-op there because the host already themed root and chrome, so only the
        subclass recolouring runs.
        """
        slot = self._module_slot
        if slot is not None:
            if theme_key != slot.host.theme_key:
                slot.host.set_theme(theme_key)
            return
        self._shell.apply_theme(theme_key)  # background, title bar and ttk (apply_window_theme)
        self._menu_bar.refresh_theme(theme_key)

    # ── Public API ───────────────────────────────────────────────────────────

    @property
    def theme_key(self) -> str:
        """Currently active theme key."""
        return self._shell.current_theme_key or DEFAULT_THEME

    def run(self) -> None:
        """Start the Tk event loop.

        Raises:
            RuntimeError: Embedded in a ``ModuleHost``; the host runs the loop.
        """
        if self._module_slot is not None:
            raise RuntimeError("embedded module: the ModuleHost runs the event loop")
        self.tk_root.mainloop()

    @property
    def is_embedded(self) -> bool:
        """True when this window is a module of a ``ModuleHost`` (``MODULE_HOST_CONTRACT.md``).

        For the few things that belong to the host window, so an app skips them when
        embedded: the window icon, its first placement on the screen and the
        window-wide appearance (invariant 5): storing a theme choice as the app's own,
        Tk scaling, base ttk style options and the shared text font
        (``apply_text_font_settings``), whose settings fields the app also hides. Geometry has its own method
        (``geometry_memory``, ``None`` embedded); process-wide setup belongs
        in the app's standalone entry, not behind this check (invariant 4).
        """
        return self._module_slot is not None

    @property
    def owns_retention_settings(self) -> bool:
        """Whether this window shows the section „Löschfristen“ itself (``RETENTION_CONTRACT.md``).

        False only inside a ``ModuleHost`` that decides it for all modules.
        """
        return self._module_slot is None or self._module_slot.host.retention_settings is None

    def effective_retention_settings(self, own: Mapping[str, object]) -> Mapping[str, object]:
        """The values that count now: the hub's where it decides, otherwise the app's *own*.

        Args:
            own: The app's stored raw values.
        """
        return own if self.owns_retention_settings else self._module_slot.host.retention_settings()

    def apply_text_font_settings(self, raw) -> tuple[str, int]:
        """Apply the app's stored or dialog text field font (``BwTextFont``) to the window.

        Use this instead of ``dialogs.apply_text_font_settings(root, …)``. Standalone it
        is exactly that. Embedded in a ``ModuleHost`` nothing changes: the named font is
        one per Tk interpreter, so it belongs to the whole window and the hub decides it,
        like the theme (``MODULE_HOST_CONTRACT.md``, invariant 5). The app then also
        leaves its text font fields out of its settings dialog (``is_embedded``).

        Args:
            raw: Mapping with ``text_font_family``/``text_font_size`` (stored raw values
                or dialog values; see ``dialogs.normalize_text_font_settings``).

        Returns:
            ``(family, size)`` in effect afterwards.
        """
        from bw_gui.dialogs.text_font_settings import apply_text_font_settings
        from bw_gui.theming._text_font import ensure_text_font

        if self._module_slot is None:
            return apply_text_font_settings(self.tk_root, raw)
        font = ensure_text_font(self.tk_root)
        return str(font.cget("family")), int(font.cget("size"))

    def apply_appearance_settings(self, raw: Mapping[str, object] | None) -> dict[str, object]:
        """Apply the section „Darstellung“ to the running window (``on_live_apply``/``on_commit``).

        Standalone: theme intensity, text font and reduce motion, then the theme through
        ``apply_theme`` (the Ansicht menu's path, so the app stores it as usual) when
        *raw* names another valid theme or the intensity changed. Scaling waits for the
        next start (``APPEARANCE_SETTINGS_CONTRACT.md``). Never raises for bad values,
        idempotent, writes no dialog variable (invariants 3 and 4). Embedded nothing
        changes: the host decides all of it (invariant 5).

        Args:
            raw: Stored or dialog values; missing keys keep the window as it is
                (a missing ``theme`` never switches the theme).

        Returns:
            The normalised values (``normalize_appearance_settings``).
        """
        from bw_gui.dialogs.appearance_settings import (
            THEME_KEY,
            apply_appearance_values,
            normalize_appearance_settings,
        )

        values = normalize_appearance_settings(raw, default_theme=self.theme_key)
        if self._module_slot is not None:
            return values
        intensity_changed = apply_appearance_values(self.tk_root, values)
        requested = (raw or {}).get(THEME_KEY)
        target = requested if requested in THEME_ORDER else self.theme_key
        if target != self.theme_key or intensity_changed:
            self.apply_theme(target)
        return values

    def geometry_memory(self, *, load, save, enabled):
        """A ``WindowGeometryMemory`` for this window, or ``None`` when embedded (the host's window).

        The one way an app remembers its window size and position („Fenstergröße
        merken“): restore only a geometry visible on a monitor, track while resizing,
        ``flush`` on close. Embedded the host owns the window (invariant 3), so a module
        never stores the size as its own.

        Args:
            load, save, enabled: See ``bw_gui.runtime.window_geometry_memory.WindowGeometryMemory``.
        """
        if self._module_slot is not None:
            return None
        from .window_geometry_memory import WindowGeometryMemory

        return WindowGeometryMemory(self.tk_root, load=load, save=save, enabled=enabled)

    def close(self) -> None:
        """Close the window, running through the WM_DELETE_WINDOW handler.

        Embedded, this closes the whole host window (every built module is asked).
        """
        self._shell._handle_close()

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _make_file_provider(self, user_provider):
        """Wrap *user_provider* with the trailing ``Einstellungen`` and ``Beenden`` items.

        Returns a zero-argument callable suitable for ``section_spec()``.
        If the subclass supplied ``file`` section items they appear first,
        followed by a separator, the settings entry and the quit entry -- in
        this order, so ``Beenden`` is always the last item of the Datei menu.
        Embedded, the host's own settings entry (``ModuleHost.settings_menu_items``)
        follows the module's ``Einstellungen``.
        ``Beenden`` runs ``close()``: the same path as the window's close
        button, so an ``on_close`` check (e.g. unsaved changes) also applies.
        Programs must not add their own ``Beenden``.
        """
        def items():
            """Yield the merged file-section menu items."""
            user_items = list(user_provider()) if user_provider is not None else []
            slot = getattr(self, "_module_slot", None)
            host_items = slot.host.settings_menu_items() if slot is not None else ()
            closing_items = [
                MenuItem(type="command", label="Einstellungen", command=self.open_settings),
                *host_items,  # embedded: the hub's own settings ("Schulpilot-Einstellungen")
                MenuItem(type="command", label="Beenden", command=self.close),
            ]
            if user_items:
                return user_items + [MenuItem(type="separator"), *closing_items]
            return closing_items
        return items

    def _make_view_provider(self, user_provider):
        """Wrap *user_provider* with the built-in theme radio group appended.

        Returns a zero-argument callable suitable for ``section_spec()``.
        Subclass view items appear first; the theme radios follow after a
        separator.
        """
        def items():
            """Yield the merged view-section menu items."""
            user_items = list(user_provider()) if user_provider is not None else []
            theme_items = list(self._builtin_theme_items())
            if user_items:
                return user_items + [MenuItem(type="separator")] + theme_items
            return theme_items
        return items

    def _builtin_theme_items(self) -> tuple[MenuItem, ...]:
        """Build one radio ``MenuItem`` per registered theme for the View menu.

        Each radio is pre-checked when its key matches the current theme and
        calls ``apply_theme(key)`` on selection.
        """
        return theme_menu_items(self.theme_key, self.apply_theme)


def theme_menu_items(active: str, select: Callable[[str], object]) -> tuple[MenuItem, ...]:
    """One radio ``MenuItem`` per registered theme, in ``THEME_ORDER`` (the Ansicht theme group).

    Shared by ``BwBaseWindow`` and ``bw_gui.hosting.ModuleHost`` (a module without
    menus of its own still offers the theme switch).

    Args:
        active: Theme key shown as checked.
        select: Called with the chosen theme key.
    """
    result = []
    for key in THEME_ORDER:
        theme_data = get_theme(key)
        label = theme_data.get("label", key) if isinstance(theme_data, dict) else key
        result.append(MenuItem(
            type="radio",
            label=label,
            checked=(key == active),
            command=lambda k=key: select(k),
        ))
    return tuple(result)
