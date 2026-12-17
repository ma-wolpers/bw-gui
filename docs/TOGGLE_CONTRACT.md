# Toggle Contract (Checkbox & Switch)

bw-gui offers exactly two binary controls: **Checkbox** and **Switch**. They look
different because they *mean* different things. Which meaning applies depends on one
question first: **does the control sit in a form with a submit action?**

- **In a form with a submit action** (settings, export, ...), effect timing decides:
  - **Checkbox = staged selection.** Its business effect happens only when the user
    performs the submit action.
  - **Switch = immediate effect.** Its business effect happens on the user
    interaction itself.
- **Without a submit action** everything acts at once, so timing cannot tell the two
  apart; the meaning decides (R8):
  - **Switch = a mode.** It turns a mode or way of working of the program on or off
    (a scoring mode, a view mode, a filter of the main view).
  - **Checkbox = a tick.** It ticks or marks something in the content (an
    expectation is met, an item is done), even though that takes effect at once.

This contract applies to **every binary interactive control**, including menu entries.
Their rendering may differ per surface (form widget, custom menu, native menu); their
classification does not.

Modules (see "Surfaces" below for status):

| Module | Responsibility |
|---|---|
| `bw_gui.widgets.toggles` | `Checkbox`, `Switch` (form widgets) |
| `bw_gui.widgets.count_box` | `CountBox`: a tick that may be set several times (section "Counting") |
| `bw_gui.theming._toggle_assets` | private: role masks → themed PNG image data |
| `bw_gui.theming._toggle_styles` | private: ttk elements, state specs, image lifecycle |
| `bw_gui.menu` | `MenuItem(type="switch" / "checkbox")`, native-menu helpers |
| `bw_gui.testing.checkbutton_guard` | AST guard against raw Tk/ttk checkbuttons in consumer apps |

## Terms

- **Business effect**: the change the control represents becomes effective in the
  running application (the main table re-filters, a mode switches, people are marked
  finished, ...).
- **Runtime/model state**: in-memory app state. A business effect usually shows up here.
- **Persistence**: writing to disk/config. Independent of effect timing. "Immediate
  effect" does **not** mean "saved immediately".
- **Submit action**: an explicit user action that commits or executes the currently
  selected values. Defined by this role, not by a list of button captions.
- **Form with a submit action**: a group of controls whose values are committed
  together by such an action (settings dialog, export dialog, a "Run" form). A
  working view where every interaction acts at once (a correction panel, a toolbar)
  is not one, even if it also has a "Save" button for some other field.
- **Mode**: a way of working or showing of the program itself (how it scores, which
  view it shows, which items the main view lists). **Tick**: a mark on an item of the
  content (an expectation, a task, a page) - the program works the same afterwards,
  only the content changed.
- **Local presentation state**: state *within the same staged form*: selecting or
  deselecting other controls, enabling/disabling controls, a dialog-internal preview,
  filtering the choices shown in the form. Not a business effect.
- **UI state vs. domain state**: a widget's `variable` is UI state. Domain state lives
  in the consumer.

## Rules

| # | Rule | Enforced by |
|---|---|---|
| R1 | A Switch's business effect happens on user interaction and **never depends on a later submit**. A form may mix Switches (immediate) and Checkboxes (effective on submit); only the Switch's own effect must not wait for the submit. | API (`on_change` is required) + review |
| R2 | In a form with a submit action, a Checkbox has **no business effect before submit**. Local presentation state may change immediately. | Convention |
| R3 | In a form with a submit action, `Checkbox.on_select` changes local presentation state only. It never commits, persists or otherwise applies the represented action. | Convention |
| R4 | The widget does not invoke its own `on_change`/`on_select` callback as a consequence of a programmatic `variable.set` or `set_mixed`. External observers and traces are outside the widget's callback contract. | API (tested) |
| R5 | Business effects are never attached to `variable` traces. Traces observe UI state. | Convention |
| R6 | Consumer code uses no raw Tk/ttk checkbuttons and no native menu checkbuttons. Binary menu entries go through bw-gui's menu abstraction. | Guard |
| R7 | Mixed is always derived by the consumer from domain state. | Convention + API (the widget never computes mixed) |
| R8 | Outside a form with a submit action the meaning decides: a **Switch** turns a mode of the program on or off; a **Checkbox** ticks something in the content, and its `on_select` applies the tick at once (there is no submit to wait for). Never a Switch for a tick only because it acts immediately. | Convention |
| R9 | A Checkbox that is one member of a group (the same tick exists for many items, one shown at a time) may show the **Supercheck** (`set_all_selected`) and offer a **group action** (`on_select_all`, Ctrl+click). The consumer derives the Supercheck from domain state and keeps it in sync, like mixed (R7); the group action carries no value - the consumer decides its direction from domain state. Section "Group state and group action". | API (tested) + convention |

"Convention" rules are architecture rules: code review enforces them, the API cannot.

### Why two controls

- A switch *is* a toggle button. Requiring a submit button after flipping it confuses
  users, because it is not what they expect.
- The visual cue differs: "on" implies instant effect, a checkmark only indicates
  selection. Users therefore expect an immediate change from a switch but not from a
  checkbox.
- A checkbox plus submit lets users review their settings before they commit, which
  prevents accidental activation.
- Checkboxes suit batches: the system can apply many changes at once instead of one
  by one.
- Without a submit action the shapes still say something: a switch reads as "the
  program now works differently", a check mark as "this item is done". A list of
  items to tick drawn as switches reads as a list of modes.

**UX heuristic, not a rule:** if users often change a *batch* of settings, checkboxes
plus submit tend to save time; if they often change only a *few single* settings,
switches tend to work better. Use this when designing a flow. Effect timing (R1/R2)
always wins.

### Classifying a control

Ask first: **is there a submit action for this control?**

- **Yes:** ask **when does the control's relevant business effect happen?** Not: when
  is some local variable written or read. On submit -> Checkbox, at once -> Switch.
- **No:** ask **does it switch a mode of the program, or tick something in the
  content?** Mode -> Switch, tick -> Checkbox (R8).

| Example | Why | Control |
|---|---|---|
| "Select all" in an export dialog ticks all entries immediately | submit: ticking is local presentation; exporting only happens on "Export" | Checkbox |
| "Include solutions" immediately updates a page-count preview in the same dialog | submit: the preview is local; nothing is exported or saved | Checkbox |
| A settings field with `live_apply=True` | submit, but the value acts at once | Switch |
| A filter-panel entry immediately re-filters the app's main view | no submit; which items the main view lists is a mode of the view | Switch |
| A menu entry that toggles a view mode when clicked | no submit; a mode | Switch |
| A menu entry whose value is only read by a later "Run" action | staged | Checkbox |
| The scoring mode "Abhakeliste" of an exam (points from ticked expectations) | no submit; how the program scores | Switch |
| One expectation in that list, ticked -> the points are recomputed at once | no submit; a tick on the content | Checkbox |

Filter lists whose result is the app's main view and that apply immediately are
Switches, without exception.

## API

```python
Checkbox(parent, *, text: str, variable: BooleanVar,
         on_select: Callable[[bool], None] | None = None,
         mixed: bool = False, mixed_click_target: bool = True,
         on_select_all: Callable[[], None] | None = None)   # R9

Switch(parent, *, text: str, variable: BooleanVar,
       on_change: Callable[[bool], None],             # required
       mixed: bool = False, mixed_click_target: bool = False)

widget.set_mixed(value: bool) -> None
widget.is_mixed() -> bool
checkbox.set_all_selected(value: bool) -> None      # R9, Checkbox only
checkbox.is_all_selected() -> bool
```

- `on_select`/`on_change` always receive the **requested bool**. The group action
  `on_select_all` receives nothing (R9: the direction is the consumer's decision).
- `command` is reserved: passing it to the constructor or to `configure()` raises
  `TypeError`. There is no argument-less Tk command.
- `variable` must be a `BooleanVar`, `text` must be non-empty.
- **Matrix cells** (the only exception to a visible label): in a grid whose row and
  column headers already label each cell, pass `show_text=False`. The text stays
  mandatory and is shown as a hover tooltip instead, e.g.
  `Checkbox(grid, text="Mathe · Verstecken", variable=v, show_text=False)`.

### Callback timing and mechanism

Callbacks fire only on **user interaction**: click, Space, or `invoke()` (which counts
as simulated user interaction).

The internal `ttk.Checkbutton` is bound to a **widget-owned display variable**, never
to the consumer `variable`. A single write trace on the consumer `variable` mirrors
its value into the display variable and re-renders; it never fires a callback. The
mixed flag lives in Python and is re-asserted as ttk's `alternate` state after every
display write (ttk clears `alternate` whenever its variable changes).

Invariant: outside the moment between Tk's internal toggle and the widget's handler,
**display variable == consumer `variable`**.

### Programmatic changes

`variable.set(...)` changes the consumer variable. External traces fire as usual (not
covered by this contract), the display follows, and the widget's own callback does
**not** fire. This includes calls made from inside the callback. `set_mixed(...)` never
fires the callback either.

### Mixed state

- While `mixed=True`, the value of `variable` is **irrelevant** for the visual and
  aggregate meaning; the display shows the mixed indicator.
- `set_mixed(False)` leaves `variable` untouched; the display then shows its value.
- `variable.set(...)` while mixed changes the value, **keeps** `mixed=True` and keeps
  the mixed display.
- No automatic synchronisation in either direction; the consumer coordinates both,
  derived from domain state.
- A click while mixed resolves to `mixed_click_target` (Switch default `False`,
  Checkbox default `True`).
- Enabling or disabling keeps the mixed display: Tk's compatibility option
  `configure(state=...)` rewrites the state bits and would clear `alternate`, so the
  widget re-renders after every write of `state` (tested).

Reference case: Korrektor's "everyone finished" is a mixed Switch
(`mixed_click_target=False`): mixed when some but not all people are finished; a click
from mixed or "all" requests `False` (reset), a click from "none" requests `True`.

### Group state and group action (Checkbox only, R9)

For a Checkbox that is one member of a group: the same expectation is ticked or not
for every person of an exam, but the panel shows the box of the current person only.

- **Supercheck** (`set_all_selected(True)`): this box is ticked **and** so is every
  changeable box of its group. Members the consumer has locked (e.g. already marked
  finished) do not count. Drawn as a ticked box with a second box stacked behind it.
  - Only visible together with `selected`; an unticked box never shows it, and mixed
    takes precedence.
  - Derived by the consumer from domain state and refreshed after every change.
    The widget never changes it and fires no callback, and it leaves `variable`
    alone.
  - It survives `variable.set` and `configure(state=...)` like mixed.
- **Group action** (`on_select_all`): **Ctrl+click** (Shift tolerated) on an
  **enabled** box calls `on_select_all()` **instead of** `on_select`.
  - The callback gets no argument: only the consumer knows the group, so it decides
    the direction from domain state (e.g. "nobody has the tick -> tick all, else
    untick all") and then refreshes `variable` and `set_all_selected`.
  - No optimistic value is set, so an exception leaves nothing to roll back. It
    reaches Tk's `report_callback_exception`.
  - Ctrl+Alt (AltGr), Command and an undecodable state stay plain clicks.
  - Without `on_select_all`, Ctrl+click is a plain click.
  - A disabled box ignores the group click.
  - While a callback of the box runs, further plain or group clicks do nothing
    (same re-entrancy flag).
  - Mechanism: widget-level press/release bindings that `break` before the class
    bindings (`widgets/_toggle_group.py`).
- **Keyboard:** the widget has no own key for the group action (Ctrl+Space belongs to
  app shortcuts). An app offering one calls the same consumer method from its own
  shortcut.
- `GRENZE:` menu entries (custom menu bar, native menus) support neither the
  Supercheck nor the group action.

### Click sequence

When the handler runs, Tk has already toggled the **display variable**; the consumer
`variable` is untouched.

1. Re-entrancy check (next section).
2. `prev_value = variable.get()`, `prev_mixed = mixed`.
3. `requested = mixed_click_target if prev_mixed else not prev_value`, computed from
   the consumer variable, never from the display variable Tk flipped.
4. `mixed = False`.
5. `variable.set(requested)`: optimistic set. External traces see only `requested`;
   the display follows and re-renders.
6. `callback(requested)` with the re-entrancy flag set (skipped when `on_select` is
   `None`).
7. Clear the flag (`finally`).

### Re-entrancy

A re-entrant invocation (a click or `invoke()` while the widget's own callback is
running) must leave the display variable, the mixed state and the consumer variable
exactly as they were before it. It must not cause a partial state transition and must
not invoke the callback recursively.

Tk toggles the display variable before the handler runs, so the invocation cannot be
prevented; it is neutralised: the handler resets the display variable to
`variable.get()`, re-renders (restoring `alternate` from the unchanged mixed flag) and
returns without touching `variable`, the mixed flag or the callback.

### Exceptions

If the callback raises, the widget restores `variable.set(prev_value)` and the previous
mixed flag, re-renders and **re-raises**. The rollback is an ordinary programmatic
change (external traces see it, the widget callback does not fire). The exception ends
up in Tk's `report_callback_exception`, like every Tk callback. The rollback also
applies when the callback had already changed `variable` itself.

A pending/error mechanism for asynchronous effects is out of scope. A consumer whose
effect fails later resets programmatically with `variable.set(old)`.

## Visual states

States considered: `disabled`, `alternate` (mixed), `selected`, `user1` (Supercheck,
Checkbox only), `active`, `pressed`, `focus`. **`pressed` is intentionally rendered
identically to `active`** and is not a separate visual state.

- Shape: `alternate` → mixed, else `selected` + `user1` → all (Checkbox only; the
  Switch ignores `user1`), else `selected` → on, else off.
- `disabled` wins over every overlay: the muted shape, `active`/`pressed`/`focus`
  ignored.
- Overlay (not disabled): hover if `active` or `pressed`, focus ring if `focus`, both
  if both, else rest.

| disabled | alternate | selected | user1 (Checkbox) | active or pressed | focus | Image |
|---|---|---|---|---|---|---|
| 1 | 1 | any | any | any | any | mixed, muted |
| 1 | 0 | 1 | 1 | any | any | all, muted |
| 1 | 0 | 1 | 0 | any | any | on, muted |
| 1 | 0 | 0 | any | any | any | off, muted |
| 0 | 1 | any | any | 0/1 | 0/1 | mixed + overlay |
| 0 | 0 | 1 | 1 | 0/1 | 0/1 | all + overlay |
| 0 | 0 | 1 | 0 | 0/1 | 0/1 | on + overlay |
| 0 | 0 | 0 | any | 0/1 | 0/1 | off + overlay |

20 images for the Checkbox, 15 for the Switch. The ttk state specs are generated from
this table per control, so priority never depends on code order; all 128 state
combinations are tested for both controls.

State is never conveyed by colour alone: check mark, dash, stacked box and knob
position differ in shape.

The CountBox uses the same table with the shapes off and on only (`alternate` and
`user1` change nothing): 10 images, all 128 combinations tested.

## Scaling

Density `f = tk_scaling / (96 / 72)` (relative to 96 DPI). Supported densities are
exactly **1.0, 1.25, 1.5, 1.75, 2.0**; assets exist for each, nothing is scaled at
runtime. `f` is clamped to `[1.0, 2.0]` and mapped to the nearest supported density,
ties rounding up (1.125 → 1.25, 1.375 → 1.5). Above 200 % the indicator stays at the
2.0 asset.

The density is evaluated on every `configure_ttk_theme` call. There is no DPI
listener: after changing `tk scaling`, call `configure_ttk_theme` (normally via
`apply_theme`).

## Accessibility

- **Native ttk interaction** is retained because the widgets *are*
  `ttk.Checkbutton`s: Tab focus traversal, Space activation, disabled state. Tested.
- **Space is exact**: only plain Space (Shift tolerated) activates a focused toggle. Ctrl+Space and
  Alt+Space (aqua: Cmd/Option+Space) are not an activation - Tk's own `<Key-space>` class binding would
  match them (minimum-set matching); more specific no-op class bindings on `TCheckbutton` (installed by
  the first toggle) override it without `break`, so the keys reach window/application shortcuts
  (`KEYBINDING_CONTRACT.md`, exact modifiers). Tested with real focus (skipped without OS focus).
- **Screen readers**: Tk 8.6 on Windows exposes no usable screen-reader semantics for
  ttk widgets, before and after this change. Not tested, out of scope; the image-based
  indicator neither improves nor worsens it.
- **Visual**: indicator contrast ≥ 3:1 for every registered theme **and every theme
  intensity** (boundary against every bw-gui surface, `SURFACE_COLOURS`; mark/knob against its fill),
  state not by colour alone, visible focus ring, mandatory label that is part of the
  click target. Tested. At low intensities ("dezent", "mittel") the accent alone falls
  below 3:1; a **contrast guard** then shifts the indicator colours in 5 % steps just far
  enough (towards `fg_primary`), so toggles may look slightly stronger than the rest
  of the UI there. At the default intensity nothing is shifted. The mark/knob on the
  accent fill follows the text rule instead (`THEME_CONTRACT.md`, "Text contrast"):
  `fg_on_accent` if it reaches 4.5:1 on the actual fill, otherwise the theme ink with
  the best contrast; on a mid-tone fill the fill is shifted towards `fg_primary` until
  one does. Reason: the CountBox draws its number in that colour.
  Disabled states are exempt, as in WCAG.

## Settings dialog: `live_apply`, Cancel and persistence

- `SettingsFieldSpec.live_apply=True` means: the value takes effect in the running app
  immediately, by being passed to `on_live_apply` (runtime state). It says nothing
  about persistence. Bool fields with `live_apply=True` render as a Switch, with
  `live_apply=False` as a Checkbox.
- `on_commit` is the **configuration-commit interface**: it receives the resulting
  configuration; the consumer decides how and when to persist it.
- **Cancel** (a deliberate settings-dialog decision): staged values revert to their
  initial values, while live-applied values retain their current runtime values. If at
  least one live value changed, the consumer receives this resulting configuration
  (`initial_values` overlaid with the current live values) through `on_commit`.
  `result` stays `None`, because the staged changes were cancelled. This keeps the
  persisted configuration from silently contradicting a runtime state that is already
  in effect.
- Save/Apply behave as before.

## Exclusive choice: `RadioGroup`

Choosing **one of several** options is not a binary control and never a set of
Checkboxes. `bw_gui.widgets.RadioGroup(parent, title=..., options=[(value, label), ...],
variable=StringVar)` stacks one radio button per option with fixed spacing. It follows
the Checkbox semantics (R2/R3): it only writes the chosen value into `variable`; the
business effect happens on the consumer's submit action. Space activates only without
Ctrl/Alt (same exact-modifier rule as the toggles, `widgets/_exact_space.py`).

## Several of many: `CheckList`

Choosing **several of many** options, optionally under group headings, uses
`bw_gui.widgets.CheckList(parent, groups=[(title, [(value, label), ...]), ...],
selected=..., on_select=...)`. It stacks one `Checkbox` per option with fixed spacing.
In a form with a submit action it follows R2/R3: the consumer reads `selected_values()`
(display order) on its submit action; `on_select` receives the new selection after each
click for local presentation only. Without a submit action (a list of ticks, R8)
`on_select` may apply the new selection at once. `set_selected(values)` fires no callback. The list is a plain frame; long lists go
inside a `ScrollableFrame` of the consumer.

## Counting: `CountBox`

A tick that can happen **several times** (a deduction per mistake, a point per
correct item) is not a Checkbox and not a set of Checkboxes:
`bw_gui.widgets.CountBox(parent, text=..., variable=IntVar, maximum=int,
on_change=Callable[[int], None] | None)`.

- **Looks like a Checkbox:** the same box and colours, the count as a bold number on
  the filled box, the empty box for 0. Hover and disabled follow the same state
  table. The number has the colour of the check mark, so it follows the text-contrast
  rule (inverted to dark or light where the fill is too pale or too dark).
- **Click** (or `invoke()`) counts +1 and wraps from `maximum` to 0. **Shift+click**
  counts −1 (from 0 to `maximum`); `invoke(step)` takes any step. Ctrl and Alt do
  not change a click: there is no group action (R9 is Checkbox only). The caption
  is part of the click target; the count changes on release over the box.
- **Callback contract like the toggles:** `on_change` receives the requested count,
  only on user interaction (click, `invoke()`), never on `variable.set`. Sequence:
  `variable.set(requested)` (optimistic), then `on_change(requested)`.
  - Exception: `variable` goes back to the previous count, and the exception reaches
    `report_callback_exception` (also from `invoke()`).
  - Re-entrancy: a click or `invoke()` while the own callback runs does nothing.
- **Classification:** it follows the Checkbox semantics (R2/R3 in a form with a submit
  action, R8 without one: `on_change` applies the count at once). Without a callback
  it only counts `variable`.
- **Disabled:** `state(["disabled"])` greys box, number and caption and ignores
  clicks and `invoke()`; `instate(["disabled"])` asks for it.
- **Mechanism:** a transparent `Frame` with two surface-aware labels (`runtime.widgets`).
  The number label shows the box through a ttk `-image` spec generated from the
  state table (`image_spec`) and the number as centred text (`compound="center"`).
  The number is sized in pixels with the asset density (it grows with the box, not
  with an app's font zoom). The gap to the caption is style padding: inside the
  image it would push the number off the box.
- `GRENZE:` not focusable and no own key; an app offers keys itself (Korrektor: the
  digit keys call `invoke()`). No menu surface.

## Surfaces

| Surface | Checkbox | Switch |
|---|---|---|
| Form widget | `Checkbox(...)` | `Switch(...)` |
| Custom menu bar | `MenuItem(type="checkbox", on_toggle=...)` | `MenuItem(type="switch", on_toggle=...)` |
| Native `tk.Menu` | `add_menu_checkbox(...)` | `add_menu_switch(...)` |

Menu entries receive the requested bool like the widgets and support `mixed`.

## Guard

`bw_gui.testing.checkbutton_guard` scans consumer app sources (not bw-gui itself) and
reports raw Tk/ttk checkbuttons and native menu checkbuttons. The exact set of detected
and deliberately undetected forms is documented in the guard's module docstring.

## Implementation notes (maintainers)

- **Assets**: `tools/build_toggle_assets.py` (stdlib only, signed-distance-field
  coverage) writes one role-mask PNG per control × shape × density to
  `src/bw_gui/assets/toggles/`. Channels are coverage maps, not colours:
  R = fill, G = outline, B = mark/knob, A = focus ring. Re-run the script after
  changing indicator geometry and commit the output.
- **Theming** (`theming/_toggle_assets.py`): reads the masks through
  `AssetRoot(__file__, "../assets/toggles")` (Prinzip F, `FILE_SERVICE_CONTRACT.md`),
  decodes them with the private
  stdlib codec (`theming/_png_codec.py`, 8-bit RGBA only), colours each role from
  the theme (with the contrast guard) and composites to straight-alpha RGBA.
  Data contract: PNG bytes → base64 → `PhotoImage(format="png", data=...)`
  (verified on Tk 8.6.15). Cache key: control, image key, density, resolved colours.
  This renderer serves the toggle primitives and their menu glyphs only (button icons:
  `theming/_icons.py`, `ICON_CONTRACT.md`; both build tools share `tools/_sdf.py`).
- **Lifecycle** (`theming/_toggle_styles.py`, called from `configure_ttk_theme`):
  one unsized `PhotoImage` per control × image key and interpreter, kept alive in
  a registry and reconfigured **in place** on every theme/density change (ttk
  elements reference images by name, so elements are never recreated). Elements are
  created once per *actually active* ttk theme (`style.element_names()` check).
  ttk does not re-measure widgets when an image changes size in place; the
  subsequent `style.configure` on the toggle styles fires `<<ThemeChanged>>`, which
  does - keep that order.
- **Click sequence** lives once in `bw_gui._toggle_flow.ToggleFlow`, shared by the
  widgets and the native-menu helpers.
- **Label gap**: transparent space on the right of every role mask (`LABEL_GAP` in the
  build script), so it scales with the density. Not ttk element padding: for image
  elements that is a *minimum size* (`max(image, padding)`), not spacing.
