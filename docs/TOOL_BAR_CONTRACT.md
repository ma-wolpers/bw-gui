# Tool Bar Contract

A narrow bar of tools beside a page. The most used tools have a fixed place each; similar ones share a slot with a drawer. First user: Korrektor's correction view.

**One model, several views.** `contracts.tool_bar.ToolBarModel` (no Tk) knows what is offered, chosen, ticked, used last and pinned. The bar, the drawer (floating or pinned) and the toolbox at the pointer only draw it, with the same tile.

## Words

| Word | Meaning |
|---|---|
| `ToolItem` | One thing to click. `CHOICE` stays chosen until another of the same `choice` is used, `COMMAND` acts at once, `TICK` is a command that shows on or off. |
| `ToolSlot` | One place on the bar. Its **face** is the item used last, before that its first one. It has a **drawer** if it offers more than one item or `own_content`. |
| `choice` | Name of a selection. A bar can hold several, e.g. the tool (`""`) and the colour. |
| `ToolBarMemory` | What the program stores: the last used item per slot and the pinned drawer. Entries that fit nothing any more are ignored. |

## Rules of the model

- Slots never change their order by use. Only the face of a slot with several items changes.
- `select(key)` is the same for a click, a key and the program. It never calls back.
- `deselect(choice)` is for a selection of objects that differ; the faces stay.
- Hidden slots (`set_hidden`) keep everything; a pinned drawer is back as soon as its slot is.
- The bar shows shortcuts, it binds none. The program's key table stays the only place that does.
