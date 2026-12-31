# Theme Contract

This document defines the stable token contract returned by `bw_gui.theming.get_theme(...)`.

> **Ownership rule:** bw-gui is the sole authority on colour values.  Consumer
> programs must not call `get_theme()` to extract raw hex values, construct colour
> strings manually, or maintain their own colour variables.  Use the utility
> functions documented here (`theme_canvas`, `tinted_color`, `tinted_foreground`,
> `icon_button`) instead.  See [ARCHITECTURE.md](ARCHITECTURE.md) for the full
> set of principles.

## Goal

- Keep one shared theme registry for all consumer apps.
- Support both Kursplaner and Blattwerk theme families everywhere.
- Provide deterministic fallback and alias tokens to avoid app-specific breakage.

## Core Keys

Every registered theme must define or derive these base keys:

- `bg_main`
- `bg_surface`
- `fg_primary`
- `fg_muted`
- `accent`
- `accent_hover`
- `accent_soft`
- `danger`
- `border`

## Guaranteed Contract Keys

`get_theme(...)` guarantees all keys listed by `theme_contract_keys()`.

Every call returns a new dict. The resolved theme is cached per (theme key, intensity): `register_theme` drops the cache, `set_theme_intensity` changes the key, so both are seen at once. Changing a palette in `THEMES` in place is not supported (GRENZE in `_theme_manager.get_theme`). Guard: `tests/test_theme_cache.py` (same result as computing it, own copy per call; red against a cache without copy, without intensity in the key, or kept across `register_theme`).

This currently includes:

- Base and structure: `label`, `bg_panel`, `panel_strong`, `secondary`, `secondary_soft`
- Selection: `selection_bg`, `selection_fg`
- State colors: `success`, `success_hover`, `success_soft`, `warning`, `warning_hover`, `warning_soft`, `info`, `info_hover`, `info_soft`, `danger_hover`, `danger_soft`
- Domain helper: `hospitation`, `hospitation_hover`, `hospitation_soft`, `fg_on_hospitation`
- Foreground helpers: `button_fg`, `fg_on_accent`, `fg_on_success`, `fg_on_warning`, `fg_on_info`, `fg_on_danger`, `fg_on_hospitation`
- Focus: `focus_ring`
- Alias family: `error`, `error_hover`, `error_soft`, `fg_on_error`

Themes that do not define `info` get sky blue (`#0284C7` on light, `#38BDF8` on dark
themes); `info_hover`, `info_soft` and `fg_on_info` derive from it like the other
state colours, and the intensity levels mute them the same way.

## Text contrast

Every text token is paired with the background it is drawn on (`TEXT_ON_BACKGROUND`:
`selection_fg` on `selection_bg`, `button_fg` on `accent`, each `fg_on_<x>` on `<x>`).
As the last step of `get_theme()` (after the intensity levels mute the backgrounds)
each text colour is kept if it reaches 4.5:1 (WCAG AA), otherwise it is **inverted** to
the theme's own ink with the best contrast (`text_inks`: `fg_primary`, `bg_main`,
`bg_surface`), e.g. dark selection text on the pale selection of "dezent". Inverted
text is therefore always a theme colour, never a hard-coded white or black.
On a mid-tone background no ink reaches 4.5:1; there the background itself is shifted
towards `fg_primary` in 5 % steps just far enough (`readable_background`, once per
background for all texts on it). That may change a palette colour slightly even at
"kräftig" (Foglight and Sand & Terracotta accents are a touch darker).

Alias tokens (`error` → `danger`, …) take the intensity-scaled value of their source,
so `error` and `danger` look the same at every intensity.

`contrast_text_color()` (text on tinted buttons, `tinted_foreground`) picks the one of
dark and white with the higher real contrast, not by a luminance threshold.

## Unknown tokens

`tinted_color` (and everything built on it: `tinted_foreground`, `theme_label_tinted`,
`theme_text_tinted`, `canvas_tinted_fill`, `icon_button`, CardBoard row tints) accepts a
`#RRGGBB` literal or a token of the active theme for both the tint and `base_token`.
Any other name raises `ValueError`.  Previously it was blended as if it were a colour and
produced an arbitrary grey, so a token missing from some themes went unnoticed.

## Alias Rules

The following aliases are resolved for every theme:

- `error` -> `danger`
- `error_hover` -> `danger_hover`
- `error_soft` -> `danger_soft`
- `fg_on_error` -> `fg_on_danger`

## Domain Colours

Colours for domain-specific lesson types (Hospitation, Ausfall, Lzk) are **not**
part of the bw-gui token contract.  They are computed at switch time by the
consumer program using `tinted_color` and `tinted_foreground`:

```python
from bw_gui.theming import tinted_color, tinted_foreground

hospitation    = tinted_color("#7C3AED", degree=0.70, base_token="bg_panel")
fg_on_hosp     = tinted_foreground("#7C3AED", degree=0.70, base_token="bg_panel")
column_lzk_bg  = tinted_color("success_soft", degree=0.72, base_token="panel_strong")
```

The seed colour (`"#7C3AED"`) is domain knowledge owned by the consumer; the
colour math stays in bw-gui. Domain buttons use `configure_tinted_button_style` with the same arguments ("Buttons").  This pattern works automatically across all 15
registered themes, including dark themes, with no branching in consumer code.

## Buttons

One family in every program (`theming/_button_styles.py`, user decisions 2026-12-25):

| Style | Use |
|---|---|
| `TButton` | default: compact `(4, 2)`, neutral (`secondary_soft`), so rows of buttons do not stand out |
| `Action.Tinted.TButton` | opt-in tint (soft accent, accent text) for buttons that open something or lead somewhere |
| `Action.Primary/Warn/Danger/Success.TButton` | emphasis and warning colours |
| `Dialog.TButton`, `Dialog.Action.<Intent>.TButton` | closing buttons of a dialog (OK, Abbrechen, Speichern): only the padding `(12, 5)` |
| `Tile.TButton`, `SelectedTile.TButton` | one of several image buttons, and the selected one; a letter beside the image is small (`TOOL_BAR_CONTRACT.md`) |
| `Row.Tile.TButton`, `Row.SelectedTile.TButton` | the same pair for buttons with a line of text below each other: text at the left |

- Every style except `TButton` sets colours only (the tiles also a smaller font); padding, relief and border width come from `TButton` through ttk's style chain (`Dialog.Action.Primary.TButton` → `Action.Primary.TButton` → `TButton`).
- Each intent maps `disabled` itself: ttk does not fall back to the parent's map for an option the child maps.
- A program's own button with a colour that carries meaning uses `configure_tinted_button_style(root, name, mix_color=…, degree=…, base_token=…, foreground=…)` under its own name ("Domain Colours", "Style ownership").

## Style ownership

**Every style bw-gui's theme defines belongs to bw-gui, in every program, standalone and embedded:** the root style `.`, the base styles (`TButton`, `TCombobox` …), the surfaces (`Panel.TFrame` …) and the named styles (`Action.Primary.TButton`, `Segmented.TButton` …). The complete list is recorded from bw-gui's own code: `bw_gui.testing.window_state.bw_gui_style_names()`.

- A program adds styles only under **its own names**, for appearance that carries meaning (domain colours such as Kursplaner's lesson types), and never configures or maps one of bw-gui's.
- A wish for how a bw-gui style looks is a change to bw-gui, for all programs.
- **Guard:** each program's tests assert `bw_gui_style_overrides(root, apply_theme, theme_key) == []` with its theme function; embedded, the `ModuleHost` guard (`MODULE_HOST_CONTRACT.md`, invariant 11) covers the same names.

## ttk baseline

**No ttk style keeps a colour of Tk's `clam` theme - in no state and no element option.** bw-gui runs on `clam`, which greys things on three levels; `theming/_ttk_baseline.py` replaces all three on every theme switch, *before* the specific bw-gui styles:

- **Root style `.`:** every colour option an element of clam reads (`ROOT_COLOURS`: background, field, border, light/dark bevel, trough, selection, insert cursor, arrow, focus, indicator and its upper/lower border, grip) gets a theme colour. A style that sets nothing itself is therefore themed, including future ones.
- **State maps:** ttk checks the maps of the *whole* style chain before any configured default, so clam's `. background {active #eeebe7}` would beat a `TLabel` background. For each style clam knows (`CLAM_STYLE_NAMES`), every colour map clam defines is replaced by bw-gui's map or emptied. Which maps exist is read at run time (`style.map(name)`). A program never configures or maps these base styles itself ("Style ownership").
- **Base styles bw-gui did not define before:** `TLabelframe` (+ `.Label`: semibold, `fg_muted`; flat 1-px border), `TPanedwindow`, `Sash`, `TCheckbutton`/`TRadiobutton` (indicator), `TSeparator`, `TNotebook`/`.Tab`, `TScale`, `TProgressbar`, `TSpinbox`, `TMenubutton`, `Toolbutton`, `TSizegrip`, `Heading`.
- `trough_color(theme)` is the one trough colour (root style, scrollbars).
- **Guard:** `bw_gui.testing.theme_audit.audit_theme(root, theme_values)` walks a widget tree and looks every colour option of every element up in every state of `STATES`. It reports a clam colour (read from clam's own script, `$ttk::library/clamTheme.tcl`) or a `System…` colour, an option no style sets (the element's compiled-in default would show) and classic widgets with such colours. `tests/test_theme_audit.py` runs it over a showcase of every bw-gui widget and style in every theme, and checks `CLAM_STYLE_NAMES` against clam's script.
- Detection limits: a clam value that is also a token value of the active theme counts as themed; only widgets in the tree are checked (a combobox popdown never opened is not; its listbox follows the classic table below); the native Windows menu bar is drawn by the OS (GRENZE).

## Surfaces

**No content widget sits as a box on a lighter or darker frame.** ttk widgets cannot be transparent; a label styled for the window background (`bg_main`) would show as a dark box on `Surface.TFrame`. bw-gui handles it once, apps do nothing (`theming/_surfaces.py`, `runtime/_surface_widgets.py`):

- A **surface** is a frame style: `TFrame` (the window), `Surface.TFrame`, `Panel.TFrame`, `Toolbar.TFrame`, `ControlStrip.TFrame`, `Settings.Panel.TFrame`, `Settings.Sidebar.TFrame` (`SURFACE_COLOURS`, the one source for their colours, the toggle contrast guard and the audit) or a program's own `*.TFrame`.
- **Transparent content styles are declared** (`TRANSPARENT_STYLES`), where bw-gui defines them: `TLabel`, `Muted.`/`Error.`/`SectionTitle.`/`SettingsHint.`/`Title.`/`Status.TLabel`, `TCheckbutton`, `Checkbox.`/`Switch.TCheckbutton`, `TRadiobutton`, `TLabelframe` (with `.Label`). A style not in the list (a badge, `ControlStripLabel.TLabel`, a program's own tinted label) keeps its own background; the audit reports it if it differs from its surface.
- The primitives `bw_gui.runtime.widgets.Label`, `Checkbutton`, `Radiobutton`, `Frame`, `Labelframe`/`LabelFrame` (genuine ttk subclasses; `Checkbox`/`Switch` and every bw-gui widget build on them) let Tk use the **derived style** `<surface prefix>.<content style>` on a surface other than `TFrame`, e.g. `Surface.Muted.TLabel`. Font, foreground, layout and images fall back to the content style; only `background` and its state map are set to the surface colour. A `Frame` without a style is a transparent container and uses its surface's style.
- **Finding the surface** (`surface_of`): up the `master` chain, passing through frames without a style and label frames, skipping a `Canvas` (the viewport of a `ScrollableFrame`); a frame with a style is the surface; any other widget (notebook, paned window, classic frame, toplevel) means `TFrame`.
- **When:** on creation and on every `configure(style=…)`/`widget["style"] = …`. Restyling a frame resolves its descendants again (iteratively, through Tk, never re-entrantly), up to the next frame with a style of its own. A subclass that must follow (`ScrollableFrame`'s canvas) overrides `_on_surface_changed`.
- **One meaning per field:** `cget("style")`, `widget["style"]`, `configure("style")` and `configure()` report the style the program asked for.
- **Theme switch:** derived styles are registered per interpreter and derived again at the end of the style phase and once more when Tk is idle, so a program's own frame style set after `configure_ttk_theme` is followed too.
- **Toggle images:** disabled indicators are drawn at `MUTED_OPACITY` (45 %) instead of mixed towards `bg_main`, so they dim towards whatever surface they sit on; the contrast guard checks every surface colour.
- **Guard:** the audit's `box` check (`tests/test_theme_audit.py`, every widget on every surface in every theme) and `tests/test_surfaces.py`.
- GRENZE(theme-flaeche):
  - the surface follows the `master` chain, not the geometry master (`grid(in_=…)`);
  - Tk itself (`tk.call(w, "cget", "-style")`) holds the derived name;
  - widgets created with `tkinter.ttk` directly instead of `bw_gui.runtime.widgets` get no surface (the policy forbids it; the audit finds them).

## Rows of a list

A `ttk.Treeview` colours rows through tags, and a tag holds a fixed colour that would survive a theme switch. Programs therefore never call `tag_configure` with a colour, they call **`theme_tree_tags(tree, {tag: token})`** once (`theming/_tree_tags.py`):

- Background = the token (soft ones for whole rows), text = `fg_primary` or the theme's readable ink on it.
- A theme listener with the tree as owner sets the tags again after every switch and ends with the tree.
- An unknown token raises `ValueError`. The selected row looks like every selected row.
- Colour is never the only sign: the row's text says the same.
- Guard: `tests/test_tree_tags.py` (every theme: token colour, 4.5:1, distinct from a plain row).

## Classic Tk widgets

**No widget keeps Tk's system colours.** Classic Tk widgets (`ui.Frame`, `ui.PanedWindow`, `ui.Menu`, `ui.Label` …) have no ttk style; on their own they show the compiled-in system colours (on Windows `SystemButtonFace`, `SystemWindow` …). `theming/_classic_widgets.py` is the single source for their colours:

- `CLASSIC_WIDGET_TOKENS` maps each Tk class name (as `winfo_class()` reports it, e.g. `Panedwindow`, `Labelframe`) and option (Tk database name) to a theme token. `CLASSIC_WIDGET_CONSTANTS` holds theme-independent options of the same widgets (flat splitter handle).
- `configure_ttk_theme` applies the table in the style phase, before the listeners: it writes it into Tk's option database (widgets created later start themed) and walks the existing widget tree of the interpreter (the root counts as a `Toplevel`). An option that still holds Tk's compiled-in default, or the value the table gave it for the previous theme, takes the new value. Colours set explicitly stay, and consumer listeners run afterwards.
- `theme_canvas`, `theme_text` and `theme_listbox` build on the same table (`classic_widget_colors`) and add only their 1-px border, so they never disagree with it. The bw-gui `Scrollbar` takes its non-win32 colours from the table too.
- Guard: `tests/test_classic_widget_theme.py` discovers every classic widget class of `tkinter`, fails for a class missing from the table, checks every table option against the theme and, on win32, fails for any colour option still starting with `System`.
- GRENZE: a classic widget created with a custom `class_=` is not matched by its class name (no program uses `class_=`, checked 2026-11-08).

### Text field font

**No text field keeps Tk's Courier.** A `tk.Text` without `font=` would show Tk's `TkFixedFont` (on Windows *Courier New*). `CLASSIC_WIDGET_CONSTANTS` gives every `Text` the named font `BwTextFont` instead (`theming/_text_font.py`, the single source):

- `configure_ttk_theme` creates `BwTextFont` in the interpreter if it is missing (`ensure_text_font`; default **Consolas 10 pt**) before writing the table, so new `Text` widgets start with it and existing ones still on `TkFixedFont` take it at the next switch. A font set explicitly stays.
- `set_text_font(widget, family, size)` reconfigures the named font; Tk redraws every `Text` using it at once (no listener, no walk). A family that is not installed falls back to `DEFAULT_TEXT_FONT_FAMILY`, then to Tk's fixed family; the size is clamped to `MIN_TEXT_FONT_SIZE..MAX_TEXT_FONT_SIZE` (8-20). A theme switch never resets the chosen font.
- `TEXT_FONT_CHOICES` is the one list apps offer in their settings (Consolas, Cascadia Mono, Segoe UI, Calibri, Arial, Courier New).
- `BwTextFontItalic` (`TEXT_FONT_ITALIC_NAME`) is the italic twin, kept in sync by `set_text_font`. Consumers that set `font=` themselves but must follow the choice use `TEXT_FONT_NAME`/`TEXT_FONT_ITALIC_NAME` instead of a font tuple (e.g. Kursplaner's grid cells). `text_font_char_width(widget)` is the width of "0" in the shared font, for layouts that size a `Text` in characters (`pixels // char_width`).
- **Every program whose text fields change also offers the setting** (rule 2026-12-06). `bw_gui.dialogs.text_font_settings` is the one source of the settings fields: `text_font_settings_fields(family_label=…, size_label=…)` returns the two `live_apply` fields (keys `text_font_family`/`text_font_size`; an app may only rename the labels, default "Schrift der Textfelder"/"Schriftgröße der Textfelder (pt)"). Apps
  - store the two values as **raw values** (`None` = not set) in their own store, so a persistence or core layer that must not import bw-gui needs no default literals;
  - pass `normalize_text_font_settings(stored)` as `initial_values` (pure, no Tk: unknown family -> default, size clamped; the same rules as `normalize_text_font_choice`);
  - call `apply_text_font_settings(root, values)` at start, in `on_live_apply` and after the commit;
  - persist the font in `on_commit`: Cancel keeps a live choice and reports it there (`TOGGLE_CONTRACT.md`).
- The two fields are part of the section „Darstellung“ (`APPEARANCE_SETTINGS_CONTRACT.md`): apps show them through `appearance_settings_section`, which also hides them embedded.
- The font is created through Tk's `font create`, not `tkinter.font.Font(name=...)`: such a font is deleted when its Python object is garbage-collected.
- GRENZE: named fonts live per Tk interpreter; `set_text_font` changes only the interpreter of the widget passed in.
- Guard: `tests/test_text_font.py`, `tests/test_text_font_settings.py`.

## Theme lifecycle: listeners

`configure_ttk_theme(root, theme_key)` first applies the ttk styles, then runs the theme listeners **exactly once** (`bw_gui.theming.register_theme_listener`, implemented in `_theme_listeners`).

- **`register_theme_listener(callback, *, owner, widget=None) -> Subscription`** calls `callback(ThemeChange(theme_key, intensity, is_dark))` after every switch while `owner` lives.
  - **Widget-bound lifetime:** the listener also ends on the `<Destroy>` of a Tk widget: `widget`, or `owner` itself if it is a widget. This is not only when the Python object is collected. A destroyed widget may still be referenced, or its interpreter may already be gone, and then `winfo_exists()` raises instead of returning 0. Consumers therefore never add their own `on_destroy` for this. Components whose owner is not a widget pass `widget=` (e.g. `DataGrid` passes its frame).
  - `owner` is mandatory and must be weak-referenceable; `None` or a non-weakref-able object raises `TypeError`.
  - A bound method is held as `WeakMethod`. Any other callable is held strongly and removed when `owner` is finalized, so it must **not** capture `owner` strongly (documented limit, tested).
  - `remove()` ends a registration earlier and is idempotent.
- **Order:** styles first, then the listeners over a snapshot in registration order. A listener added during the phase runs from the next switch on. A listener that raises does not stop the others; the error goes to the root's `report_callback_exception`.
- **Re-entrancy (decision 24):** a `configure_ttk_theme` call during the listener phase is deferred. The last request wins and runs once, completely (styles and listeners), after the phase. A deferred request equal to the state just applied (theme key and intensity) is dropped. Within one sequence of follow-up switches bw-gui remembers the applied states: a request that repeats one of them is a cycle, so the sequence stops with a reported `RuntimeError` and the last applied state stays. Independently, at most `MAX_FOLLOW_UPS = 8` follow-up switches run. That number is only a safety limit against endless sequences of *different* states and has no other meaning; normal use never reaches it.
- **Who listens inside bw-gui:**
  - **Icon buttons** (`icon_button`): one listener per button with the button as owner. The registry has weak keys, so a destroyed, unreferenced button disappears (formerly a global list held every button strongly). Each icon button carries a second image in `fg_muted` for the `disabled` state (`_apply_icon_images`), so a greyed-out icon button also looks greyed out; both images are recolored on every theme switch. The recolored images are shared per (source image, color) and built once (`theming/_icon_recolor.py`); the source's shape is read once. Consequence for consumers: a source `PhotoImage` passed to `icon_button`/`recolor_photo*` is not drawn into afterwards (`GRENZE` there); a changed icon is a new image.
  - **Native scrollbars** (`bw_gui.runtime.widgets.Scrollbar`, see `SCROLLABILITY_CONTRACT.md`).
- **Not a listener, on purpose:** the Checkbox/Switch indicator images (`_toggle_styles`) are reconfigured **in place** during the style phase (`PhotoImage.configure(data=...)`). Every widget and menu entry that shows them follows the switch without a listener, so a listener would add nothing.

