# Icon Contract (drawn icons on buttons)

**Symbols on buttons are drawn, never font glyphs Segoe UI lacks.** Checked against the font's character map (2026-12-17): ☰ ◫ ⊟ ↺ ↻ ↕ ▾ ▸ ◀ ▶ ◧ ✎ ☑ ☐ ◉ ◐ are missing, Tk then falls back to a substitute font and shows them tiny and blurred. Present and fine in text: ← → ↑ ↓ ↔ ▲ ▼ ◄ ► ‹ › ● ○. bw-gui draws these symbols as images that look the same everywhere, scale with the display density and follow the theme like the button's text.

## Using an icon

```python
from bw_gui.theming import set_button_icon

rotate = widgets.Button(row, text="Links drehen", command=rotate_left)
set_button_icon(rotate, "rotate_left")
HoverTooltip(rotate, "Links drehen")
```

- `set_button_icon(button, name)` shows the icon *instead of* the text (`compound="image"`). The text stays the button's name in code and tests; a **tooltip names the button for the user** (convention). `text_beside=True` shows the text right of the icon (`compound="left"`), e.g. "90°" next to a rotate icon.
- `SegmentedButtons` options take an icon directly: `SegmentOption(key, label, tooltip, icon)`.
- `refresh_button_icon(button)` colours the icon again: call it after **changing the button's style** (`SegmentedButtons` does that when the selection moves). Theme switches need nothing.
- `button_icon(button)` returns the icon shown (`None` = none).
- On a canvas bw-gui's own widgets use `theming._icons.icon_image(widget, name, colour)` (e.g. the mirror arrows of `TransformFrame`): same images, the widget passes the theme colour and draws again after a theme switch. Not for programs.
- Tiles of a tool bar name an icon with `TileFace(icon=...)` (`TOOL_BAR_CONTRACT.md`); they put `icon_images(button, name)`, the same picture per state, into their own.
- `ICON_NAMES`: `layout_stack`, `layout_columns`, `layout_tabs`, `rotate_left`, `rotate_right`, `flip_horizontal`, `flip_vertical`, `chevron_down`, `chevron_right`, `chevron_left`, `view_preview`, `view_editor`, `undo`, `redo`, `pin`, `pointer`, `layers`, `unlink`.

## Rules (binding)

- **Colour = the text colour of the button's style**, looked up per state: one image for the normal state and one each for `disabled`, `pressed` and `active` (ttk image state spec, first match). An icon therefore always has the contrast of the button's text, in every theme and state; apps never pass colours.
- **Theme switch:** each icon button holds one theme listener (owner: the button, held weakly, `THEME_CONTRACT.md` "Theme lifecycle"). It ends with the button.
- **Images:** one `PhotoImage` per (icon, density, colour) and Tk interpreter, shared by all buttons and kept alive by the interpreter's root. The density is chosen like the toggle indicators' (`density_for_scaling`: 1.0-2.0 in quarter steps).
- **Errors:** an unknown icon name raises `KeyError` at the call; there is no fallback glyph.

## Masks and the build tool

- `tools/build_icon_assets.py` draws every icon as a signed distance field on a 16 x 16 canvas (96 DPI) and writes one **coverage mask** per icon and density to `src/bw_gui/assets/icons/{name}_{density%}.png`: white pixels whose alpha is the anti-aliased coverage. The runtime (`theming/_icons.py`) only recolours them.
- The shapes come from `tools/_sdf.py`, shared with `tools/build_toggle_assets.py`.
- New icon: add its shape to `icon_shapes()` and its name to `ICON_NAMES`, then run the tool. `tests/test_icons.py` fails if the tool and the runtime list disagree or if a committed mask differs from what the tool draws (no hand-edited masks).
- Lines are 1.6 px wide at 96 DPI; shapes stay inside the canvas with about 1 px margin.

## Guard

`tests/test_icons.py`: every icon at every density, masks reproducible from the tool, `KeyError` for unknown names, colour per style and state, recolouring after a theme switch and after a `SegmentedButtons` selection change.
