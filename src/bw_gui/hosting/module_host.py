"""ModuleHost: several bw-gui apps as modules of one window (``docs/MODULE_HOST_CONTRACT.md``).

A hub such as Schulpilot creates one ``ModuleHost``, registers each app with
``add_module(key, label, factory)`` and calls ``run()``. The factory is the app's
normal ``BwBaseWindow`` subclass (usually via its ``gui_module``); it is called the
first time the module is shown, inside the host's "slot being built", so the window
builds into the host instead of creating its own root (``runtime/_module_slot.py``).

The host owns what one window has only once: title ("Schulpilot – Korrektor"),
geometry and close protocol (through ``TkinterAppShell``), the theme, the one
``CustomMenuBar`` (showing the active module's sections) and the module bar
(``SegmentedButtons``, ``Alt+1`` … ``Alt+9``). ``Ctrl+1`` … ``Ctrl+9`` stay with the
apps (Blattwerk's views, Korrektor's Abhakeliste).

Invariants (numbers as in the contract):

1. A module is built on first show and stays alive across switches.
2. A failing build is isolated: traceback logged, German message in the module's
   area, every shortcut binder of the half-built module disposed.
4. The ``bw_gui.files`` app context (app id, export kinds, export settings) follows
   the active module: each module configures it while it is built, as standalone;
   the host saves it when the module is hidden and restores it when it is shown.
5. One theme for the window; ``set_theme`` themes root, menu bar and every built module.
7. ``close`` asks every built module's ``on_close`` in module order; the first "no"
   cancels and nothing is destroyed.
8. The menu bar shows the active module's sections (they already carry the host's
   "Beenden" and the theme radios through ``BwBaseWindow``).
12. Focus follows the active module.

Re-entrancy: ``show`` and ``add_module`` raise ``RuntimeError`` while a module is
being built (a module must not switch the window from its constructor); ``close``
during a build is refused the same way.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from bw_gui.contracts import EventResult, KeySpec
from bw_gui.files.context import context_state, restore_context_state
from bw_gui.menu import CustomMenuBar, MenuItem, section_spec
from bw_gui.menu.standard_menu import build_standard_menu_definitions
from bw_gui.runtime import AppShellConfig, TkinterAppShell, WindowShortcutBinder, blocking, widgets
from bw_gui.runtime._module_slot import SLOT_BUILT, SLOT_FAILED, SLOT_NEW, SLOTS_PART, ModuleSlot, building
from bw_gui.runtime._tk_identity import runtime_for
from bw_gui.runtime.base_window import theme_menu_items
from bw_gui.runtime.root_host import TkRootHost
from bw_gui.runtime.window_icon import apply_window_icon
from bw_gui.theming import DEFAULT_THEME
from bw_gui.widgets.segmented_buttons import SegmentedButtons, SegmentOption

LOG = logging.getLogger(__name__)

SWITCH_KEY_COUNT = 9
"""Modules reachable by ``Alt+1`` … ``Alt+9`` (reserved by the host from the start)."""


def _alive(widget: Any) -> bool:
    """True while *widget* still exists in Tk."""
    try:
        return bool(widget.winfo_exists())
    except Exception:  # noqa: BLE001 - a destroyed widget or root raises TclError
        return False


def _is_inside(widget: Any, frame: Any) -> bool:
    """True if *widget* is *frame* or one of its descendants (Tk path prefix)."""
    path, base = str(widget), str(frame)
    return path == base or path.startswith(base + ".")


class ModuleHost(TkRootHost):
    """One window, several bw-gui apps as modules.

    Example::

        host = ModuleHost(product="Schulpilot")
        host.add_module("korrektor", "Korrektor", korrektor.gui_module.create)
        host.add_module("blattwerk", "Blattwerk", blattwerk.gui_module.create)
        host.show("korrektor")
        host.run()
    """

    def __init__(
        self,
        *,
        product: str = "Schulpilot",
        geometry: str = "1280x800",
        min_width: int = 900,
        min_height: int = 600,
        theme_key: str = DEFAULT_THEME,
        start_maximized: bool = True,
        on_theme_changed: Callable[[str], None] | None = None,
        appearance: Mapping[str, object] | None = None,
        on_open_settings: Callable[[], None] | None = None,
        on_close: Callable[[], bool | None] | None = None,
        retention_settings: Callable[[], Mapping[str, object]] | None = None,
        icon: Path | None = None,
    ) -> None:
        """Create the root, shell, menu bar, module bar, module area and the host's switch keys.

        Args:
            product:         Product name; the title is "<product> – <module label>".
            geometry:        Tk geometry used after un-maximising.
            min_width:       Minimum window width in pixels.
            min_height:      Minimum window height in pixels.
            theme_key:       Initial theme of the whole window (hub settings decide it).
            start_maximized: Open maximised (default), as ``BwBaseWindow`` does.
            on_theme_changed: Called with the new key after every ``set_theme`` (menu, a module's
                             ``apply_theme``), once all modules are themed, so the hub can store its
                             one theme; the host itself stores nothing. It must not call ``set_theme``.
            appearance:      The hub's stored appearance values (``bw_gui.dialogs.appearance_settings``),
                             applied before the theme creates the first style: scaling, intensity,
                             text font, reduce motion (``APPEARANCE_SETTINGS_CONTRACT.md``).
            on_open_settings: Opens the hub's own settings dialog; the Datei menu then offers
                             "<product>-Einstellungen" next to the active module's "Einstellungen".
            on_close:        The hub's own close step, like ``BwBaseWindow(on_close=...)``: called
                             once every built module agreed (invariant 7), before the window is
                             destroyed, e.g. to ``flush`` its ``geometry_memory``. ``False`` keeps
                             the window open; an exception aborts the close like a module's.
            retention_settings: Returns the hub's stored values of the section „Löschfristen“; they
                             then count for every module (``RETENTION_CONTRACT.md``, invariant 6).
                             ``None`` leaves the setting to the modules.
            icon:            The hub's ``.ico``, like ``BwBaseWindow(icon=...)``; the modules' own
                             symbols never show (invariant 5).
        """
        super().__init__()
        self._on_open_settings = on_open_settings
        self._on_hub_close = on_close
        self.retention_settings = retention_settings
        if appearance is not None:
            from bw_gui.dialogs.appearance_settings import (
                apply_appearance_values,
                apply_startup_scaling,
                normalize_appearance_settings,
            )

            apply_startup_scaling(self.tk_root, appearance)
            apply_appearance_values(self.tk_root, normalize_appearance_settings(appearance))
        self.product = product
        self.active_key: str | None = None
        self.slots: dict[str, ModuleSlot] = {}
        self._building: ModuleSlot | None = None
        self._on_theme_changed = on_theme_changed
        self._shell = TkinterAppShell(
            self.tk_root,
            AppShellConfig(title=product, geometry=geometry, min_width=min_width, min_height=min_height,
                           theme_key=theme_key, start_maximized=start_maximized),
            on_close=self._modules_agree_to_close,
        )
        apply_window_icon(self.tk_root, icon)
        self.menu_bar = CustomMenuBar(self.tk_root, self._host_definitions(), theme_key=theme_key)
        self.menu_bar.build()
        bar = widgets.Frame(self.tk_root, style="Toolbar.TFrame", padding=(8, 4))
        bar.pack(fill="x")
        self.module_bar = SegmentedButtons(bar, options=(), on_select=self.show, style="Toolbar.TFrame")
        self.module_bar.pack(side="left")
        self._container = widgets.Frame(self.tk_root)
        self._container.pack(fill="both", expand=True)
        self._slot_registry: list[ModuleSlot] = runtime_for(self.tk_root).part(SLOTS_PART, lambda _rt: [])
        self.binder = WindowShortcutBinder(self, dialog_open=blocking(self.tk_root))
        for index in range(1, SWITCH_KEY_COUNT + 1):
            self.binder.bind(KeySpec.parse(f"Alt+{index}"), lambda _e, n=index: self._show_nth(n),
                             binding_id=f"host.show_module_{index}", intent="show_module",
                             description=f"Modul {index} zeigen", allow_when_text_input=True)

    # ── public API ──────────────────────────────────────────────────────────────

    @property
    def theme_key(self) -> str:
        """The window's one theme."""
        return self._shell.current_theme_key or DEFAULT_THEME

    def apply_appearance_settings(self, raw: Mapping[str, object] | None) -> dict[str, object]:
        """Apply the hub's section „Darstellung“ to the whole window and every module.

        Intensity, text font and reduce motion act per interpreter, so on every module at
        once; the theme goes through ``set_theme`` (modules recolour, ``on_theme_changed``
        reports it) when *raw* names another valid theme or the intensity changed.
        Scaling waits for the next start. Never raises for bad values, idempotent
        (``APPEARANCE_SETTINGS_CONTRACT.md``, invariants 3 and 4).

        Args:
            raw: Stored or dialog values; a missing ``theme`` never switches the theme.

        Returns:
            The normalised values.
        """
        from bw_gui.dialogs.appearance_settings import (
            THEME_KEY,
            apply_appearance_values,
            normalize_appearance_settings,
        )
        from bw_gui.theming import THEME_ORDER

        values = normalize_appearance_settings(raw, default_theme=self.theme_key)
        intensity_changed = apply_appearance_values(self.tk_root, values)
        requested = (raw or {}).get(THEME_KEY)
        target = requested if requested in THEME_ORDER else self.theme_key
        if target != self.theme_key or intensity_changed:
            self.set_theme(target)
        return values

    def geometry_memory(self, *, load, save, enabled):
        """A ``WindowGeometryMemory`` for the host window (see ``bw_gui.runtime.window_geometry_memory``)."""
        from bw_gui.runtime.window_geometry_memory import WindowGeometryMemory

        return WindowGeometryMemory(self.tk_root, load=load, save=save, enabled=enabled)

    def settings_menu_items(self) -> tuple[MenuItem, ...]:
        """The hub's own settings entry for the Datei menu (empty without ``on_open_settings``).

        ``BwBaseWindow`` puts it right after the active module's "Einstellungen"; the name
        says whose settings they are, so the two entries cannot be confused.
        """
        if self._on_open_settings is None:
            return ()
        return (MenuItem(type="command", label=f"{self.product}-Einstellungen", command=self._on_open_settings),)

    def add_module(self, key: str, label: str, factory: Callable[[], Any]) -> ModuleSlot:
        """Register a module; it is built the first time it is shown (invariant 1).

        Raises:
            ValueError: *key* is already registered.
            RuntimeError: Called while a module is being built.
        """
        self._refuse_during_build("add_module")
        if key in self.slots:
            raise ValueError(f"module {key!r} is already registered")
        slot = self.slots[key] = ModuleSlot(self, key, label, factory)
        self._slot_registry.append(slot)
        self.module_bar.set_options(self._module_options(), selected=self.active_key)
        return slot

    def show(self, key: str) -> Any:
        """Build *key* if new, then show it with its menus, title and focus; return its window.

        Returns ``None`` for a module whose build failed (its error message is shown).
        Focus (invariant 12): ``pack_forget`` does not move Tk's focus, so the widget
        last focused in the hidden module is remembered and the shown module's own
        one restored (else its frame). Tk ignores ``focus_set`` on unmapped windows,
        so the geometry is applied first.

        Raises:
            KeyError: Unknown *key*.
            RuntimeError: Called while a module is being built.
        """
        self._refuse_during_build("show")
        slot = self.slots[key]
        current = self.slots[self.active_key] if self.active_key not in (None, key) else None
        if current is not None:
            current.files_state = context_state()  # before a new module configures its own
        if slot.state == SLOT_NEW:
            self._build(slot)
        if current is not None:
            self._hide(current)
        if slot.files_state is not None:
            restore_context_state(slot.files_state)
        slot.frame.pack(fill="both", expand=True)
        self.active_key = key
        self.module_bar.set_selected(key)
        self.refresh_menu(slot)
        self.tk_root.title(f"{self.product} – {slot.label}")
        self.tk_root.update_idletasks()  # Tk ignores focus on unmapped windows
        target = slot.last_focus if slot.last_focus is not None and _alive(slot.last_focus) else slot.frame
        target.focus_set()
        return slot.window

    def set_theme(self, theme_key: str) -> None:
        """Switch the window's one theme: root and ttk, menu bar, chrome, then every built module.

        Every built module gets ``apply_theme`` even if an earlier one raises, and
        ``on_theme_changed`` is told even then (the window's theme did change); the first
        error, of a module or of the callback, is re-raised afterwards (nothing is swallowed).
        """
        self._shell.apply_theme(theme_key)  # background, title bar and ttk (apply_window_theme)
        self.menu_bar.refresh_theme(theme_key)
        first_error: Exception | None = None
        for slot in self.slots.values():
            if slot.state == SLOT_BUILT and slot.window is not None:
                try:
                    slot.window.apply_theme(theme_key)
                except Exception as error:  # noqa: BLE001 - re-raised below after all modules
                    LOG.exception("Modul %s: Theme-Wechsel fehlgeschlagen", slot.key)
                    first_error = first_error or error
        if self._on_theme_changed is not None:
            try:
                self._on_theme_changed(theme_key)
            except Exception as error:  # noqa: BLE001 - re-raised below like a module's error
                LOG.exception("Theme-Wechsel melden fehlgeschlagen")
                first_error = first_error or error
        if first_error is not None:
            raise first_error

    def refresh_menu(self, slot: ModuleSlot) -> None:
        """Show *slot*'s menu definitions if it is active (host definitions if it has none)."""
        if slot.is_active():
            self.menu_bar.set_definitions(slot.menu_definitions or self._host_definitions())

    def close(self) -> bool:
        """Close the window through the shell's close path (invariant 7); ``True`` if it closed."""
        self._refuse_during_build("close")
        self._shell._handle_close()
        return not _alive(self.tk_root)

    def run(self) -> None:
        """Start the Tk event loop (the host runs it; embedded modules never do)."""
        self.tk_root.mainloop()

    # ── internals ───────────────────────────────────────────────────────────────

    def _refuse_during_build(self, action: str) -> None:
        """Raise ``RuntimeError`` if a module is being built (re-entrancy rule)."""
        if self._building is not None:
            raise RuntimeError(f"ModuleHost.{action} while module {self._building.key!r} is being built")

    def _module_options(self) -> list[SegmentOption]:
        """Module bar entries; the first nine name their ``Alt`` key in the tooltip."""
        options = []
        for index, slot in enumerate(self.slots.values(), start=1):
            hint = f"Alt+{index}" if index <= SWITCH_KEY_COUNT else None
            options.append(SegmentOption(slot.key, slot.label, hint))
        return options

    def _show_nth(self, number: int) -> EventResult | None:
        """Handler of ``Alt+<number>``: show the module at that position, if there is one."""
        keys = list(self.slots)
        if number > len(keys):
            return None
        self.show(keys[number - 1])
        return EventResult.HANDLED

    def _host_definitions(self) -> tuple:
        """Menus while no module offers its own: Datei with the hub settings and "Beenden", Ansicht with the themes."""
        quit_item = MenuItem(type="command", label="Beenden", command=self.close)
        return build_standard_menu_definitions(
            file_section=section_spec("file", lambda: [*self.settings_menu_items(), quit_item]),
            view_section=section_spec("view", lambda: theme_menu_items(self.theme_key, self.set_theme)),
        )

    def _hide(self, slot: ModuleSlot) -> None:
        """Remember the focus widget inside *slot* and unpack its frame."""
        focused = self.tk_root.focus_lastfor()
        if focused is not None and _is_inside(focused, slot.frame):
            slot.last_focus = focused
        slot.frame.pack_forget()

    def _build(self, slot: ModuleSlot) -> None:
        """Build one module; a failure is isolated and its leftovers removed (invariant 2)."""
        slot.frame = widgets.Frame(self._container)
        before = context_state()
        self._building = slot
        try:
            with building(slot):
                slot.factory()
            if slot.window is None:
                raise RuntimeError("Die Modul-Fabrik hat kein BwBaseWindow gebaut.")
        except Exception as error:  # noqa: BLE001 - isolating a failing module is the point
            LOG.exception("Modul %s konnte nicht aufgebaut werden", slot.key)
            restore_context_state(before)  # a half-configured files context does not stay
            self._discard(slot, error)
            return
        finally:
            self._building = None
        slot.files_state = context_state()
        slot.state = SLOT_BUILT

    def _discard(self, slot: ModuleSlot, error: Exception) -> None:
        """Drop a half-built module and show the German error in its place."""
        for binder in list(slot.binders):
            binder.dispose()
        slot.binders.clear()
        slot.frame.destroy()
        slot.window, slot.menu_definitions, slot.on_close = None, (), None
        slot.frame = widgets.Frame(self._container)
        message = f"Das Modul „{slot.label}“ konnte nicht geladen werden:\n{error}"
        widgets.Label(slot.frame, text=message, justify="left").pack(padx=24, pady=24, anchor="nw")
        slot.state = SLOT_FAILED

    def _modules_agree_to_close(self) -> bool:
        """Ask every built module in order, then the hub; the first "no" cancels the close (invariant 7)."""
        for slot in self.slots.values():
            if slot.state == SLOT_BUILT and slot.on_close is not None and slot.on_close() is False:
                return False
        return self._on_hub_close is None or self._on_hub_close() is not False
