# ModuleHost contract

> **Status: binding since 2026-12-25.** Written before any code, as the Schulpilot plan
> requires (Stufe 1). The spike (Schulpilot `spikes/module_host/`) gave **go** for the
> mechanics; its findings are folded in below (invariants 2, 10, 12). Implemented in
> `bw_gui.hosting.ModuleHost`, tested in `tests/test_module_host.py`.

A `ModuleHost` shows several bw-gui apps ("modules") in **one** window and one Tk
interpreter, for example Korrektor and Kartograph inside Schulpilot. Every app keeps
running on its own as a normal `BwBaseWindow`; embedded, the same window class builds
into a frame the host gives it.

## Findings in the current code (2026-12-24)

These are the places that assume "one window = one app" today. Each invariant below
answers one of them.

| Place | Assumption today | Consequence when embedded |
|---|---|---|
| `BwBaseWindow.__init__` | creates its own root (`TkRootHost`), shell (title, geometry, `WM_DELETE_WINDOW`, theme) and `CustomMenuBar` | an embedded app must get a parent frame, a menu sink and a shell facade from the host instead |
| `WindowShortcutBinder` | all binders on one toplevel share one key channel and one **conflict universe** (`_TagScopes`, `_peer_definitions`) | two modules that both bind `Ctrl+Z` raise `ValueError` at bind time |
| `ApplicationShortcutBinder` | fires in every toplevel of the interpreter | a hidden module's app shortcuts would still fire |
| overlay stack | one stack per interpreter | shared by all modules (a modal dialog of one module blocks all; intended) |
| theme | ambient and process-wide (`configure_ttk_theme` sets the current theme) | one theme per window; the host owns it |
| apps | call `tk_root.title/protocol/geometry/state` and bind on the root directly (counted in the plan: Blattwerk 18, Kartograph 19, Korrektor 14, Kursplaner 11) | these calls must go through the `BwBaseWindow` API so the host can redirect them |

## Invariants

1. **Lifecycle.** A module is built the first time it is shown and stays alive while
   the user switches to another module (state, undo history and open files survive a
   switch). There is no unload during a session.
2. **Build failures are isolated.** If building a module raises, the host shows a
   German error in that module's area and logs the traceback; the other modules keep
   working. A half-built module is discarded, never shown, and every shortcut binder it
   already registered is disposed (the host tracks them per module); otherwise its
   definitions would keep firing and blocking keys.
3. **One window class, two modes.** `BwBaseWindow` runs standalone (as today) or
   embedded. Embedded, it builds through the existing hooks only: `build_content(frame)`
   into the host's frame, `build_menu()` into the host's menu bar. It never creates a
   root, never sets the window title, geometry or close protocol itself.
4. **Process-wide setup belongs to the host.** Logging, `faulthandler` and `atexit` run
   once, in the host. An embedded module does none of it. (Today Kartograph's
   `app.main` sets up `faulthandler`; that moves to its standalone entry.)
   **Exception: the `bw_gui.files` app context follows the active module.** App id,
   export kinds and export settings differ per app, and each app keeps storing its own
   export settings (invariant 6). So a module calls `configure_app` and
   `apply_export_settings` while it is built, exactly as standalone; the host saves
   that context (`files.context.context_state`) before it hides the module and
   restores it (`restore_context_state`) when it shows the module again. A failed build
   restores the context from before the build. An export reads its settings at its
   start and keeps them. GRENZE: work a *hidden* module starts in the background that
   reads the context later (none today) would see the active module's context.
5. **Theme.** One window has one theme. The host decides it and applies it to every
   built module; an embedded module does not store its own theme choice. The hub stores
   the window's theme: `ModuleHost(theme_key=…)` is the stored one, and
   `on_theme_changed(key)` reports every `set_theme` once all modules are themed (also if a
   module failed); the host itself stores nothing. Standalone, everything stays as today.
   The same holds for everything else Tk keeps once per interpreter, i.e. for the whole
   window: Tk scaling, theme intensity, reduce motion, the shared text field font
   (`BwTextFont`), the window geometry and options of the base ttk styles (`TButton`
   padding and the like). They form the one section „Darstellung“
   (`APPEARANCE_SETTINGS_CONTRACT.md`): embedded, `appearance_settings_section(embedded=True)`
   gives no fields, `BwBaseWindow.apply_appearance_settings`/`apply_text_font_settings` do
   nothing and `geometry_memory` is `None`. The hub shows the section in its own settings
   dialog (`ModuleHost(appearance=…, on_open_settings=…)`, Datei menu
   `<product>-Einstellungen` next to the module's „Einstellungen“) and applies it with
   `ModuleHost.apply_appearance_settings` to every module at once.
   Every style bw-gui defines (base styles, surfaces such as `Panel.TFrame`, named
   styles such as `Action.Primary.TButton`) comes from `configure_ttk_theme` only, also
   standalone (`THEME_CONTRACT.md`, "Style ownership"): an app that configured them with
   its own values recoloured every other module (Kartograph's surfaces and Kursplaner's
   `TButton` did until 2026-12-25). Apps pick a surface by name and let content styles
   derive from it; the invariant-11 guard catches every own value embedded,
   `bw_gui_style_overrides` standalone.
6. **Settings.** Each app keeps its own settings files and dialogs, without the
   window-wide fields of invariant 5 when embedded. The section „Löschfristen“ moves to
   the hub as soon as it passes `ModuleHost(retention_settings=…)`
   (`RETENTION_CONTRACT.md`, invariant 6).
7. **Closing.** On window close the host asks every *built* module's `on_close`, in
   module order, then the hub's own `ModuleHost(on_close=...)` (e.g. to store the window
   size). The first "no" cancels the whole close; nothing is destroyed before all of
   them agreed.
8. **Menus.** The menu bar shows the active module's sections plus the host's shared
   entries (Datei: "Einstellungen" of the active module, "Beenden" of the host; Ansicht:
   theme radios of the host). The title is "Schulpilot – <Modul>".
9. **Shortcuts: one active module.** A new gate "module active" joins the mode,
   dialog, offline and text-input gates of `WindowShortcutBinder` and
   `ApplicationShortcutBinder`:
   - definitions of a hidden module never fire (window and application binders);
   - conflicts are checked per module plus the host's own definitions, so two modules
     may both bind `Ctrl+Z`, but a module may not take a key the host reserves for
     switching modules: `Alt+1` … `Alt+9`, reserved from the start (`Ctrl+1` … `Ctrl+9`
     stay with the apps: Blattwerk's views, Korrektor's Abhakeliste);
   - `Ctrl+Z`/`Ctrl+Y` therefore undo only in the active module;
   - a binder's module is decided once, when it is created: the window's slot, else the
     slot whose frame contains the anchor widget, else the slot being built; otherwise
     it is a host binder. GRENZE: an application binder an app creates *after* its build
     on the bare root (not on its window) counts as a host binder, so it stays active
     while its module is hidden; apps create binders while building or anchor them on
     their window.
10. **Overlays** stay interpreter-wide: an open modal dialog of any module blocks the
    shortcuts of all modules and of the host. The block is Tk's grab (keys go to the
    popup, whose widgets do not carry the window tag), exactly as standalone; binders do
    not block `GLOBAL` definitions themselves. Application shortcuts therefore still run
    inside a popup (today's semantics), limited to the active module.
11. **Enforcement comes last.** Guards are added only after all four apps have been
    migrated, so no app is blocked midway. The guard is behavioural, not a source scan
    (apps may set window-wide state standalone, behind `is_embedded`, which a scan cannot
    tell apart): each app's `gui_module` test takes `bw_gui.testing.window_state`
    `window_wide_state(root)` before and after building and showing its module in a
    `ModuleHost` and asserts `changed_window_wide_state` is empty (invariants 4 and 5).
12. **Focus follows the active module.** `pack_forget` does not move Tk's focus, so the
    host remembers each module's last focused widget (`focus_lastfor`) when hiding it and
    restores it when showing it again (else the module frame). Tk ignores `focus_set` on
    unmapped windows: the host applies the geometry (`update_idletasks`) first. Keyboard
    focus never stays inside a hidden module.
13. **No re-entrancy during a build.** `show`, `add_module` and `close` raise
    `RuntimeError` while a module is being built; inside a module's build that error
    makes the build fail (invariant 2). A module never switches the window from its
    constructor.
14. **Errors in theme switches surface.** `set_theme` calls `apply_theme` of every built
    module even if one raises, then re-raises the first error; a module's `on_close`
    that raises aborts the close (nothing is destroyed).

## Implementation

- `bw_gui.hosting.ModuleHost` (top layer; nothing in bw-gui imports it): root, shell
  (`TkinterAppShell`: title, geometry, close protocol, theme), one `CustomMenuBar`, the
  module bar (`SegmentedButtons`), `add_module`, `show`, `set_theme`, `close`, `run`.
- `bw_gui.runtime._module_slot`: `ModuleSlot`, the ambient "slot being built",
  `module_of`, the conflict rule and the two stand-ins `EmbeddedShell` and `MenuSink`.
  It knows the host only through the small `ModuleHostLike` protocol.
- `BwBaseWindow.__init__` stays the one place that merges the menu sections. Embedded,
  only three constructor steps change: the shell (`EmbeddedShell`: no
  title/geometry/protocol; theme and close go to the host), the menu bar (`MenuSink`:
  definitions handed to the slot, `build`/`set_definitions` refresh the host bar while
  the module is active) and the content frame (the slot's frame). The root is adopted.
  App constructors keep their signatures. `apply_theme` with a key other than the
  host's switches the host; `run` raises.
- Window API for the app migration (step 1.2, so apps stop touching the root):
  `geometry_memory(load=, save=, enabled=)` (`None` embedded; standalone a
  `WindowGeometryMemory`, see `APPEARANCE_SETTINGS_CONTRACT.md`) for "remember the
  window size". `is_embedded` for the few other things the host owns:
  the window icon, the first placement on the screen and storing a theme choice as
  the app's own. Process-wide setup (e.g. the Windows AppUserModelID) moves into the
  app's standalone entry instead of being skipped behind this check (invariant 4).
- Program symbol: `BwBaseWindow(icon=path)` shows it standalone and ignores it
  embedded; `ModuleHost(icon=path)` shows the hub's. `configure_process_identity(id)`
  (`runtime/window_icon.py`) belongs in the standalone entry (invariant 4), never in
  a `gui_module`.
- The module gate sits in `_ShortcutScope.handle` and the window/application
  `_peer_definitions`; the key channel is unchanged (`KEYBINDING_CONTRACT.md`, "Binders").
- `theme_menu_items(active, select)` (`runtime/base_window.py`) is the one builder of
  the theme radios, used by `BwBaseWindow` and by the host's menus for a module without
  definitions of its own (failed build).
- Tests that create a second Tk root in one process use `create_tk_root` (Tcl init race).

## Spike (done 2026-12-25: go)

Two demo apps, each a `BwBaseWindow` subclass with a menu, a text field, a modal
dialog and the same `Ctrl+Z` binding, embedded in one host window. Go if all hold:

- both run standalone unchanged;
- embedded, switching keeps each module's text and undo history;
- `Ctrl+Z` reaches only the active module; no `ValueError` at bind time;
- a modal dialog of module A blocks module B's and the host's shortcuts;
- closing asks both modules; a "no" from B keeps the window and A untouched;
- a module whose `build_content` raises shows the error and leaves the other usable;
- `theme_audit` finds no system colours after a theme switch in both modules.
