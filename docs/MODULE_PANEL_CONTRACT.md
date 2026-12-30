# ModulePanel contract

`bw_gui.widgets.ModulePanel` is a side panel made of collapsible modules. The user picks how the modules are arranged. It is meant for working panels with one core area and several tool areas, for example the correction panel of the Korrektor: "Bewerten" is the core, "Supersymbol" is a tool (it offers no choice of layout).

## Building blocks

| Part | Widget |
|---|---|
| Panel | `ModulePanel` (a `ttk.Frame`) |
| Module | `CollapsibleSection`; the consumer builds into `module.content` |
| Layout buttons, tab row | `SegmentedButtons` (`Segmented.TButton` / `SegmentedActive.TButton`) |
| Scrolling | one `ScrollableFrame` (`panel.scroll`) for the whole panel |

`panel.top_row` holds the layout buttons on its right. The consumer may put its own widgets on the left.

## Layouts

| Layout | What the user sees |
|---|---|
| `stack` (default) | All visible modules one below the other, in the order of `add_module`. |
| `columns` | Primary modules in the left column, tool modules in the right column, both columns the same width. With no tool or no primary module there is a single column. |
| `tabs` | Primary modules on top. Below them is a tab row with one tab per tool, and below that only the chosen tool. The shown tool is always open: choosing a collapsed tool opens it, and a click on its arrow is ignored. |

`layout_options` says which layouts the user may choose. With `()` there are no buttons and the modules are always stacked. A stored layout that is not offered becomes `stack`, so nobody is caught in a layout without a button to leave it. `select_layout` refuses such a layout with a `ValueError`.

Modules never scroll on their own; the whole panel scrolls. A block whose height follows its content (for example `ZoomableDocText(fit_content=True)`) stays fully visible.

## State and callbacks

- `ModulePanelState(layout, collapsed, active_tab)` describes what the user arranged.
  - `collapsed` is a set of module keys.
  - `active_tab` is `None` for the first tool.
  - `normalized()` turns an unknown stored layout into `stack`; the panel does the same with one it does not offer.
- `on_change(state)` runs only after a **user action**:
  - a layout button,
  - the arrow or title of a module,
  - a tab,
  - `select_layout` / `select_tab`, which act like a click.
- If `on_change` raises, the previous state is shown again and the exception is re-raised (the same rule as in `TOGGLE_CONTRACT.md`). Side effects the callback already caused cannot be undone by the panel.
- `set_state(state)` and `set_module_hidden(key, hidden)` are programmatic. They never call `on_change`.
- Persistence is the consumer's job. bw-gui stores nothing.

## Hidden modules

`set_module_hidden(key, True)` removes a module from every layout and from the tab row, for example a tool that exists in only one step of a workflow. Its collapsed state stays in the panel state.

## Mechanics (why it is built this way)

- **Tk cannot re-parent a widget.** All modules and the tab row are therefore children of `panel.scroll.content`. They are placed with `grid(in_=column)` into one of two column frames.
- **Stacking order.** The column frames are created before the modules, because a later sibling is drawn above an earlier one. `tkraise()` after every placement keeps it that way.
- **The tab row rebuilds its buttons only when the set of tools changes.** A tab click runs the layout from the clicked button's own command, and that command must not destroy its button.
