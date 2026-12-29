# Pointer Contract

bw-gui is the only place that interprets Tk's wheel `delta`, X11 wheel buttons and
pointer `state` bits. Consumers bind semantic hooks and never see `event.delta`,
`event.num`, `event.state` or Tk sequence strings.

| Module | Responsibility |
|---|---|
| `bw_gui.contracts.pointer` | pure: `wheel_steps`, `StepAccumulator`, `WheelEvent`, `ClickEvent`, `DragEvent`, `Axis`, `Button`, `CancelReason`, `wheel_axis` |
| `bw_gui.runtime.pointer` | Tk side: `bind_wheel`, `bind_click`, `bind_drag`, `on_global_click` |
| `bw_gui.runtime.pointer_group` | `PointerGroup`: one shared tag for many widgets (tables, grids) |
| `bw_gui.runtime.scroll_resolver` | the single wheel handler for `ScrollableFrame` on the router-owned `all` tag |

Every hook binds on the widget's `bwkeys:<path>` tag (before its class bindings) and returns a `Subscription`.

- **Lifecycle:** `remove()` is idempotent, and the subscription is invalidated when the widget is destroyed.
- **Ownership:** each hook's Tcl command belongs to the widget, not to the interpreter root, so a handler and whatever its closure references are released together with the widget (`widget.destroy()` deletes the command after `<Destroy>` was delivered). The public `bind_class` would register on the root; bw-gui uses tkinter's `Misc._bind` on the widget in exactly one place (`pointer._bind`), pinned by a test.
- **Handler return:** handlers return `EventResult`. `HANDLED` stops the Tk event, which also keeps an enclosing `ScrollableFrame` from scrolling.

## Wheel

- **`steps`:** continuous, unit "notch" (1.0 = one detent of a standard wheel), positive towards the content end (down/right).
  - win32: `-delta / 120`
  - x11: button 4 → `-1`, button 5 → `+1`
  - aqua: `-delta` (not verified live)
- **`whole_steps`:** discrete. Per subscription and axis: `acc += steps; whole = trunc(acc); acc -= whole`.
  - There is no time limit and no reset on a direction change; a counter-movement reduces the remainder.
  - The accumulator is dropped only with the subscription.
  - The former 400 ms idea was an unfounded number. Mouse wheels report whole notches, so the remainder is always 0; only touchpads leave remainders, and for them net accumulation matches the physical movement.
- **`axis`:** always `VERTICAL`. Tk 8.6 on Windows does not distinguish horizontal tilt from Shift+wheel. `wheel_axis(event, shift_means_horizontal=True)` makes the Shift interpretation explicit at the consumer.

## Click

`bind_click(widget, handler, *, button=PRIMARY, count=1|2)` uses Tk's own multi-click recognition (system double-click time and radius) via an internal raw sequence. This is gesture recognition, not a shortcut decision.

- On a double click, `count=1` fires for the first press and `count=2` for the second.
- Without a `count=2` subscription, the second press is a normal `count=1` press.
- On a widget with `bind_drag`, use its `on_double` instead of `count=2`: Tk hands a press only to the most specific sequence of a tag, so the drag would never see the second press.

## Pointer groups (many widgets, one behaviour)

`PointerGroup(anchor, name)` binds each gesture once on its own tag `bwptr:<name>:<n>`; `group.add(widget)` only inserts that tag into the member's bindtags (after the widget path and its `bwkeys` tag, before the class tag -- the same position as `bind_click`), `group.discard(widget)` removes it. `group.on_click(handler, *, button, count)` and `group.on_wheel(handler)` behave like `bind_click`/`bind_wheel`, and `group.on_focus_change(*, on_gained, on_lost)` like `on_focus_change` of `WIDGET_EVENTS_CONTRACT.md` (several callbacks of one kind run in subscription order -- e.g. commit, then focus-out of a table cell); the event's `widget` is the member that received it. Differences by design: one wheel accumulator per group and no per-member lifecycle (destroyed members just disappear). Members of a group with a wheel handler count as wheel-subscribed for the scroll resolver (rule 2). Use it for tables that rebuild many cells; measured with 2000 cells: adding members costs about a third of raw `widget.bind`, while per-widget `bind_click`+`bind_wheel` cost ~45 µs more to bind and ~130 µs more to destroy per widget.

## Global click observer

`on_global_click(anchor, handler, *, button=PRIMARY, owner=None) -> Subscription` observes every press of `button` in all toplevels of the interpreter. It runs on the `all` router as an observer: it sees the press only if no earlier bindtag consumed it, and it can never consume the press (the handler result is ignored). Typical use: commit an inline edit when the user clicks elsewhere. It replaces consumer `bind_all("<Button-1>", ...)`.

Lifetime: without `owner` the subscription lives as long as the interpreter (the router does). `owner=<widget>` (or a wrapper that delegates `bind`/`str` to one, such as `ScrollablePopupWindow`; matched by Tk path) bounds it to that widget: on the owner's `<Destroy>` the observer is **removed** from the router (`remove()`, not only invalidated, because the router outlives the owner). A descendant's destroy does not end it. The owner does not filter presses; a dialog that only cares about presses inside itself filters on `ClickEvent.widget`.

## Drag

`bind_drag(widget, *, on_start, on_move, on_end, on_cancel, on_double, button, threshold=0, cancel_on_escape=False, consume_when=None, resume_within=0)`:

- **Press:** creates a candidate. `on_start` fires at press (threshold 0) or when the threshold is first exceeded.
- **Grab:** Tk's implicit grab delivers motion and release across widget and window borders. bw-gui never calls `grab_set`.
- **Release:** also outside the widget, gives `on_end` with valid root coordinates.
- **Modifiers:** `start_modifiers` is frozen at press; `modifiers` is the current state.
- **Exclusive gesture:** `consume_when(modifiers)` is evaluated at press. If true, press, motion and release stop the Tk event, so class bindings (a `Text` starting its own selection) never see the gesture. If false there is no drag and the press stays native.
- **Cancel:**
  - Focus loss of the toplevel gives `on_cancel(FOCUS_LOST)`.
  - With `cancel_on_escape`, a temporary gesture subscription exists while the drag is active. Every bw-gui key dispatcher (`bwkeys:*`, toplevel, `all`) checks it before all roles, so an exact Escape cancels regardless of focus within the toplevel. The subscription is removed on end, cancel, exception and destroy, and it never appears in shortcut conflict analysis.
  - Limit: a native class binding that consumes Escape earlier would win.
- **Dropouts:** `resume_within` (ms; `contracts.pointer.DRAG_RESUME_MS` = 250 is the recommended value, 0 = off) bridges a button that drops out for a moment (wireless mouse, worn switch), which otherwise splits one drag into several.
  - The release of a started drag that went at least 5 px from its start is held back that long. Clicks never wait.
  - A press on the widget meanwhile continues the same drag: `on_move`, no second `on_start`; start and `start_modifiers` stay. The time is taken from the event timestamps, so a busy program does not join a later, deliberate drag.
  - Otherwise `on_end` follows with the event of the release. It comes at once if a key is pressed (modifiers aside; the key then acts on the finished drag and is not consumed), the toplevel loses the focus, or a later press begins.
  - Limit: a press on **another** widget within the time is handled before `on_end`.
  - Limit: a longer gap (reconnecting) ends the drag; 250 ms is an estimate, not a measurement.
- **Double press:** `on_double(DragEvent)` is asked at the second press of a double click (Tk's recognition), before `on_start`.
  - The first press has been reported completely before (`on_start`, `on_end`).
  - `HANDLED` uses the press up: no drag, and motion and release of it report nothing. Any other result begins a drag as usual.
  - A third quick press is an ordinary press again.
  - A press that resumes a drag after a dropout (`resume_within`) is never a double press. `consume_when` is asked first.
  - An exception leaves no drag behind. The callback may delete canvas items, move the focus and open an editor.
- **Destroy:** the widget being destroyed silently discards the state.
- **Exceptions:** an exception in a callback resets the drag (reported by Tk); no further callback of that drag runs.
- **Re-entrancy:** callbacks may destroy the widget but must not start a new drag.

## Scroll resolver (`ScrollableFrame`)

The candidate is the **nearest registered `ScrollableFrame` along the widget hierarchy**. Registration order plays no role.

1. **Search boundary:** from `event.widget` upwards to and including its toplevel, never beyond (bugfix 10).
2. **Native widgets first:**
   - `Text`, `Listbox` and `ttk.Treeview` that can scroll in the wheel direction are responsible.
   - Scrollbars always consume the wheel.
   - A combobox never does (user decision 2026-12-17): the resolver removes Tk's `TCombobox` wheel binding once per interpreter, so the wheel over a closed list scrolls the surrounding frame and never changes the value (`widgets.Combobox` creates the resolver).
   - So does any widget with its own `bind_wheel`.

   Tk's class bindings of these widgets do not `break`, so before this rule a surrounding frame scrolled as well (bugfix 8, measured).
3. **Nearest overflowing frame:** the nearest frame that overflows on its axis scrolls by the accumulated whole notches. A frame that does not overflow passes the wheel outward (deliberate change). There is no chaining at the content end.
4. **Own frame parts:** wheel events on a frame's outer frame or own scrollbar resolve to that frame (bugfix 9).
5. **No candidate:** nothing happens.

## Hover and canvas items

`bind_hover(widget, *, on_enter=None, on_leave=None, on_motion=None)` (`bw_gui.runtime.pointer_hover`) reports `HoverEvent(x, y, x_root, y_root, widget)` for the pointer entering, moving over and leaving the widget, for its own events only. It replaces consumer `<Enter>`/`<Leave>`/`<Motion>` bindings. Hover is never consumed, so handler results are ignored.

`bind_canvas_item(canvas, tag, *, on_click=None, on_double_click=None, on_enter=None, on_leave=None)` puts primary-button and hover hooks on the canvas items with `tag` (or an item id) and replaces consumer `canvas.tag_bind(...)`.

- Like `tag_bind` without `add`, a new hook for the same tag and kind **replaces** the previous one, so re-rendering a graph rebinds its tags without piling up. The replaced callback is released, and removing a replaced subscription is a no-op.
- A double click reports `on_click` for the first press and `on_double_click` for the second, using Tk's multi-click recognition as in `bind_click`.
- Tk runs canvas item bindings independently of the widget's bindtags. An item hook therefore cannot stop widget-level pointer hooks, and its result is ignored (1:1 to `tag_bind`).

