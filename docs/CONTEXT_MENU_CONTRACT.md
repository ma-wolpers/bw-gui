# Context Menu Contract

The menu a right click opens, with the popups of the menu bar: same colours, rows, submenus, descriptions, mnemonics and keyboard (`MenuItem`). A native `tk.Menu` would show the colours and font of Windows next to a themed program.

```python
from bw_gui.contracts.screen_geometry import Point
from bw_gui.menu import MenuItem, show_context_menu

show_context_menu(tree, items, Point(event.x_root, event.y_root))
```

- `show_context_menu(widget, items, at) -> ContextMenu | None`. `at` is a position on the screen. The menu opens below and to the right of it, or above and to the left where the monitor ends. No items: nothing opens, `None`.
- **At most one menu is open** per interpreter. Opening one closes the other, whether it is a context menu or the menu bar.
- **Order when a row is picked:** the menu closes, the focus returns to the widget that had it, then the command runs, exactly once. An exception from the command meets a closed menu and goes to Tk as usual.
- **Closing without a command:** Escape (one level back inside a submenu), a click elsewhere, focus elsewhere, leaving or minimising the window, `close()`. If the user clicked into another field, that field keeps the focus.
- It counts as `MENU` in the overlay stack, so `blocking(include_menus=True)` and `close_topmost` treat it like the menu bar (`OVERLAY_STACK_CONTRACT.md`).
- **Nothing accumulates:** the handlers for clicks, focus and the window end when the menu closes.
- A theme switch recolours an open menu.

What the rows do is the program's business. They should call commands the program has anyway; a function that exists only in a context menu is hard to find.

GRENZE(rechtsklick-daneben): a right click beside an open menu closes it only if it opens another one. The menu watches the left button; a watcher for the right one would also see the press that opened it.
