# Scrollability Contract

This document defines bw-gui's convention for when and how content areas scroll.

> **Ownership rule:** `bw_gui.widgets.ScrollableFrame` is the sole shared
> scroll mechanism (Canvas + Scrollbar + scrollregion + mousewheel) for
> embedded, non-popup content. `bw_gui.dialogs.ScrollablePopupWindow` is the
> sole shared popup host with scrolling, and builds directly on
> `ScrollableFrame` internally rather than maintaining its own parallel
> Canvas/Scrollbar implementation. Consumer apps must not hand-roll a third
> Canvas+Scrollbar+mousewheel combination for a popup or an embedded panel -
> use these two instead, or extend them if they are missing something.

## The invariant

> **No relevant content may become unreachable because of a limited
> window/viewport size.**

This is *not* the same as "every window needs a scrollbar". A window whose
content is guaranteed to always fit (a small confirmation dialog with two
buttons, say) needs none. The point is that scrollability is the **default**
posture for anything that *could* outgrow its available space - not an
optimization added later once content "happens to no longer fit". Building
a popup or panel without scroll support because its content currently fits
is not, by itself, a justified exception: a later addition to that same
popup/panel (one more form field, one more Kategorie, one more Aufgabe)
would silently reintroduce the exact "can't see everything, have to resize
the window" problem this contract exists to prevent.

## Defaults

| Shape | Default |
|---|---|
| Popup / Dialog | `bw_gui.dialogs.ScrollablePopupWindow` |
| Form dialog (`askform`, `askstring`) | built in: the fields sit in a `ScrollableFrame` capped by `set_height_cap` at 60 % of the monitor's work area (`form_dialog._FIELDS_HEIGHT_SHARE`); intro and buttons stay outside the scroll area |
| Embedded content area / Pane / Panel (not a popup) | `bw_gui.widgets.ScrollableFrame` |
| Side panel of several tool areas the user arranges (below each other / columns / tabs) | `bw_gui.widgets.ModulePanel` (one `ScrollableFrame` inside, `MODULE_PANEL_CONTRACT.md`) |
| Image preview (e.g. one PDF page) inside a popup or panel | `bw_gui.widgets.ScrollableImagePreview` |
| Read-only formatted document (Markdown/HTML as `DocEvent`s), zoomable | `bw_gui.widgets.ZoomableDocText` (native `Text` scrolling, Ctrl+wheel zoom) |
| The same, but as one block inside a scrolling panel (never scrolls itself) | `ZoomableDocText(parent, fit_content=True)`: no scrollbar, no wheel handling, as tall as its content in pixels (embedded widgets included, `fit_height()` after writing into `.text` directly); the wheel goes to the enclosing `ScrollableFrame` |

Both are opt-out, not opt-in: reach for them first, and only skip them with
a documented reason (see below).

## Exceptions

A popup or panel may skip these defaults when:

- **it already scrolls internally in a way an outer wrapper would only
  compete with** - e.g. a popup combining a self-scrolling graph `Canvas`
  with a separately scrolled sidebar (see
  `ScrollablePopupWindow(..., scrollable=False)`, and Kursplaner's
  `kompetenzgraph_dialog.py` for a real example: the sidebar gets its own
  small Canvas+Scrollbar wrapper, `kompetenzgraph_sidebar_scroll.py`,
  precisely so the outer popup does not also try to own scrolling); or
- **all its content is structurally guaranteed to always fit** (a short,
  fixed confirmation dialog).

"Nobody has reported it as broken yet" and "the content currently fits" are
**not** valid exceptions on their own - both are true right up until the
next field/row/section is added. Document the actual reason in the
consuming app (a code comment on the popup/panel construction site is
enough; this file does not need to enumerate every consumer's exceptions).

`BwBaseWindow` deliberately does **not** wrap every view in a
`ScrollableFrame` automatically - each view decides for itself whether it
has a content area that needs one, the same way each view decides its own
layout.

## `ScrollableFrame`

A real `ttk.Frame` subclass (not a delegating wrapper) - it can be placed
anywhere a plain `ttk.Frame` could, including as a `PanedWindow` pane via
`paned.add(scrollable_frame, weight=...)`. `.content` is the actual target
`ttk.Frame` for building content into.

```python
from bw_gui.widgets import ScrollableFrame

panel = ScrollableFrame(parent_paned_window, style="Surface.TFrame")
parent_paned_window.add(panel, weight=2)

widgets.Label(panel.content, text="...").pack(fill="x")
```

Geometry contract:

- Content height grows -> the Canvas `scrollregion` grows to match.
- Canvas/viewport width changes (window resize, `PanedWindow` splitter
  drag) -> `.content`'s width is kept equal to the canvas width.
- Content taller than the viewport -> the mousewheel scrolls it; content
  shorter than or equal to the viewport -> the mousewheel handler is a
  no-op.
- The scrollbar itself is shown *only* while content actually overflows
  the viewport, and hidden the instant it no longer does - not a bar that
  sits there permanently regardless of whether it is needed. This is
  re-evaluated on every content- or canvas-size change, so it reacts to a
  growing/shrinking panel, a `PanedWindow` splitter drag, or a window
  resize alike.
- Content that shrinks while the view is scrolled past its new end lies
  completely outside the viewport; Tk then only *unmaps* the embedded
  `.content` window (no resize, no `<Configure>`). `.content`'s `<Unmap>`
  (while the canvas is mapped) runs the same re-evaluation, so a capped
  panel still collapses to its new height and the view still snaps back /
  is confined to the new scrollregion - in both orientations.

**Mousewheel dispatch** is centralized in the router-owned scroll resolver
(`bw_gui.runtime.scroll_resolver`, rules in `POINTER_CONTRACT.md`): one wheel
handler per interpreter on the `all` tag. Each frame registers its outer frame,
canvas and scrollbar; the nearest registered frame along the event widget's
hierarchy (within its own toplevel, recognised by Tk path so that a
`ScrollablePopupWindow` wrapper in the `.master` chain is a boundary too) is the candidate, native scrollable widgets
(Text, Listbox, Treeview, scrollbars) and widgets with their own
`bind_wheel` take precedence, and a non-overflowing frame passes the wheel to the
next outer one. Scrolling uses accumulated whole notches. A **combobox** never takes
the wheel (user decision 2026-12-17): the resolver removes Tk's `TCombobox` wheel
binding once per interpreter, so rolling over a closed list scrolls the frame and
never changes the chosen value; `widgets.Combobox` creates the resolver for that.

Vertical by default; `orient="horizontal"` exists for single-row strips - see
"Horizontal scrolling" below.

**Surface style.** A `style=` passed to `ScrollableFrame` is the surface of the
whole viewport: `.content` uses the same style, and the canvas (visible below
content shorter than the viewport) takes that style's `background`, re-applied
after every theme switch (theme listener). A `Panel.TFrame` panel therefore
reads as one panel surface instead of showing a `bg_surface` strip below its
content. Without `style=` the frame is transparent (`THEME_CONTRACT.md`, "Surfaces"):
the canvas takes the background of the surface the frame sits on, and the
content's labels and toggles show it too.

**Height cap (vertical).** `set_height_cap(px)` makes the frame request its
content's height, but at most `px`; beyond that it scrolls (re-evaluated on every
content-size change). For a panel docked below a main area that should take only
what it needs, up to a share of the window. `set_height_cap(None)` restores the
default (the frame takes the height its parent grants). `see_widget(w)` scrolls
as little as needed so a descendant of `.content` is fully visible (e.g. a field
that just got keyboard focus).

**Wrapping rows inside.** A row of small widgets that would be clipped at the
right edge (badges, label + entry pairs) goes into a `bw_gui.widgets.FlowFrame`
instead of `pack(side="left")`: its children wrap into rows at the available
width (rule in the pure `compute_flow_layout`: order kept, oversized child on its
own row, rows as tall as their tallest child), and it requests the wrapped
height, so the enclosing `ScrollableFrame` scrolls the real content height.
Children are created with the `FlowFrame` as master and registered with
`add()`; `clear()` destroys them. `FlowFrame` lays out, it does not scroll -
it is not a third scroll primitive. `FlowFrame(vertical=True)` turns the rule:
the children fill columns and wrap at the available height (`ToolBar`).

## `ScrollableImagePreview`

A `ScrollableFrame` subclass that shows one image, fitted to the available
width and scrolled vertically. The caller supplies `render(width) ->
PhotoImage | None`; bw-gui never knows what is drawn (no PDF dependency).

Use it instead of a `Canvas` that is sized to the rendered image: such a
canvas requests the full image height (an A4 page at 700 px width is about
990 px tall) and pushes every widget packed after it out of the window.
The pattern for a popup whose controls must always stay visible:

1. pack the control bars first (`side="bottom"` for bars below the image),
2. pack the preview last with `fill="both", expand=True`,

so shrinking the window only shrinks - and scrolls - the preview.

Contract (details in the class docstring):

- Render width = width available *as if the scrollbar were shown*, so
  showing/hiding the scrollbar never re-renders (no render/scrollbar
  oscillation). Deliberate stability trade-off: without a scrollbar the
  image is one scrollbar-width narrower than the space would allow.
- Re-render only after a width change of at least 2 px (debounced); height
  changes never re-render. Nothing renders before the first `refresh()`.
- `refresh(scroll_to_top=True)` re-renders now and jumps to the top (e.g.
  on a page change); `scroll(steps, "units"|"pages")` is the keyboard
  counterpart of the mousewheel and a no-op without overflow.
- `render` exceptions are not caught: `refresh()` propagates them, a
  debounced resize render reports them through Tk's
  `report_callback_exception`. Catch inside `render` for a friendly display.

## `ScrollablePopupWindow`

Unchanged public contract from before this document existed: construct
with `title`/`geometry`/`minsize`/`theme_key`/`scrollable` (default
`True`), build into `.content`. Internally, the `scrollable=True` case is
now just `self._scroll = ScrollableFrame(self)`; `scrollable=False` stays a
plain `Frame` for popups that manage their own internal scrolling (see
Exceptions above).

## Horizontal scrolling

`ScrollableFrame(parent, orient="horizontal")` is the horizontal counterpart,
meant for a **single-row strip whose natural width can outgrow its space**
(first consumer: Blattwerk's document tab strip). It is not a general
two-axis panel.

- `.content` always keeps its own natural width and is never squeezed. The
  Canvas *requests exactly that width*, so a strip that fits shrink-wraps
  (the rest of the row shows the frame's own ttk background), and a strip
  that does not fit is clipped to whatever the parent grants and becomes
  scrollable. Natural width is deliberate: forcing the content width would
  suppress `<Configure>` when children are added or removed, and growth or
  shrinkage of the strip would go unnoticed.
- The Canvas height follows the content's requested height.
- The horizontal scrollbar sits below the strip, is shown only while the
  strip overflows, and snaps the view back to the start when it hides.
- The mousewheel scrolls horizontally while the strip overflows (a no-op
  otherwise), through the same single per-interpreter dispatcher.
- `see_x_range(left, right)` scrolls only as far as needed to bring a
  sub-range (coordinates in `.content` space, e.g. a selected tab) into
  view. Call it after pending geometry has settled (`after_idle`).
- Pack the frame *after* any widget that must always stay visible (e.g. a
  close button packed `side="right"`): `pack` allocates space in call order,
  so the frame is the one that gets squeezed.

Audit background (before `ScrollableFrame` existed; bw-gui, korrektor,
blattwerk, namenfit, Kursplaner):

- **No consumer relied on `ScrollablePopupWindow`'s previous horizontal
  scrollbar** (`_h_scroll`). It was already functionally dead there:
  `_on_canvas_configure` always forced content width to match canvas width,
  so there was never anything to scroll horizontally. It has been removed.
- **Kursplaner has its own, separate, actively-used horizontal-scroll
  architecture** for its spreadsheet-like grid `Canvas`
  (`kursplaner/adapters/gui/grid_viewport_sync.py`, guarded by its own
  `tests/test_horizontal_scroll_architecture_guard.py`). A different widget
  shape entirely (a data grid) - untouched by this contract.
- **Kursplaner *does* use `ScrollablePopupWindow` productively**, across
  roughly a dozen dialogs. None of them reference its internal
  Canvas/Scrollbar attributes - only the public `.content`/`scrollable`/
  theme-hook contract.

## What not to do

- Do not build a second Canvas+Scrollbar+mousewheel implementation in a
  consumer app for a popup or a simple embedded panel - use these two
  classes.
- Do not add a third shared scroll primitive to bw-gui. `ScrollableFrame`
  is the scroll mechanism; `ScrollablePopupWindow` is the popup host built
  on it; that is the complete set.

## Scrollbars: one native primitive (decision 1)

Every scrollbar of bw-gui and its apps is `bw_gui.runtime.widgets.Scrollbar` (`bw_gui.runtime.scrollbar.Scrollbar`). `widgets` is a facade over `tkinter.ttk` (`runtime/_ttk_facade.py`): all public ttk names stay available, and only `Scrollbar` is replaced. A coverage test enforces both.

- **Type:** a native `tk.Scrollbar`, not `ttk.Scrollbar`. On Windows that is the slim system scrollbar instead of the clam scrollbar with arrow buttons.
- **Options:** `orient`, `command` and `takefocus` (`bool` or `None`), plus the inherited geometry managers and `set`/`get`. Any other option, whether in the constructor, in `configure`/`config` or by item assignment, raises `TypeError`. Inventory 2026-10-18: apps used `orient`, `command` and `takefocus`; `style=` appeared only in the bw-gui settings dialog, which now uses `ScrollableFrame`; Kartograph's `highlightthickness`/`borderwidth`/`relief` belonged to its own raw tk scrollbars, which are gone.
- **`takefocus=None`** keeps the measured behaviour of the former ttk scrollbars: Tab traversal skipped them, and it skips a native scrollbar by default. `True`/`False` force focusability.
- **Theme:** each scrollbar has a theme listener (`THEME_CONTRACT.md`, owned by the scrollbar, ending with the widget).
  - On win32 a dark theme switches the native control to dark mode (`runtime/_win_dark_controls.py`, `SetWindowTheme(hwnd, "DarkMode_Explorer")`), and a light theme restores the default.
  - Spike: `winfo_id()` is the native `ScrollBar` HWND; the trough measured (23, 23, 23) instead of (240, 240, 240) after the next `update()`. Opt-in live check: `BW_GUI_LIVE_DISPLAY=1 pytest -m live_display tests/live` (`tests/live/test_live_dark_scrollbar.py`).
  - On other platforms the theme colours apply: thumb `panel_strong`, trough `bg_surface`, active `accent_soft`.
- **Wheel over a `ScrollableFrame`'s own scrollbar** (user decision 2026-10-18): one notch scrolls exactly `SCROLLBAR_WHEEL_FACTOR = 3` times as far as over the content. The frame subscribes its scrollbar with `bind_wheel`; that handler runs before Tk's `Scrollbar` class binding and returns `HANDLED` while the content overflows, so the class binding (4 units per notch on win32) no longer adds to bw-gui's step. Formerly both ran and a notch moved 5 times as far, by accident. Touchpad fractions add up through `whole_steps`. Other scrollbars (e.g. next to a `Treeview` or `Listbox`) keep Tk's own wheel behaviour.
- **ttk `TScrollbar` styles** stay configured for scrollbars that ttk itself creates (e.g. a combobox popdown).
- **Guard:** `bw_gui.testing.scrollbar_guard` (apps create no `ttk`/`tk`/`ui.Scrollbar`; its three levels are documented in the module).

