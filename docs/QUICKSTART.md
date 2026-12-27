# Quickstart — bw-gui

## What is bw-gui?

bw-gui is a toolkit that gives your Python desktop program a working window straight
away — with a themed menubar, a color scheme switcher, dialog utilities, and keyboard
shortcut management — so you can focus on your program's content instead of building
all that window infrastructure yourself.

Without bw-gui you'd need to set up the Tk root window, configure its title, add a
menubar, wire up the close button, apply a color theme, make popups behave correctly,
and more. bw-gui does all of that for you. You just describe what's *in* your window.

---

## Getting `bw_gui` importable

bw-gui sits next to your program as a sibling checkout (`../bw-gui`, or
`../../bw-gui` for programs one level deeper such as Kartograph) and is
installed into the program's virtual environment as an **editable package**.
One line in `requirements.txt` does it:

```text
# requirements.txt of my_program
-e ../bw-gui
```

```text
Code/
  bw-gui/        ← the library (src/bw_gui)
  my_program/
    requirements.txt   ← "-e ../bw-gui"
    main.py
```

After `pip install -r requirements.txt`, `import bw_gui` works however the
program is launched, and edits in `../bw-gui` take effect without reinstalling.
`bw_gui.testing.import_source.assert_bw_gui_from_sibling(repo_root)` checks in
your tests that the installation really points to the sibling checkout.

**Why not a path bootstrap?** Programs used to copy a `bw_libs/` folder whose
`ensure_bw_gui_on_path()` put `../bw-gui/src` on `sys.path`. When a hub shows
several programs in one process (Schulpilot), identically named copies shadow
each other, so the installed package is the only source. Blattwerk, Korrektor,
Kursplaner and Kartograph have switched; Bildschnitt, Mappenblick, Namenfit and
Merkweiser still carry `bw_libs/` and keep working until they switch too (its
copies must stay identical, see `tests/test_consumer_bw_libs_in_sync.py`). Both
ways load only the sibling checkout, never a `bw-gui/` copy inside the program
folder (a leftover of the old submodule setup).

One file context per process: `bw_gui.files.configure_app` is process-wide, a
host switches it per module (`docs/FILE_SERVICE_CONTRACT.md`, single-process
assumption; `docs/MODULE_HOST_CONTRACT.md`).

---

## How bw-gui works — the core idea

bw-gui gives you a **base window class** called `BwBaseWindow`. You build your
program by *inheriting* from it — meaning your window class starts from
`BwBaseWindow` as a foundation and fills in only the parts specific to your program.

You do this by overriding two methods:

- **`build_content(frame)`** — place your widgets (buttons, labels, text fields)
  inside `frame`
- **`build_menu()`** — return a list of menu sections you want in the menubar

"Overriding" means: `BwBaseWindow` already has empty versions of these methods that
do nothing. You replace those empty versions with your own code. Everything else —
the window setup, the menubar strip, the theme switcher, the close behavior — is
handled for you automatically.

---

## Minimal Example — 10 lines

```python
# main.py  (bw-gui installed with "-e ../bw-gui", see above)
from bw_gui import BwBaseWindow

class MyApp(BwBaseWindow):
    def build_content(self, frame):
        from bw_gui.runtime import widgets
        widgets.Label(frame, text="Hello, Welt!").pack(padx=40, pady=40)

if __name__ == "__main__":
    MyApp(title="Mein Programm").run()
```

**What each part does:**

| Line | What it does |
|---|---|
| `from bw_gui import BwBaseWindow` | Imports the base window from the installed bw-gui |
| `class MyApp(BwBaseWindow)` | Your window class *starts from* BwBaseWindow (inherits it) |
| `def build_content(self, frame)` | Your override — place your widgets inside `frame` |
| `widgets.Label(...)` | Creates a text label using bw-gui's widget set |
| `MyApp(title="Mein Programm").run()` | Creates the window and starts the event loop |

That's it. You get:
- A themed window (default: `mono_day`)
- A **Datei** menu ending with "Einstellungen" (calls `open_settings()`, a no-op by default) and "Beenden" (calls `close()`, the same path as the window's close button)
- An **Ansicht** menu with a theme-switcher for all 10 built-in themes

---

## Adding a Menu

Override `build_menu()` and return a list of `MenuSectionSpec` objects. Each
`section_spec(...)` call describes one top-level menu button and the function that
produces its items when clicked.

```python
from bw_gui import BwBaseWindow
from bw_gui.menu import section_spec, MenuItem

class MyApp(BwBaseWindow):
    def build_menu(self):
        return [
            section_spec("file", items_provider=self._file_items),
            section_spec("edit", items_provider=self._edit_items),
        ]

    def _file_items(self):
        return [
            MenuItem(type="command", label="Öffnen…",   command=self._on_open),
            MenuItem(type="command", label="Speichern", command=self._on_save),
            # "Einstellungen" and "Beenden" are appended by BwBaseWindow.
        ]

    def _edit_items(self):
        return [
            MenuItem(type="command", label="Rückgängig", command=self._on_undo),
        ]

    def _on_open(self):  pass
    def _on_save(self):  pass
    def _on_undo(self):  pass
```

The `items_provider` is a function that is called fresh every time the menu opens —
so if your menu items change depending on state (e.g. "Speichern" only enabled when
there is unsaved content), they always reflect the current situation.

The standard keys `"file"`, `"edit"`, `"view"`, `"help"` map to the four fixed
positions. Any other key becomes an extra section inserted between View and Help.

Built-in items (Settings in File, theme switcher in View) are always added
automatically — you do not need to include them.

---

## Adding Widgets

Put all widget creation inside `build_content(frame)`. Use `bw_gui.runtime.widgets`
(ttk) and `bw_gui.runtime.ui` (plain tk) — do **not** import tkinter directly.

```python
from bw_gui.runtime import widgets, ui

class MyApp(BwBaseWindow):
    def build_content(self, frame):
        # ttk widgets (follow the active theme automatically)
        self._label = widgets.Label(frame, text="Name:")
        self._label.grid(row=0, column=0, padx=10, pady=10, sticky="w")

        self._entry = widgets.Entry(frame, width=40)
        self._entry.grid(row=0, column=1, padx=10, pady=10)

        btn = widgets.Button(frame, text="Los!", command=self._on_go)
        btn.grid(row=1, column=0, columnspan=2, pady=20)

        # plain tk Canvas (not available in ttk) — theme applied in apply_theme()
        self._canvas = ui.Canvas(frame, width=300, height=200)
        self._canvas.grid(row=2, column=0, columnspan=2)

    def _on_go(self):
        name = self._entry.get()
        self._label.configure(text=f"Hallo, {name}!")
```

### Checkboxes and switches

Never use `widgets.Checkbutton`. Pick by **when the effect happens**
(`docs/TOGGLE_CONTRACT.md`):

```python
from bw_gui.widgets import Checkbox, Switch

# Switch: takes effect immediately, never needs an OK/Apply button.
self._grid_var = ui.BooleanVar(value=False)
Switch(frame, text="Raster anzeigen", variable=self._grid_var,
       on_change=lambda on: self._canvas_view.set_grid_visible(on))

# Checkbox: only a selection; read it when the user submits.
self._solutions_var = ui.BooleanVar(value=True)
Checkbox(frame, text="Lösungen beilegen", variable=self._solutions_var)
widgets.Button(frame, text="Exportieren",
               command=lambda: self._export(solutions=self._solutions_var.get()))
```

The callback gets the *requested* value and fires only when the user clicks.
`variable.set(...)` only updates the display. For "some, not all" states, call
`set_mixed(True)`, derived from your own data.

### Theming raw tk widgets (Canvas, Text, Listbox)

ttk widgets pick up colours from the ttk style system automatically.  Raw tk
widgets get theme colours automatically too: `configure_ttk_theme` themes every
classic Tk widget, now and after every switch (`THEME_CONTRACT.md`, "Classic Tk
widgets"), so none keeps Tk's system grey.  Call the helpers inside
`apply_theme()` when you want their extras — the 1-px border and focus ring, or
other tokens (`theme_text(cell, bg_token="warning_soft")`):

```python
from bw_gui.theming import configure_ttk_theme, theme_canvas, theme_text

class MyApp(BwBaseWindow):
    def build_content(self, frame):
        self._canvas = ui.Canvas(frame, width=300, height=200)
        self._notes  = ui.Text(frame, height=5)

    def apply_theme(self, theme_key: str) -> None:
        super().apply_theme(theme_key)
        configure_ttk_theme(self.tk_root, theme_key)  # sets the global current theme
        theme_canvas(self._canvas)   # no theme_key argument — theme is ambient
        theme_text(self._notes)      # same
```

> **Theme is ambient:** `configure_ttk_theme(root, theme_key)` records the
> active theme globally inside bw-gui.  All subsequent calls to `theme_canvas`,
> `theme_text`, `tinted_color`, etc. — *without* a `theme_key` argument — read
> that global automatically.  This means consumer code never needs to forward
> `theme_key` to anything: set it once in `configure_ttk_theme`, then let
> every utility pick it up for free.  The `theme_key_provider=lambda: self.theme_key`
> lambda in `SettingsDialogOrchestrator` reads the theme *at call time* for the
> same reason — the correct value is always available from the global.

---

## Opening a Settings Dialog

Override `open_settings()` and use `SettingsDialogOrchestrator`:

```python
from bw_gui.dialogs import SettingsDialogOrchestrator, SettingsDialogSpec, SettingsSectionSpec, SettingsFieldSpec

MY_SPEC = SettingsDialogSpec(sections=(
    SettingsSectionSpec(key="general", label="Allgemein", fields=(
        SettingsFieldSpec(key="autosave", label="Automatisch speichern", field_type="bool", default=True),
        SettingsFieldSpec(key="font_size", label="Schriftgröße", field_type="int",
                          default=12, min_value=8, max_value=24),
    )),
))

class MyApp(BwBaseWindow):
    def __init__(self, **kwargs):
        self._settings = {"autosave": True, "font_size": 12}
        super().__init__(**kwargs)
        self._orchestrator = SettingsDialogOrchestrator(
            title="Einstellungen",
            theme_key_provider=lambda: self.theme_key,
            spec_provider=lambda: MY_SPEC,
            values_provider=lambda: self._settings.copy(),
            commit_handler=self._on_settings_saved,
        )

    def open_settings(self):
        self._orchestrator.open(self)

    def _on_settings_saved(self, values):
        self._settings.update(values)
```

> **Note:** Do not add a theme field to your settings dialog. `BwBaseWindow` already
> provides theme switching in the **Ansicht** menu — adding a second entry would be
> redundant and would require keeping it in sync manually.

**Choices as named levels.** An `enum` field stores its raw value but can show labels and,
below the field in full width, the explanation of the **chosen** option only:

```python
SettingsFieldSpec(key="backup", label="Sicherung", field_type="enum", default="daily",
                  enum_values=("daily", "never"),
                  enum_labels=("Täglich", "Nie"),
                  enum_hints=("Einmal am Tag eine Kopie im Ordner „Sicherungen“.",
                              "Es werden keine Kopien angelegt."))
```

A stored `None` means "never saved" and gives `default` for every field type.
`TabbedSettingsDialog.reset_section_defaults()` / `reset_all_defaults()` set fields back
to their `default`; apps need no reset code of their own.

**Built-in fields.** Settings that bw-gui itself evaluates come as ready-made fields;
the app adds them to a section and stores the raw values in its own store:

- text field font: `text_font_settings_fields()` (`THEME_CONTRACT.md`, "Text field font");
- every app exporting PDFs: `export_settings_fields()` ("PDFs nach dem Export automatisch
  öffnen", "Gesperrte Zieldatei"). Pass `normalize_export_settings(stored)` as initial
  values and call `apply_export_settings(values)` at start and after the commit. In the
  app's tests, `check_export_settings_offered(spec, export_kinds) == []` from
  `bw_gui.testing.export_settings_check` checks that the fields are offered
  (`FILE_SERVICE_CONTRACT.md`, "App context and export settings").

---

## Running the Program

```python
if __name__ == "__main__":
    MyApp(
        title="Mein Programm",
        geometry="1200x800",
        theme_key="warm_day",
    ).run()
```

The main window opens **maximized** by default. `geometry` is then only the size the
window returns to when the user un-maximizes it. Pass `start_maximized=False` to open at
`geometry` instead. An app that restores its own remembered window size must call
`root.state("normal")` before `root.geometry(...)`, otherwise the maximized state wins.

See also:
- [ARCHITECTURE.md](ARCHITECTURE.md) — the six principles, anti-patterns, internal module layout
- [THEME_CONTRACT.md](THEME_CONTRACT.md) — themes, tokens, custom themes
- [KEYBINDING_CONTRACT.md](KEYBINDING_CONTRACT.md) — keyboard shortcuts, modifiers, `WindowShortcutBinder`.
  Apps never test `event.state` bits or parse sequence strings themselves.
- [TOGGLE_CONTRACT.md](TOGGLE_CONTRACT.md) — `Checkbox` and `Switch` (effect timing, callbacks, mixed state)
- [SCROLLABILITY_CONTRACT.md](SCROLLABILITY_CONTRACT.md) — `ScrollableFrame`, `ScrollableImagePreview`
- Menus (sections, item types, submenus): docstrings in `src/bw_gui/menu/`
- Dialogs (popups, message boxes, settings dialog): docstrings in `src/bw_gui/dialogs/`
- Widgets (`HoverTooltip`, `WrappedTextField`, `RegexEntryField`, …): docstrings in `src/bw_gui/widgets/`.
  `WrappedTextField`: `load()` starts an editing session (not undoable), `set()` replaces text undoably,
  `get()` strips whitespace, `get_raw()` returns the exact text.
  `ResizableSideOverlay`: right-edge panel `place()`d over its parent (title, close "×", drag grip for the
  width); `ZoomableDocText`: read-only themed doc view with Ctrl+wheel zoom; `configure_doc_text_theme`:
  the one theme-to-doc-style mapping (no hex values in consumers).
  `ImageRun(alt, render)`: a picture in a text line for `insert_runs`, e.g. a formula. `render(em_px, color_hex)`
  returns an `InlineImage` (PNG, size, depth below the baseline) or `None` and should cache, because it runs
  again after theme, size and width changes.
- Laufkern (shortcut reachability verification): docstrings in `src/bw_gui/laufkern/`
