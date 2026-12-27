# Appearance Settings Contract („Darstellung“)

Every bw-gui program, and a `ModuleHost` hub such as Schulpilot, offers the **same**
appearance settings in its settings dialog: one section „Darstellung“ built by
`bw_gui.dialogs.appearance_settings`. Keys, labels, choices, defaults, normalising and
applying live only there; an app keeps no own appearance setting and no own copy of a
default (rule „Darstellung nur aus bw-gui“, 2026-12-27).

## Fields

| Key | Field | Default | Takes effect |
|---|---|---|---|
| `theme` | choice over `THEME_ORDER` (theme labels) | the app's `default_theme` (bw-gui `DEFAULT_THEME` unless given) | live, through the window's `apply_theme` (the same path as the Ansicht menu) |
| `theme_intensity` | Dezent / Mittel / Kräftig (`THEME_INTENSITY_LEVELS`) | `DEFAULT_THEME_INTENSITY` | live: `set_theme_intensity`, then the current theme is applied again |
| `ui_scale_percent` | 90 / 100 / 110 / 120 / 130 % | 100 | **at the next start** (hint below the field), see „Scaling“ |
| `text_font_family`, `text_font_size` | `text_font_settings_fields` (imported, not copied) | `DEFAULT_TEXT_FONT_*` | live |
| `reduce_motion` | checkbox | off | on Apply/Save; animated widgets ask `reduce_motion()` |
| `remember_window_geometry` | checkbox | off | on Apply/Save; see „Window geometry“ |

Removed by user decision (2026-12-27), never to be re-added per app: UI density (bw-gui is
compact everywhere) and a tooltip switch (tooltips are always on).

## Invariants

1. **One source.** `appearance_settings_section(embedded=…, default_theme=…)` is the only
   way an app shows these fields: one section, key `appearance`, label „Darstellung“.
   Embedded in a `ModuleHost` it returns `None` (no fields): everything here is per Tk
   interpreter, i.e. per window, and the host decides it (`MODULE_HOST_CONTRACT.md`,
   invariant 5). That one check replaces every app's own `is_embedded` test for these fields.
2. **Raw values.** Apps store the values as raw values in their own store (`None` = not
   set), so a persistence or domain layer that must not import bw-gui needs no default
   literals. `normalize_appearance_settings(raw, default_theme=…)` is pure (no Tk), never
   raises and turns missing, `None` and unknown values into the defaults (unknown ones are
   logged once per key). It also accepts the dialog's string values (`"110"`).
3. **Applying never raises and is idempotent.** `BwBaseWindow.apply_appearance_settings(raw)`
   and `ModuleHost.apply_appearance_settings(raw)` normalise first, apply what can act on a
   running window (theme, intensity, text font, reduce motion) and return the normalised
   values. Applying the same values twice changes nothing; the theme is applied again
   only when theme or intensity changed. Embedded, `BwBaseWindow`'s method does nothing.
4. **Re-entrancy.** A live theme or intensity change while the settings dialog is open
   restyles that dialog too (it uses the shared ttk styles), and applying does not write
   any dialog variable, so `on_live_apply` is not triggered again.
5. **Cancel** keeps the live values and reports them through `on_commit`
   (`TOGGLE_CONTRACT.md`), as for the text font. Apps persist in `on_commit`.
6. **Scaling acts at the start only.** `ui_scale_percent` is passed as
   `appearance=` to `BwBaseWindow(...)` / `ModuleHost(...)`, which set `tk scaling`
   (Tk's own value × percent) **before** the first ttk style is configured.
7. **Window geometry is validated.** A remembered geometry is applied only if it is
   visible on a monitor (`geometry_is_visible`); otherwise the window opens as without
   the setting (maximised) and the reason is logged. An invalid string is treated the same.

## Scaling

Spike 2026-12-27 (Tk 8.6, Windows 11): changing `tk scaling` at run time resizes nothing by
itself. Named fonts given in points grow once they are reconfigured, but fonts given as
tuples in ttk styles or widgets (for example the semibold group titles) keep their old pixel
size, even when they are set again: Tk caches them. A run-time change would therefore leave
half-scaled windows. bw-gui sets the scaling once, before the theme creates its styles.
GRENZE: fonts given in pixels (negative sizes) and paddings in pixels never scale.

## Window geometry

`WindowGeometryMemory` (`bw_gui.runtime.window_geometry_memory`) is the one flow for
„Fenstergröße merken“; the app gives it three callables:

- `load()`: returns the stored geometry string or `None`;
- `save(geometry)`: stores the string, or forgets it when given `None`;
- `enabled()`: returns the current `remember_window_geometry`.

The flow:

- `restore()` at the start, after the window is built, applies the stored geometry if it
  is enabled and visible.
- `start_tracking()` stores the geometry after resizing or moving the window, debounced to
  450 ms.
- `flush()` stores it right away, for the app's `on_close` (a hub: `ModuleHost(on_close=...)`).
- When the setting is off, the stored geometry is forgotten.

`BwBaseWindow.geometry_memory(...)` and `ModuleHost.geometry_memory(...)` create the
memory for their window. An embedded window returns `None`, because the host owns the
window.

## Settings dialog buttons

`TabbedSettingsDialog` shows these buttons:

- „Tab-Standard“ (only with more than one section) and „Alle Standard“ on the left. They
  call `reset_section_defaults`/`reset_all_defaults`, which use the spec defaults.
- „Abbrechen“, „Anwenden“ and „Speichern“ on the right.

Programs do not override `_build_buttons`.

Guards: `tests/test_appearance_settings.py`, `tests/test_window_geometry_memory.py`,
`tests/test_settings_dialog_buttons.py`.
