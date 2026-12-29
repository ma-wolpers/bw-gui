# Canvas Text Editor Contract

`bw_gui.widgets.CanvasTextEditor(canvas, *, after_close=None)` puts one text field over a spot of a canvas. The CardBoard uses it for its cells and cards, Korrektor for text on an exam page.

## Two looks

| | Field in a box (`look=None`) | Text on the page (`look=CanvasTextLook(family, size_px, ink, paper, bold=False)`) |
|---|---|---|
| Colours | theme | the page's own (content, not appearance); only the focus ring is the theme's `accent` |
| Place | fills the box | its top left letter stands at the box's top left corner, where the drawn text will stand |
| Size | the box's width; height by `rows` or `min_height` | grows with the text, never wraps |

## `open(target, box, text, *, original, on_done, look=None, single_line=False, rows=3, min_height=None, validate=None, suggest=None)`

- `target` is any value of the caller; the editor hands it back and never looks into it.
- An editor already open is left first (`leave`).
- `original` is the text as stored now: committing the same again reports nothing. `original=None` means a new text, which is reported in any case, also when empty.
- `on_done(text)` gets the text without surrounding white space, **exactly once and after the editor is closed**. It may redraw the canvas and open the next editor. If it raises, the editor is closed already and Tk reports the error.
- `validate(text)` is asked for a text that differs from `original`: `None` accepts, a message keeps the editor open and stands below the field, `TextRejection(message, replacement)` puts a suggestion into the field as well.

## Suggestions

`suggest(typed) -> Iterable[Suggestion]` is asked after every change of the text, for a new text (`original=None`) also at once. What it returns stands in a `SuggestionPopup` below the field; nothing returned closes the list. A suggestion's `value` is the **whole text** it stands for.

- No row is marked at first. ↓ and ↑ mark one; Enter takes the marked one and otherwise stays what it is without a list. One click takes a row.
- Taking a suggestion fills the field and reports nothing: the text can still be changed, and `commit` or `leave` reports it like a typed one. The list stays closed until the user changes the text.
- **Escape closes the list first**, a second Escape the editor.
- The list closes with the editor, and when the canvas scrolls under it. `editor.suggestions.visible` says whether it is open.
- The editor binds these keys itself, because Enter and Escape are its keys already; a second binding on the field would be a conflict.

## Ending

| | Reports | Rejected text |
|---|---|---|
| `commit()`: Ctrl+Enter, with `single_line` also Enter | yes | stays open with the message |
| `leave()`: focus loss, another `open` | yes | discarded, nobody sees the message |
| `cancel()`: Escape (without an open list) | no | – |

- Every ending closes the editor for good, calls `after_close(target)` and then reports.
- Before `canvas.delete("all")` the caller ends the editor itself. Deleting its canvas window would leave the field behind.
- After a new layout or zoom the caller calls `move(box)`. A page text needs a new `open` if its font size changes.
- The keys are bound on the field only, so they never reach the window's shortcuts.

GRENZE: Tk cannot turn a text field. A caller whose text is turned edits it upright.

Tests: `tests/test_canvas_text_editor.py`, `tests/test_card_board_inline_edit_tk.py`.
