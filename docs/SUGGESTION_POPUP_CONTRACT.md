# Suggestion Popup Contract

A list of suggestions beside a text field, while the user goes on typing. Used by Blattwerk's editor and Korrektor's texts on the page.

```python
from bw_gui.widgets import Suggestion, SuggestionPopup, caret_rect

popup = SuggestionPopup(text, on_accept=insert)
popup.show([Suggestion("Rechenweg fehlt")], caret_rect(text))
```

**Who does what.** The list shows, marks and reports. The program decides what to suggest and in which order, when the list opens and closes, and what accepting inserts.

- `show(items, near, *, width="wide")` replaces what was shown; without items the list closes. `near` is a rectangle on the screen, usually `caret_rect(text)` (`None` if the caret is scrolled away: then `hide()`). It opens below, or above if there is no room. `width` is `compact`, `normal` or `wide`; within it the list follows the longest label, eight rows at most.
- `hide()` closes it. `visible` is the **only** answer to "is it open"; `items` is empty as soon as it is not. Never ask whether the window exists: it is kept and shown again.
- `on_accept(item)` runs exactly once, after the list has closed. It may call `show` again. An exception goes to the caller and leaves a closed list.
- A `Suggestion` may carry `detail_title` and `detail_text`; they stand beside the list while the row is marked. `value` is for the program.

**The focus stays in the text field**, also when the mouse is used. The list never has the keyboard (on Windows the window refuses activation, `runtime.platform.refuse_activation`). A field that commits when it loses the focus can therefore use it.

**No keys.** The program's key table calls the commands (for a text on a canvas `CanvasTextEditor` does it, `suggest=`):

| Command | Returns |
|---|---|
| `move(+1)`, `move(-1)` | `False` if the key was not meant for the list; the caret then moves as usual |
| `accept()` | `False` if no row is marked; Enter then is a new line |
| `hide()` | |

`preselect=True` marks the first row at once. With `preselect=False` no row is marked until the user picks one with an arrow key or the mouse, and going up from the first row takes the mark off again. A pointer that only rests where the list opens picks nothing.

A click marks a row, so its explanation can be read, and a double click takes it. With `click_accepts=True` one click is enough.

**Escape** from outside the text field works through the overlay stack: the open list counts as `MENU` and registers `hide` as its way to close (`OVERLAY_STACK_CONTRACT.md`). Close it with `close_topmost`, not by destroying the window.

**Lifetime.** A theme switch recolours it, also while hidden. If its window is destroyed, the list is closed and the next `show` builds a new one. Showing and hiding leaves no bindings behind.

GRENZE(klick-ohne-fokus): on other systems than Windows a click may still take the focus from the text field.
