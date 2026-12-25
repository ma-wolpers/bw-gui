# ModuleHost contract (draft)

> **Status: draft, not binding yet.** Written before any code, as the Schulpilot plan
> requires (Stufe 1). It becomes binding after a spike with two demo apps has confirmed
> the mechanics (go/no-go) and the user has approved it. Until then no app depends on it.
> The spike ran on 2026-12-25 (Schulpilot `spikes/module_host/`): **go** for the
> mechanics; its findings are folded in below (invariants 2, 10, 12). User approval is
> still open.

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
4. **Process-wide setup belongs to the host.** Logging, `faulthandler`, `atexit` and
   `bw_gui.files.configure_app` run once, in the host. An embedded module does none of
   it. (Today Kartograph's `app.main` sets up `faulthandler`; that moves to its
   standalone entry.)
5. **Theme.** One window has one theme. The host decides it and applies it to every
   built module; an embedded module does not store its own theme choice. Standalone,
   everything stays as today.
6. **Settings.** Each app keeps its own settings files and dialogs.
7. **Closing.** On window close the host asks every *built* module's `on_close`, in
   module order. The first "no" cancels the whole close; nothing is destroyed before
   all modules agreed.
8. **Menus.** The menu bar shows the active module's sections plus the host's shared
   entries (Datei: "Einstellungen" of the active module, "Beenden" of the host; Ansicht:
   theme radios of the host). The title is "Schulpilot – <Modul>".
9. **Shortcuts: one active module.** A new gate "module active" joins the mode,
   dialog, offline and text-input gates of `WindowShortcutBinder` and
   `ApplicationShortcutBinder`:
   - definitions of a hidden module never fire (window and application binders);
   - conflicts are checked per module plus the host's own definitions, so two modules
     may both bind `Ctrl+Z`, but a module may not take a key the host reserves for
     switching modules;
   - `Ctrl+Z`/`Ctrl+Y` therefore undo only in the active module.
10. **Overlays** stay interpreter-wide: an open modal dialog of any module blocks the
    shortcuts of all modules and of the host. The block is Tk's grab (keys go to the
    popup, whose widgets do not carry the window tag), exactly as standalone; binders do
    not block `GLOBAL` definitions themselves. Application shortcuts therefore still run
    inside a popup (today's semantics), limited to the active module.
11. **Enforcement comes last.** Guards (e.g. "no `tk_root.title` in app code") are added
    only after all four apps have been migrated, so no app is blocked midway.
12. **Focus follows the active module.** `pack_forget` does not move Tk's focus, so the
    host remembers each module's last focused widget (`focus_lastfor`) when hiding it and
    restores it when showing it again (else the module frame). Tk ignores `focus_set` on
    unmapped windows: the host applies the geometry (`update_idletasks`) first. Keyboard
    focus never stays inside a hidden module.

## Implementation seams (from the spike)

- `BwBaseWindow.__init__` stays the one place that merges the menu sections. Embedded,
  only three constructor calls change: the shell (no title/geometry/protocol; theme and
  close go to the host), the menu bar (definitions handed to the host, which swaps them
  into its one `CustomMenuBar` via `set_definitions`) and the content frame (the host's
  module frame). The root is adopted (`TkRootHost(root=...)`). The mode is read from a
  module slot the host sets while building, so app constructors keep their signatures.
  Theme radios of an embedded module switch the host's theme.
- The module gate needs only `handle` and `_peer_definitions` of both binder kinds; the
  key channel is unchanged. A binder finds its module through its window or the slot
  being built.
- Tests that create a second Tk root in one process use `create_tk_root` (Tcl init race).

## Spike (before the contract becomes binding)

Two demo apps, each a `BwBaseWindow` subclass with a menu, a text field, a modal
dialog and the same `Ctrl+Z` binding, embedded in one host window. Go if all hold:

- both run standalone unchanged;
- embedded, switching keeps each module's text and undo history;
- `Ctrl+Z` reaches only the active module; no `ValueError` at bind time;
- a modal dialog of module A blocks module B's and the host's shortcuts;
- closing asks both modules; a "no" from B keeps the window and A untouched;
- a module whose `build_content` raises shows the error and leaves the other usable;
- `theme_audit` finds no system colours after a theme switch in both modules.
