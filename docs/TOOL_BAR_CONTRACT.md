# Tool Bar Contract

A narrow bar of tools beside a page. The most used tools have a fixed place each; similar ones share a slot with a drawer. First user: Korrektor's correction view.

**One model, several views.** `contracts.tool_bar.ToolBarModel` (no Tk) knows what is offered, chosen, ticked, used last and pinned. The bar, the drawer (floating or pinned) and the toolbox at the pointer only draw it, with the same tile.

## Words

| Word | Meaning |
|---|---|
| `ToolItem` | One thing to click. `CHOICE` stays chosen until another of the same `choice` is used, `COMMAND` acts at once, `TICK` is a command that shows on or off. |
| `ToolSlot` | One place on the bar. Its **face** is the item used last, before that its first one. It has a **drawer** if it offers more than one item, `own_content` or is `opens_only`: then the face is a picture of the slot itself, for groups in which none is the obvious one (commands for a selection), or where using the last one again would surprise (a colour). |
| `choice` | Name of a selection. A bar can hold several, e.g. the tool (`""`) and the colour. |
| `ToolBarMemory` | What the program stores: the last used item per slot and the pinned drawer. Entries that fit nothing any more are ignored. |

## Rules of the model

- Slots never change their order by use. Only the face of a slot with several items changes.
- `select(key)` is the same for a click, a key and the program. It never calls back.
- `deselect(choice)` is for a selection of objects that differ; the faces stay.
- Hidden slots (`set_hidden`) keep everything; a pinned drawer is back as soon as its slot is.
- The bar shows shortcuts, it binds none. The program's key table stays the only place that does.

## The bar

```python
bar = ToolBar(page, model, face=picture_of, on_use=use_tool, on_menu=show_bar_menu, side="right")
bar.pack(side="right", fill="y")
...
model.select("wrong")   # e.g. by a key
bar.refresh()
```

- `face(key) -> TileFace` gives a picture (`image`), a drawn icon (`icon`, `ICON_CONTRACT.md`) or a few characters (`text`); for a slot that only opens its drawer (no items, or `opens_only`) it gets the slot's key. It is asked at every refresh: return kept pictures. A picture is never changed in place, a new one is drawn instead.
- **Every tile has the same size.** The picture is centred on 30 x 22 px (at 96 DPI, `face_size` changes it); a larger one raises `ValueError`. Beside it stands the key, or `›` where a drawer opens. A key of several characters ("Strg+Z") is only in the tooltip.
- GRENZE: a disabled tile dims its text and icon, not a picture of the program: Tk cannot fade a picture.
- `on_use(key)` runs exactly once per click, also on the item already chosen, after the model has changed. It may change the model, replace the slots or destroy the bar. If it raises, the previous choice comes back (unless the program chose something else itself) and the exception goes on.
- `refresh()` shows the model as it is and calls nobody back. The model tells nobody that it changed, so the program calls `refresh()` after changing it; after `on_use` the bar does that itself.
- A theme switch draws every tile again; `face` is asked for that too.
- `on_menu(slot_key, point)` is the right click, `None` as key beside the tiles.
- `side` turns the bar into a column or a row, the program packs it. Without room for all tiles it wraps (`FlowFrame`).

## Drawers

```python
bar = ToolBar(page, model, face=picture_of, on_use=use_tool,
              fill=fill_drawer, pin_area=area_below_page, on_pin=lambda _slot: store(model.memory))
```

**Opening.** A click on a slot whose face is a `CHOICE` uses it and opens the drawer; if the drawer was open already it closes, because the user has just picked the face. A click on a slot without items or with `opens_only` only opens or closes. A slot whose face is a command (undo) only acts; its drawer opens by hovering or by `open_drawer(slot_key)`, e.g. for a right click. Hovering opens when the pointer has rested for 250 ms: crossing the bar opens nothing. Hovering is never the only way.

**Closing.** At most one floating drawer is open. It closes

- when a `CHOICE` in it is used, before `on_use` runs. Commands and ticks leave it open: "larger" is clicked several times;
- on Escape through `close_topmost` (it is a `NON_MODAL_POPUP`, so shortcuts keep working while it is open: `blocking(include_menus=True)` does not count it);
- on a click elsewhere. A click the page uses up (`HANDLED`) never reaches the bar, so the page calls `close_drawer()` there;
- when the pointer was inside and has been away for about a third of a second;
- when the window is left or minimised, when its slot goes, and with the bar.

After it closed under a resting pointer, hovering opens it again only once the pointer has left the tile.

**Focus.** The drawer never takes the keyboard focus. Only a click into a field of the program's content does; then leaving with the pointer closes nothing, and closing gives the focus back to where it was.

**Names.** A line below the tiles (pinned: beside them) says what the pointer is on, with its key. No tooltips: they would cover the neighbours.

**Own content.** `fill(slot_key, area, pinned)` puts widgets into an empty frame, for slots with `own_content`. It runs at each opening and at `refill(slot_key)`, which the program calls when the content changed. The widgets act for themselves; the bar reports nothing for them.

**Pinned.** The needle moves the drawer into `pin_area`, an empty frame of the program, usually below the page; pinning another one replaces it. It is no overlay: Escape, a chosen tool and another window leave it open. `on_pin(slot_key | None)` says that `model.memory` has changed. Without `pin_area` there is no needle.

## Toolbox

`bar.open_toolbox(point, slot_keys, on_pick, title=..., fill=None)` shows the tiles of several slots at a point, usually for a right click on the page. Neighbouring slots with one item share a row, a group starts a new one. Own content is shown only with a `fill(slot_key, area)` of its own, because a click there means something else than in the drawer (set it here, not choose it); its widgets act for themselves and call `close_drawer()` first. `ButtonRows` draws a list of lines for either.

- **It only reports.** `on_pick(key)` runs once, after the toolbox has closed; the model stays as it is. So the program can set a mark at the clicked place and keep the current tool.
- Hidden slots are allowed: a command only the toolbox offers ("Einfügen") lives in a slot the program hides on the bar.
- It closes like a drawer, except that leaving it with the pointer closes nothing: it opened beside the pointer, like a menu. Only one of drawer and toolbox floats at a time.

## Guard

`tests/test_tool_bar_model.py` (model), `tests/test_tool_bar_tk.py` (bar), `tests/test_tool_bar_drawers_tk.py` (drawers, toolbox).
