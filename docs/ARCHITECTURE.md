# bw-gui Architecture — The Six Principles

These six principles govern every design decision in bw-gui and every use of it
by consumer programs.  All current code was written against them; all future
changes should be evaluated against them.

---

## The Six Principles

### A — bw-gui is the only entity that knows about colours

Consumer programs never construct colour strings, call `get_theme()` to extract
raw hex values, or maintain their own colour variables.  All colour values live
inside bw-gui and are applied by bw-gui.

The theme registry, the colour math, and every shade derivation (mix, contrast,
tinting) are bw-gui internals.  Consumers only name *what* they want to colour
and *how intensely* — never *what colour* that produces.

### B — Programs express intent; the framework acts

A program says *what it wants* — "a canvas that belongs to the theme", "an icon
button tinted for Hospitation" — and bw-gui decides what that looks like and
applies it.  No colour math, no dark/light branching, no `style.configure()` for
colour properties in consumer code.

The public API (`theme_canvas`, `tinted_color`, `icon_button`, …) is an
*intent vocabulary*, not a colour toolkit.

### C — The theme is ambient

The current active theme is tracked globally inside bw-gui.  After
`configure_ttk_theme(root, theme_key)` is called, every subsequent utility call
resolves the correct theme automatically — no `theme_key` argument is passed
around.  Consumer overrides of `apply_theme()` call bw-gui utilities with no
arguments:

```python
def apply_theme(self, theme_key: str) -> None:
    super().apply_theme(theme_key)
    configure_ttk_theme(self.tk_root, theme_key)   # sets global
    theme_canvas(self._map_canvas)                  # no argument needed
    theme_text(self._notes_editor)                  # no argument needed
```

Passing `theme_key` to utility calls from consumer code is a code smell: the
consumer has no independent theme knowledge that bw-gui lacks.

### D — Composite widgets are the right abstraction level

When creating a widget requires: creating it, coloring it, and re-applying that
color on every theme switch — that is a *composite widget* and belongs in bw-gui.

`icon_button` is the model: the consumer provides `photo_image`, `command`, and
optional `color_tint`; bw-gui handles pixel recoloring, registration, and
automatic re-recoloring on every future theme switch.  The consumer does zero
color work, forever.

### E — bw-gui is the only entity that knows Tk's keyboard semantics

bw-gui primitives are semantic contracts, not a 1:1 pass-through of the Tk API.
Consumer programs never see Tk binding strings or `"break"`, never interpret
`event.state`/`keysym`/`char` bits and never decide themselves whether a held
modifier blocks a shortcut; shortcuts are `KeySpec`s, handlers return `EventResult`. Those rules differ per Tk backend (the Windows NumLock bit is Alt's bit
on X11) and live in the keybinding contract. See
[KEYBINDING_CONTRACT.md](KEYBINDING_CONTRACT.md). If an app needs Tk knowledge the
contract does not offer, the contract is extended; no local helper is written.

### F — bw-gui is the only entity that touches the file system

App code does not touch the file system itself. Opening, reading, writing, moving,
deleting, temp files, external programs, third-party readers and writers, queries and
the app's own location all go through `bw_gui.files` (Tk-free; it never imports
`tkinter`). The rules that differ per platform (Windows share modes and lock retries,
atomic replace, hidden and read-only attributes, the Explorer command line) live there
once. Errors are `FileServiceError` subclasses, never `OSError`; an app core never
imports `bw_gui` and reaches files only through its own ports, implemented in the app's
adapter layer on top of `bw_gui.files`. See
[FILE_SERVICE_CONTRACT.md](FILE_SERVICE_CONTRACT.md).

Role-based exceptions (worded the same in the guard):

1. `bw_gui/files/` itself.
2. **Pre-bw_gui bootstrap:** entry scripts and `bw_libs/`. Their error logs must work
   when `bw_gui` cannot be imported at all.
3. `tests/`.
4. Bundled assets, read-only, only through `AssetRoot`. `__file__` is allowed only as
   the anchor of `AssetRoot(__file__, ...)` (the guard does not count it there) and in
   the bootstrap.

`bw_gui.testing.filesystem_guard` checks this in every app
(`tests/test_no_raw_file_io.py`, stage A = handles and mutation, stage B = queries).

---

## Anti-Patterns

These patterns violate the principles above.  If you spot them in consumer code,
refactor them.

| Anti-pattern | Principle violated | Correct replacement |
|---|---|---|
| `theme = get_theme(key); widget.configure(bg=theme["bg_surface"])` | A, C | `theme_canvas(widget)` |
| `color = mix_hex(theme["bg_panel"], "#7C3AED", 0.70)` | A, B | `tinted_color("#7C3AED", degree=0.70)` |
| `configure(bg=theme["bg_main"])` in `apply_theme()` | A | `apply_window_theme(self)` |
| `style.lookup("MyStyle.TButton", "background")` to read a colour | A | read from theme contract instead |
| `configure_ttk_theme(root, theme_key)` where `theme_key` comes from a non-framework caller | C | only the framework calls this; consumers call `apply_theme()` |
| `icon_photo = recolor(base_photo, fg_hex)` in consumer code | D | `icon_button(parent, base_photo, command, color_tint=seed)` |
| `if event.state & 0x0008:` ("Alt held") in consumer code | E | exact `KeySpec` matching in the binders |
| `self.bind_all("<Control-z>", ...)` / `widget.bind("<Up>", ...)` | E | `ApplicationShortcutBinder`/`WindowShortcutBinder`/`WidgetShortcutBinder` with `KeySpec` |
| `return "break"` in a handler | E | `return EventResult.HANDLED` |
| `widgets.Checkbutton(...)` / `menu.add_checkbutton(...)` in consumer code | B, D | `Checkbox` (staged, effective on submit) or `Switch` (immediate effect), see [TOGGLE_CONTRACT.md](TOGGLE_CONTRACT.md) |
| several `widgets.Radiobutton(...)` for one exclusive choice in consumer code | D | `RadioGroup` (staged, effective on submit), see [TOGGLE_CONTRACT.md](TOGGLE_CONTRACT.md) |
| `path.write_text(...)` / `open(path, "w")` / `os.replace(tmp, path)` in app code | F | `files.atomic_write_text` / `atomic_output_path` (temp in the target folder, `fsync`, replace) |
| `path.exists()` / `glob` / `stat` in app code | F | `files.query` (`exists`, `find_files`, `file_entry`); in an app core a port |
| `except OSError:` around a `bw_gui.files` call | F | `except FileServiceError` (or a subclass); the guard flags it as `dead_oserror_handler` |
| `subprocess.run(...)` / `os.startfile(...)` in app code | F | `files.run_program` / `open_with_default_app` |

---

## Why This Matters

- **Consumer programs are immune to theme system changes.**  If bw-gui changes
  how a dark theme computes its surface colour, no consumer code breaks — it
  already delegated that decision.

- **Colour expertise stays in one place.**  There is no risk of two programs
  computing "the same" colour differently.  A bug in hospitation tinting is fixed
  in one location and fixed for all programs.

- **The category of "theme switch forgot to recolor X" bugs is eliminated.**
  Because bw-gui owns the recoloring, it recolors everything it knows about on
  every switch — including icon buttons registered via `icon_button()`.

---

## Relationship to Public API

Every function in `bw_gui.theming` that accepts `theme_key=None` resolves from
the global current theme by default.  Pass an explicit key only inside bw-gui
internals (e.g. `configure_ttk_theme` itself) or in test code that exercises
specific themes in isolation.

Functions removed from `__all__` (`mix_hex`, `contrast_text_color`,
`is_dark_color`, `relative_luminance`) remain as private bw-gui internals.
Consumer code must not import them directly — their signatures and behavior are
not part of the public contract.

---

## Internal module layout (maintainers)

Files stay below 300 lines of code (docstrings, comments, blank lines and imports
not counted). The check is automated: `bw_gui.testing.line_limits` counts exactly these
executable lines for every touched Python source file (`python -m
bw_gui.testing.line_limits --repo .`), and consumer repos reuse the same module. Test
files are exempt (`is_test_file`: below a `tests`/`test` directory, `test_*.py`,
`*_test.py`, `conftest.py`). Pure
data modules carry the header comment `# line-limit: data-only` (refused if the file
defines functions or classes). Justified exceptions are listed below under
"Line-limit exceptions". A function that is long by necessity stays whole and is marked
`# GRENZE(dateigroesse): long by necessity` (shared marker for accepted limitations
across all projects; open items use `BAUSTELLE:`). Larger units are split by responsibility and the original module
re-exports the moved names, so import paths stay stable:

| Module | Responsibility |
|---|---|
| `theming/_theme_manager.py` | theme registry, intensity, current (ambient) theme, tinting; re-exports the two below |
| `theming/_color_math.py` | pure color math (`_mix`, luminance, contrast) |
| `theming/_ttk_theme.py` | `configure_ttk_theme` (ttk style catalog) |
| `theming/_button_styles.py` | button family (`TButton` neutral, `Action.Tinted`, intents with disabled state, `Dialog.*` size step, `Tile`/`SelectedTile`, both also as `Row.*` for lines of text) and `configure_tinted_button_style` on `tinted_color` |
| `theming/_surfaces.py` | surfaces: surface colours, transparent content styles, `surface_of`, derived styles per interpreter (`THEME_CONTRACT.md`, "Surfaces") |
| `runtime/_surface_widgets.py` | the surface-aware primitives `Label`, `Checkbutton`, `Radiobutton`, `Frame`, `Labelframe` of `bw_gui.runtime.widgets` |
| `theming/_icons.py` | drawn icons on ttk buttons: masks from `assets/icons`, coloured per style state, recoloured on theme switch (`ICON_CONTRACT.md`) |
| `theming/_ttk_baseline.py` | ttk baseline: root style, replaced clam state maps, base styles bw-gui did not cover (`THEME_CONTRACT.md`, "ttk baseline") |
| `widgets/radio_group.py`, `widgets/_exact_space.py` | `RadioGroup` (one exclusive choice); exact-modifier Space rule shared with `Checkbox`/`Switch` |
| `theming/_toggle_assets.py`, `_toggle_styles.py`, `_png_codec.py` | Checkbox/Switch indicator images and ttk elements (see `TOGGLE_CONTRACT.md`) |
| `menu/custom_menu_bar.py` | `CustomMenuBar`: strip, sections, Alt letters; owns a `MenuPopupStack` |
| `menu/context_menu.py` | `show_context_menu`, `ContextMenu`: the same popups at a point ([CONTEXT_MENU_CONTRACT.md](CONTEXT_MENU_CONTRACT.md)); owns a `MenuPopupStack` |
| `menu/_menu_rows.py` | what the rows of a popup look like: labels, glyphs, letter column, colours |
| `menu/_menu_popups.py` | `MenuPopupStack`: open popups, what their rows do, description flyouts, keyboard navigation; knows no strip; at most one stack per interpreter is open |
| `menu/_menu_focus.py` | `MenuFocusWatch`: closes a menu on a click or focus elsewhere; owned by the stack |
| `menu/_menu_mnemonics.py` | pure mnemonic rules: normalisation, subtree search with uniqueness check, right-aligned letter column (no Tk) |
| `menu/_toggle_glyphs.py`, `native_toggles.py` | binary menu entries (glyphs, click resolution, native-menu helpers) |
| `contracts/key_spec.py`, `key_event.py`, `events.py`, `subscription.py` | semantic keyboard contract (no Tk) |
| `shortcuts/label_formatter.py`, `shortcuts/overview.py` | how keys are shown to the user: names, hints, and the lines of a shortcut overview (no Tk; `KEYBINDING_CONTRACT.md`, "Display") |
| `runtime/_key_channel.py`, `key_router.py`, `shortcuts.py`, `widget_keys.py`, `text_input.py`, `_tk_identity.py` | keyboard dispatch; see `KEYBINDING_CONTRACT.md` |
| `hosting/module_host.py` | `ModuleHost`: several `BwBaseWindow` apps as modules of one window (top layer, imported by nothing in bw-gui; `MODULE_HOST_CONTRACT.md`) |
| `runtime/_module_slot.py` | what `BwBaseWindow` and the binders know of a host: `ModuleSlot`, the slot being built, `module_of`, conflict rule, `EmbeddedShell`, `MenuSink` (host only via the `ModuleHostLike` protocol) |
| `contracts/screen_geometry.py` | pure screen geometry (monitor selection, overlay placement, clamping); no Tk |
| `contracts/multicursor.py`, `multicursor_history.py`; `runtime/multicursor.py`, `multicursor_text.py`, `multicursor_view.py` | several cursors in a `Text`: pure model and cursor history, then Tk adapter, drawing and controller (`MULTICURSOR_CONTRACT.md`) |
| `runtime/_win_monitors.py` | the only Win32 monitor-geometry adapter |
| `runtime/window_icon.py` | the only adapter for a window's program symbol (Tk `iconbitmap` + WinAPI small/big icon) and the process's AppUserModelID; `BwBaseWindow(icon=)` / `ModuleHost(icon=)` call it, embedded modules never |
| `runtime/clipboard.py` | the only clipboard adapter: `TextClipboard` protocol, `TkTextClipboard` (system clipboard), `MemoryTextClipboard` (tests never touch the real clipboard) |
| `runtime/idle_preload.py` | optional warm-up (deferred imports) once the user is idle: one queue per interpreter on `user_idle_ms`, each key once, one task per check (`IDLE_PRELOAD_CONTRACT.md`) |
| `runtime/window_geometry_memory.py` | „Fenstergröße merken“: `WindowGeometryMemory` (restore only a geometry visible on a monitor, debounced tracking, `flush`), `geometry_is_visible`; see `APPEARANCE_SETTINGS_CONTRACT.md` |
| `runtime/screen_placement.py` | Tk side of placement (`get_monitor_info`, `new_overlay_window` = hidden-until-placed overlays, `place_overlay_now`); see `SCREEN_PLACEMENT_CONTRACT.md` |
| `testing/line_limits.py` | 300-executable-line check shared by all repos (counting rule, data-only marker, exception section) |
| `runtime/idle_render.py` | `IdleRenderScheduler`: change-driven rendering, one render per idle cycle, cancelled with its owner |
| `widgets/doc_inline_images.py` | pictures in doc text lines (`ImageRun`): baseline alignment, redraw on theme/size/width; the app draws, bw-gui places |
| `widgets/canvas_item_pool.py` | `CanvasItemPool`: reusable canvas items that send Tk only differences |
| `widgets/canvas_shapes.py` | rounded rectangles (`rounded_rect_points`, `create_rounded_rectangle`) |
| `widgets/card_board/` | `CardBoard` (`_board.py`), Tk-free model/layout/navigation (`_model.py`, `_layout.py`, `_navigation.py`) and renderer; see `CARD_BOARD_CONTRACT.md` |
| `widgets/canvas_text_editor.py` | `CanvasTextEditor`: text field over a spot of a canvas, as a field in a box (CardBoard) or as text on the page (`CanvasTextLook`); see `CANVAS_TEXT_EDITOR_CONTRACT.md` |
| `widgets/suggestion_popup.py` | `SuggestionPopup`: suggestions beside a text field that keeps the focus; no keys of its own; see `SUGGESTION_POPUP_CONTRACT.md` |
| `contracts/oriented_box.py`, `widgets/transform_frame.py` | frame with grips around a selected canvas object: pure geometry of a turned box and its drags, then drawing and hit test; see `TRANSFORM_FRAME_CONTRACT.md` |
| `contracts/tool_bar.py` | `ToolBarModel`: slots, faces, selections and pinned drawer of a tool bar, without Tk; see `TOOL_BAR_CONTRACT.md` |
| `widgets/tool_bar/` | `ToolBar` (`_bar.py`), the tile every view uses (`_tile.py`), look and use of an item (`_tools.py`), drawers and toolbox (`_drawers.py`: which is open, `_drawer_body.py`, `_toolbox.py`, `_parts.py`: content, `_floating.py`: the window and when it closes by itself); see `TOOL_BAR_CONTRACT.md` |
| `widgets/data_grid/` | `DataGrid` (`_grid.py`), regions (`_region.py`), Tk-free layout/visibility/clipping (`_model.py`); see `DATA_GRID_CONTRACT.md` |
| `testing/hub_guards.py` | hub-model guards for embedded apps: a public entry imports without Tk (fresh interpreter), the app never imports its hub (AST, uses `_source_index`) |
| `testing/tcl_calls.py` | `count_tcl_calls`: deterministic Tcl-call budgets for tests and benchmarks |
| `testing/theme_audit.py` | `audit_theme`: every clam/system colour and every unset colour option in a widget tree, per style, option and state |
| `testing/window_state.py` | `window_wide_state`/`changed_window_wide_state`: snapshot of what Tk keeps once per interpreter (ttk theme, every bw-gui style, scaling, text font, root handlers, icon) for the `ModuleHost` guard "building a module leaves the window alone" (contract invariant 11); `bw_gui_style_overrides`: the same for an app's standalone theme function (THEME_CONTRACT "Style ownership"); style names recorded from `_configure_styles` in a hidden interpreter (`bw_gui_style_names`), no list by hand |
| `testing/tk_root.py` | `create_tk_root`: the one rule for real Tk roots in tests (retry the init race, skip only without a display); `default_root`: a second root as Tk's default root for a block, never leaving a destroyed one behind |
| `testing/_source_index.py` | the one file walker, read rule (`utf-8-sig`), result key and parse cache (by content) of all AST guards (`tk_usage_guard`, `tk_state_guard`, `checkbutton_guard`, `scrollbar_guard`, `filesystem_guard`); cached trees are read-only |
| `testing/filesystem_guard.py`, `_filesystem_rules.py` | file-system guard (scanner, API, report CLI; binding stages `STAGE_A`/`STAGE_B`, audit-only `AUDIT`, `exclude_dirs` for exception folders) and its rule tables (qualified calls, `pathlib` methods with arity, writer libraries, Win32 file APIs); baseline in `FILESYSTEM_INVENTORY.md` |
| `testing/_filesystem_names.py` | import-alias and qualified-name resolution shared by the guard and its error checks |
| `testing/_filesystem_error_checks.py` | `expected_errors` (calls `files.check_expected_errors` itself, no second rule), `dead_oserror_handler` (F7) and the `AssetRoot(__file__)` exemption |
| `files/errors.py` | Tk-free file layer (`FILE_SERVICE_CONTRACT.md`): `FileServiceError` family (no `OSError` subclass) and the one `OSError` translation `to_file_service_error`; read-only vs. locked told apart by attribute |
| `files/_platform_share.py` | with `_platform_ops` the only Win32/ctypes file adapter: reading with delete sharing (`open_for_reading`, `read_file`) and the POSIX replace (`replace_file`), so a reader never blocks a writer |
| `files/_lock_retry.py` | the one short retry while a file is locked (4 × 0.25 s) for publishing, `move`, `delete_file` and exports |
| `files/_platform_ops.py` | with `_platform_share` the only Win32/ctypes file adapter (own `kernel32` binding): no-replace rename, exclusive create, times, attributes, `set_hidden`, write protection, lock probe, `access_failure`; moved up from Blattwerk `fs_ops`/`file_lock_probe_adapter` |
| `files/_cleanup.py` | the one cleanup rule of `files`: after success a failing removal is only logged, after a failure it becomes a note on the original exception |
| `files/paths.py`, `read.py`, `write.py`, `temp.py` | `AppPaths` (from `bw_libs/app_paths.py`); reading with explicit `tolerate` categories (replaces `safe_read.py`); `atomic_output_path` as the one atomic-write mechanism (hidden temp, `fsync`, `REPLACE`/`REFUSE`); self-cleaning `scratch_dir`/`scratch_file` |
| `files/metadata.py` | identity and metadata for apps that must recognise or reproduce a file (Blattwerk migration): `FileStatus` from one `stat`, `create_new_file`, times, creation time, attributes; only calls `_platform_ops` |
| `files/query.py`, `ops.py` | questions (`list_entries` on `os.scandir`, `file_entry`, `find_files`) and operations (`ensure_dir`, `delete_*`, `move`/`copy_file` with `REFUSE` as default) |
| `files/locks.py`, `assets.py`, `logs.py` | crash-safe process locks (byte lock from Blattwerk `process_locks`; the protocol stays there); `AssetRoot` for bundled read-only files (byte cache, never leaves its root); `rotating_handler` |
| `files/export_settings.py`, `context.py` | the one source of export setting keys, values and defaults (Tk-free normalization, frozen `ExportSettings`); app context (`configure_app`) and the snapshot swapped only by `apply_export_settings` |
| `files/_external_open.py` | the only place that starts other programs for files: `os.startfile`, Explorer reveal as the spike-verified command line, through the app's `ExternalOpener` |
| `files/process.py` | the one place apps run a program and wait for its output (`run_program`: timeout required, no console window, raw bytes, `ProgramTimeoutError`/`ExternalProgramError`) |
| `testing/external_open.py` | `RecordingOpener` and the autouse safety net `block_real_external_open` (tests never open a real viewer or Explorer; opt-in `live_open`) |
| `dialogs/_settings_enum.py` | enum fields of the settings dialog: combobox showing `enum_labels`, below it only the chosen option's `enum_hints` entry (full width); raw value and label kept in step both ways, trace removed with the widget |
| `dialogs/appearance_settings.py` | the one section „Darstellung“ of every program and hub (theme, intensity, scaling, text font, reduce motion, window geometry): fields, keys, defaults, `normalize_appearance_settings`, `apply_startup_scaling`; `theming/_motion.py` holds the process-wide reduce-motion flag (`APPEARANCE_SETTINGS_CONTRACT.md`) |
| `dialogs/retention_settings.py`, `retention_dialog.py` | the visible part of „Löschfristen“ (`RETENTION_CONTRACT.md`): section with keys and texts, defaults passed in by the owner of the rule; modal dialog returning `RetentionDecision`, nothing preselected, never deletes |
| `dialogs/export_settings.py`, `export_feedback.py` | built-in export settings fields (labels and option texts only; keys/values/defaults from `files/export_settings.py`) and the pure UI texts around an export |
| `testing/export_settings_check.py` | `check_export_settings_offered`: a PDF app offers both export settings keys |
| `files/export.py`, `_export_model.py` | `ExportService`: one pipeline per item (lock check before rendering, hidden temp, publish with retry, "Name (neu)" only under `alternate_name`), batches with name/duplicate/preflight rules, post-export action only after a committed PDF; frozen result model with the binding `status` table |

### Line-limit exceptions

None. Each entry reads ``- `path` — justification``; an entry without justification fails the check.
