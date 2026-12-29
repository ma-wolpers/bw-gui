"""Text editor placed over a spot of a canvas (``docs/CANVAS_TEXT_EDITOR_CONTRACT.md``).

One `WrappedTextField` in a canvas window. At most one editor is open per canvas;
opening another leaves the open one first (`leave`). Two looks:

- **Field in a box** (``look=None``): a themed field that fills the box given, e.g. a
  cell or a card of the CardBoard.
- **Text on the page** (`CanvasTextLook`): the text stands where it will stand, in its
  own font, ink and paper, with its top left corner at the box's. It never wraps and
  grows with what is typed. These colours belong to the page, not to the theme.

Keys: Ctrl+Enter commits, Escape cancels; with ``single_line`` Enter commits too,
otherwise it starts a new line. Losing the focus is `leave`.

Suggestions (``suggest``): whole texts to pick from, in a `SuggestionPopup` below the
field. While it is open, the arrow keys mark a row, Enter takes the marked one, a click takes
the clicked one, and Escape closes only the list.

The editor positions nothing by itself and knows no layout: the caller gives the box
and calls `move` after a new layout. Before ``canvas.delete("all")`` it must call
`leave` or `cancel`, or the field stays behind without its canvas window.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from tkinter import font as tkfont
from typing import Any, Union

from ..contracts.events import EventResult
from ..contracts.key_spec import KeySpec
from ..contracts.screen_geometry import Rect
from ..runtime import widgets as tui
from ..runtime.widget_events import on_focus_change, on_resize, on_text_modified
from ..runtime.widget_keys import WidgetShortcutBinder
from ..theming._theme_manager import get_theme
from .field_error import FieldErrorLabel
from .suggestion_popup import Suggestion, SuggestionPopup
from .wrapped_text_field import WrappedTextField

Box = tuple[float, float, float, float]

TextDone = Callable[[str], object]
"""Receives the committed text."""

TextSuggest = Callable[[str], Iterable[Suggestion]]
"""Suggestions for what is typed so far; a suggestion's ``value`` is the whole text it stands for."""

_FIELD_INSET = 2
"""Distance between a box and the field in it."""
_PAGE_INSET = 4
"""Edge of a page text (focus ring 1 + padding 3); the field starts that much further out, so the text itself does not move."""
_PAGE_ERROR_WIDTH = 240
"""Width at which an error message below a page text wraps (a field in a box takes the box's width)."""
_PAGE_ROOM = 6
"""Room right of the longest line, so that the caret and the next letter are visible before the field has grown."""


@dataclass(frozen=True)
class TextRejection:
    """A rejected text plus a suggestion the editor puts into the field.

    Returned by a `TextValidator` instead of a plain message when the consumer
    knows a text that *would* be accepted (e.g. ``"Titel (Kopie)"`` when
    ``"Titel"`` already exists). The editor stays open, shows *message* below
    the field and replaces the field text with *replacement*; a second Enter
    accepts it (it is validated again like any typed text).

    Attributes:
        message: Error message shown below the field.
        replacement: Text that replaces the field content.
    """

    message: str
    replacement: str


TextValidator = Callable[[str], Union[str, TextRejection, None]]
"""Error message (or a `TextRejection` with a suggestion) for a text, ``None`` to accept it."""


@dataclass(frozen=True)
class CanvasTextLook:
    """How a text looks on its page: content of the page, therefore no theme colours.

    Attributes:
        family: Font family.
        size_px: Font size in pixels.
        ink: Text and caret colour.
        paper: Colour behind the text.
        bold: The bold of that family.
    """

    family: str
    size_px: int
    ink: str
    paper: str
    bold: bool = False


class CanvasTextEditor:
    """At most one open text editor on a canvas; see the module docstring."""

    def __init__(self, canvas: Any, *, after_close: Callable[[Any], object] | None = None) -> None:
        """Bind to the canvas.

        Args:
            canvas: Canvas the editor is placed on (``create_window``).
            after_close: Called with the edited target after every close (commit or
                cancel), before the text is reported, e.g. to give the canvas the focus.
        """
        self._canvas = canvas
        self._after_close = after_close
        self._frame: Any = None
        self._field: WrappedTextField | None = None
        self._error: FieldErrorLabel | None = None
        self._window: int | None = None
        self._target: Any = None
        self._box: Box = (0.0, 0.0, 0.0, 0.0)
        self._min_height: int | None = None
        self._font: tkfont.Font | None = None
        self._original: str | None = None
        self._validate: TextValidator | None = None
        self._on_done: TextDone | None = None
        self._suggest: TextSuggest | None = None
        self._suggestions = SuggestionPopup(canvas, self._take_suggestion, preselect=False, click_accepts=True)
        self._suggested_at: tuple[int, int] | None = None
        self._taken: str | None = None

    @property
    def is_open(self) -> bool:
        """True while an editor is on the canvas."""
        return self._field is not None

    @property
    def target(self) -> Any:
        """What is being edited (as given to `open`), ``None`` when closed."""
        return self._target

    @property
    def error_message(self) -> str:
        """Validation message shown below the field (``""`` when none or closed)."""
        return self._error.message if self._error is not None else ""

    @property
    def field(self) -> WrappedTextField | None:
        """The open text field, ``None`` when closed."""
        return self._field

    @property
    def suggestions(self) -> SuggestionPopup:
        """The list of suggestions, e.g. to ask whether it is open."""
        return self._suggestions

    def open(
        self,
        target: Any,
        box: Box,
        text: str,
        *,
        original: str | None,
        on_done: TextDone,
        look: CanvasTextLook | None = None,
        single_line: bool = False,
        rows: int = 3,
        min_height: int | None = None,
        validate: TextValidator | None = None,
        suggest: TextSuggest | None = None,
    ) -> None:
        """Open over *box* with *text*; an editor already open elsewhere is left first (`leave`).

        Args:
            target: What is edited; the editor only hands it back (`target`, ``after_close``).
            box: Canvas box to cover; for a text on the page only its top left corner counts.
            text: Initial text.
            original: The text as it is stored now: committing the same again reports
                nothing. ``None`` = a new text, reported in any case.
            on_done: Receives the committed text, exactly once, after the editor is closed.
            look: Text on the page (see module docstring); ``None`` = themed field in the box.
            single_line: Enter commits instead of starting a new line.
            rows: Text lines of a field in a box.
            min_height: A field in a box is as high as the box, but at least this many
                pixels; ``None`` = as high as its ``rows``.
            validate: Error message (or `TextRejection`) for a text that differs from
                *original*, ``None`` to accept.
            suggest: Asked for suggestions after every change of the text, for a new one
                (``original=None``) also at once.
        """
        self.leave()
        frame = tui.Frame(self._canvas)
        field = WrappedTextField(frame, height=rows)
        field.pack(fill="both", expand=True)
        field.load(text)
        wraplength = int(box[2] - box[0] - 8) if look is None else _PAGE_ERROR_WIDTH
        self._error = FieldErrorLabel(frame, wraplength=wraplength, padx=4, pady=(2, 4))
        self._frame, self._field, self._target, self._original = frame, field, target, original
        self._box, self._min_height, self._validate, self._on_done = box, min_height, validate, on_done
        self._font = self._dress(field, look) if look is not None else None
        x, y, size = self._geometry()
        self._window = self._canvas.create_window(x, y, window=frame, anchor="nw", **size)
        self._place()
        self._bind_keys(field, single_line)
        on_focus_change(field.text, on_lost=lambda _change: self.leave())
        on_text_modified(field.text, lambda _text: self._on_typed())
        on_resize(frame, lambda _event: self._follow_field())
        field.text.focus_set()
        field.text.mark_set("insert", "end")
        self._suggest, self._taken = suggest, None
        if original is None:
            self._show_suggestions()

    def _bind_keys(self, field: WrappedTextField, single_line: bool) -> None:
        """Bind the field's keys (module docstring); one that finds nothing to do goes on to the text."""

        def enter() -> bool:
            """Take the marked suggestion, else end a single line, else start a new one."""
            if self._suggestions.accept():
                return True
            if single_line:
                self.commit()
            return single_line

        def escape() -> bool:
            """Close the list, or without one the editor."""
            if self._suggestions.visible:
                self._suggestions.hide()
            else:
                self.cancel()
            return True

        def commit() -> bool:
            """End the text as it stands."""
            self.commit()
            return True

        keys = WidgetShortcutBinder(field.text)
        actions: tuple[tuple[str, str, Callable[[], bool]], ...] = (
            ("Ctrl+Enter", "commit", commit),
            ("Enter", "enter", enter),
            ("Escape", "escape", escape),
            ("Up", "suggestion_up", lambda: self._suggestions.move(-1)),
            ("Down", "suggestion_down", lambda: self._suggestions.move(1)),
        )
        for notation, name, action in actions:
            binding_id = f"bw_gui.canvas_text.{name}"
            keys.bind(
                KeySpec.parse(notation), lambda _event, act=action: EventResult.HANDLED if act() else None,
                binding_id=binding_id, intent=binding_id, allow_when_text_input=True,
            )

    def _dress(self, field: WrappedTextField, look: CanvasTextLook) -> tkfont.Font:
        """Give the field the look of its page text; returns the font it is measured with."""
        weight = tkfont.BOLD if look.bold else tkfont.NORMAL
        font = tkfont.Font(root=self._canvas, family=look.family, size=-max(1, look.size_px), weight=weight)
        accent = get_theme()["accent"]
        field.text.configure(
            font=font, foreground=look.ink, background=look.paper, insertbackground=look.ink, wrap="none", borderwidth=0,
            padx=_PAGE_INSET - 1, pady=_PAGE_INSET - 1, highlightthickness=1, highlightbackground=accent, highlightcolor=accent,
        )
        return font

    def _geometry(self) -> tuple[float, float, dict[str, float]]:
        """Top left corner and size of the canvas window (see `open` for the rules)."""
        x0, y0, x1, y1 = self._box
        if self._font is not None and self._field is not None:
            lines = self._field.get_raw().split("\n")
            width = max(self._font.measure(line) for line in lines) + _PAGE_ROOM + 2 * _PAGE_INSET
            if self.error_message:
                width = max(width, _PAGE_ERROR_WIDTH + 2 * _PAGE_INSET)
            return x0 - _PAGE_INSET, y0 - _PAGE_INSET, {"width": width}
        size: dict[str, float] = {"width": x1 - x0 - 2 * _FIELD_INSET}
        if self._min_height is not None:
            size["height"] = max(y1 - y0 - 2 * _FIELD_INSET, self._min_height)
        return x0 + _FIELD_INSET, y0 + _FIELD_INSET, size

    def _place(self) -> None:
        """Put the window where box and text want it (no-op when closed)."""
        if self._window is None or self._field is None:
            return
        if self._font is not None:  # a page text: its height is that of its lines (plus an error message)
            self._field.text.configure(height=self._field.get_raw().count("\n") + 1)
        x, y, size = self._geometry()
        self._canvas.coords(self._window, x, y)
        self._canvas.itemconfigure(self._window, **size)

    def move(self, box: Box) -> None:
        """Follow a new layout: place the open editor over *box* (no-op when closed)."""
        self._box = box
        self._place()

    # -- suggestions ---------------------------------------------------------------

    def _on_typed(self) -> None:
        """The text changed: a page text grows, and other suggestions fit."""
        if self._field is None:
            return
        self._place()
        self._show_suggestions()

    def _show_suggestions(self) -> None:
        """Show what fits the text below the field; nothing for a text that was just taken from the list."""
        if self._field is None or self._suggest is None:
            return
        typed = self._field.get()
        if typed == self._taken:
            return
        self._taken = None
        text = self._field.text
        self._canvas.update_idletasks()  # the field has its new size and place only then
        if self._field is None:  # something that was waiting closed the editor
            return
        self._suggested_at = (int(text.winfo_rootx()), int(text.winfo_rooty()))
        left, top = self._suggested_at
        near = Rect(left, top, left + int(text.winfo_width()), top + int(text.winfo_height()))
        self._suggestions.show(self._suggest(typed), near, width="compact")

    def _take_suggestion(self, suggestion: Suggestion) -> None:
        """Put the picked text into the field, where it can still be changed; nothing is reported yet."""
        if self._field is None:
            return
        self._taken = str(suggestion.value).strip()
        self._field.set(str(suggestion.value))
        self._field.text.mark_set("insert", "end")

    def _follow_field(self) -> None:
        """The canvas was scrolled or laid out anew under an open list: close it, it would stay behind."""
        if self._field is None or not self._suggestions.visible:
            return
        if (int(self._field.text.winfo_rootx()), int(self._field.text.winfo_rooty())) != self._suggested_at:
            self._suggestions.hide()

    def leave(self) -> None:
        """The user leaves the editor (focus loss, or another editor opens): close it in any case.

        The one rule for leaving: a valid text is committed, an invalid one
        is discarded (`commit(from_focus=True)`). Opening another editor must never
        keep this one open -- its frame and error label would stay orphaned on the
        canvas with nothing left to close them.
        """
        self.commit(from_focus=True)

    def commit(self, *, from_focus: bool = False) -> None:
        """Close and report the text (rules: `open`; no-op when closed).

        Args:
            from_focus: The editor is being left (`leave`) -- an invalid text is
                discarded instead of being shown (a `TextRejection`'s suggestion too:
                nobody sees it, so it must not be committed silently).
        """
        if self._field is None:
            return
        text = self._field.get()
        changed = self._original is None or text != self._original.strip()
        if changed and self._validate is not None:
            error = self._validate(text)
            if error:
                if from_focus:
                    self.cancel()
                else:
                    self._reject(error)
                return
        on_done = self._on_done
        self._close()
        if changed and on_done is not None:
            on_done(text)

    def _reject(self, error: str | TextRejection) -> None:
        """Keep the editor open: show the message, and put a `TextRejection`'s suggestion into the field.

        The cursor goes to the end of the suggestion so the user can append to it
        or accept it right away with Enter.
        """
        message = error
        if isinstance(error, TextRejection):
            message = error.message
            if self._field is not None:
                self._field.set(error.replacement)
                self._field.text.mark_set("insert", "end")
        if self._error is not None:
            self._error.show(str(message))
            self._place()

    def cancel(self) -> None:
        """Close without reporting (no-op when closed)."""
        if self._field is not None:
            self._close()

    def _close(self) -> None:
        """Forget everything first, then remove the widgets: destroying them fires focus events that must find it closed."""
        frame, window, target = self._frame, self._window, self._target
        self._frame, self._field, self._error, self._window, self._target = None, None, None, None, None
        self._validate, self._on_done, self._font, self._original, self._suggest = None, None, None, None, None
        self._suggestions.hide()
        if window is not None:
            self._canvas.delete(window)
        if frame is not None:
            frame.destroy()
        if self._after_close is not None:
            self._after_close(target)
