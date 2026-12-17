"""Modal form dialog: several text fields asked together in one window instead of one prompt each.

Consumers that need several answers at once (e.g. "Name? Klasse? Fach?") call
:meth:`FormDialogService.askform` once instead of chaining single-field prompts. The
one-line text prompt (``TextPromptDialogService.askstring``) is the single-field case
of the same dialog class (``_FormDialog``), so both share layout, keys, validation
display and modal mechanics.

Contract:

- Synchronous: blocks until OK or cancel; returns ``{key: text}`` for every field, or
  ``None`` for Abbrechen, Escape or the window's close button.
- Validation never opens a second popup: a field's message is shown inline directly
  below that field (``FieldErrorLabel``), the dialog stays open, the focus goes to the
  first rejected field, and the next edit of that field clears its message.
- Invalid specs (no fields, empty or duplicate keys, a broken choice field) raise
  ``ValueError`` before anything is shown.
- A field with ``choices`` is a read-only selection list instead of a text entry; its
  result value is the chosen option's **key** (labels are only shown). Everything else
  (inline errors, form validator, Enter/Escape) works the same for both kinds.
- The fields sit in a `ScrollableFrame` (scroll SSOT) capped at a share of the monitor's
  work area: a short form shrink-wraps exactly as before, a long one (e.g. one row per
  item to assign) scrolls instead of running off the screen. Intro and buttons stay put.
- Long field labels wrap (`_LABEL_WRAP`) instead of widening the window.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import tkinter as tk
from tkinter import ttk
from tkinter import simpledialog as _tk_simpledialog

from bw_gui.runtime import widgets

from ._modal import _bind_dialog_keys, _resolve_parent, _run_modal
from .choice_option import ChoiceOption


TextValidator = Callable[[str], "str | None"]
"""Checks one field's text: an error message keeps the dialog open, ``None`` accepts it."""

FormValidator = Callable[[Mapping[str, str]], "tuple[str, str] | None"]
"""Checks all values together: ``(field key, message)`` keeps the dialog open, ``None`` accepts."""

_PROMPT_WIDTH = 520
"""Minimum width of the dialog in pixels (also the wrap length of intro texts plus padding)."""

_LABEL_WRAP = 240
"""Wrap length of field labels in pixels: a long label (a sentence to assign) grows in height, not width."""

_FIELDS_HEIGHT_SHARE = 0.6
"""Share of the monitor's work area the fields may take before they scroll (intro and buttons come on top)."""


@dataclass(frozen=True)
class FileBrowse:
    """A "Durchsuchen…" button next to a field that fills in the path of one chosen file.

    Attributes:
        filetypes: ``(description, pattern)`` pairs for the file dialog, e.g.
            ``(("Blattwerk-Klausur", "*.kbw"),)``.
        title: Title of the file dialog.
    """

    filetypes: Sequence[tuple[str, str]] = ()
    title: str = "Datei wählen"


BROWSE_BUTTON_TEXT = "Durchsuchen…"


@dataclass(frozen=True)
class FormField:
    """One field of a form: a text entry, or a read-only selection list when ``choices`` is given.

    Attributes:
        key: Stable, non-empty identifier; the result maps it to the entered text
            (text field) or to the chosen option's key (choice field). Unique within one form.
        label: Text left of the entry, wrapped at `_LABEL_WRAP`; ``""`` lets the entry
            use the full width.
        initial: Text inserted at start (the first text field's text is also selected);
            for a choice field the key of the preselected option (``""`` = the first).
        validate: Optional check of this field's text (see :data:`TextValidator`).
        show: Optional mask character (e.g. ``"*"``).
        browse: Optional :class:`FileBrowse`: a button right of the entry opens the
            file dialog (starting in the folder of the current text) and replaces the
            text with the chosen path; cancelling leaves the text as it was. The field
            stays an ordinary text field (paths can still be typed or pasted).
        choices: Optional :class:`ChoiceOption` list: the field becomes a read-only
            selection list showing the labels, in this order (keys unique, at least
            one; ``description``/``enabled``/``emphasized`` are not used here). Not
            combinable with ``show`` or ``browse``. ``validate`` receives the chosen key.
    """

    key: str
    label: str = ""
    initial: str = ""
    validate: TextValidator | None = None
    show: str | None = None
    browse: FileBrowse | None = None
    choices: Sequence[ChoiceOption] | None = None


@dataclass(frozen=True)
class FormSection:
    """A group of fields, optionally under a heading (e.g. one section per exam).

    Attributes:
        title: Heading shown above the fields; ``None`` shows none.
        fields: The fields, in display order.
    """

    title: str | None
    fields: Sequence[FormField]


def _validate_sections(sections: Sequence[FormSection]) -> tuple[FormSection, ...]:
    """Return ``sections`` as a tuple; raise ``ValueError`` for an unusable spec.

    Rejected: no fields, empty or duplicate field keys, and every broken choice field
    (`_validate_choice_field`).
    """
    normalized = tuple(sections)
    keys = [field.key for section in normalized for field in section.fields]
    if not keys:
        raise ValueError("askform needs at least one field.")
    if any(not key for key in keys):
        raise ValueError("askform field keys must not be empty.")
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise ValueError(f"askform field keys are used twice: {', '.join(duplicates)}.")
    for section in normalized:
        for field in section.fields:
            if field.choices is not None:
                _validate_choice_field(field)
    return normalized


def _validate_choice_field(field: FormField) -> None:
    """Raise ``ValueError`` unless ``field.choices`` is a usable selection list.

    Usable: at least one :class:`ChoiceOption`, non-empty unique keys, ``initial``
    empty or one of the keys, and neither ``show`` nor ``browse`` (both only make
    sense for typed text).
    """
    choices = tuple(field.choices or ())
    if not choices or any(not isinstance(option, ChoiceOption) for option in choices):
        raise ValueError(f"askform choice field {field.key!r} needs at least one ChoiceOption.")
    option_keys = [option.key for option in choices]
    if any(not key for key in option_keys) or len(set(option_keys)) != len(option_keys):
        raise ValueError(f"askform choice field {field.key!r} needs unique, non-empty option keys.")
    if field.initial and field.initial not in option_keys:
        raise ValueError(f"askform choice field {field.key!r}: initial {field.initial!r} is not an option key.")
    if field.show is not None or field.browse is not None:
        raise ValueError(f"askform choice field {field.key!r} cannot use show or browse.")


class _FormDialog(_tk_simpledialog.Dialog):
    """Roomy form: optional intro, sections of label|entry rows, inline errors, themed OK/Abbrechen.

    Built on ``simpledialog.Dialog`` for the modal mechanics (transient, grab,
    ``wait_window``). Enter (in any entry) means OK and Escape means cancel, both
    through the window binder (``_bind_dialog_keys``). The window can be widened
    (entries grow with it), never made narrower than `_PROMPT_WIDTH`.

    Attributes:
        entries: ``{key: ttk.Entry}`` (tests, focus).
        result: ``{key: text}`` once OK succeeded, ``None`` before / when cancelled.
    """

    def __init__(
        self,
        title: str,
        sections: Sequence[FormSection],
        *,
        intro: str | None = None,
        validate: FormValidator | None = None,
        parent: Any = None,
    ) -> None:
        """Store the content, then let ``simpledialog.Dialog`` build and run the modal window.

        Args:
            title: Window title.
            sections: Already validated sections (see `_validate_sections`).
            intro: Text shown above the fields (wrapped).
            validate: Optional check of all values together.
            parent: Parent window; defaults to Tk's default root.
        """
        self._form_sections, self._form_intro, self._form_validate = tuple(sections), intro, validate
        self.entries: dict[str, ttk.Entry] = {}
        self.browse_buttons: dict[str, ttk.Button] = {}
        self._form_vars: dict[str, tk.StringVar] = {}
        self._form_errors: dict[str, Any] = {}
        self._form_choices: dict[str, tuple[ChoiceOption, ...]] = {}
        super().__init__(_resolve_parent(parent), title)

    def body(self, master: Any) -> Any:
        """Intro, then the sections in a height-capped scroll area; the first field gets the initial focus.

        The scroll area (`ScrollableFrame`, capped by `_fields_height_cap`) requests
        exactly the fields' size while they fit, so a short form looks as before. A
        text field's initial text is selected when it is the first field.
        """
        from tkinter import font as tkfont

        from bw_gui.widgets.scrollable_frame import ScrollableFrame  # local: widgets import the runtime

        self._body_frame = master
        content = widgets.Frame(master, padding=(18, 16, 18, 4))
        content.pack(fill="both", expand=True)
        wrap = _PROMPT_WIDTH - 36
        if self._form_intro:
            widgets.Label(content, text=self._form_intro, justify="left", wraplength=wrap).pack(anchor="w", fill="x", pady=(0, 8))
        base = tkfont.nametofont("TkDefaultFont")
        self._entry_font = tkfont.Font(font=base)
        self._entry_font.configure(size=int(base.cget("size")) + (1 if int(base.cget("size")) >= 0 else -1))
        self._entry_chars = max(20, wrap // max(1, self._entry_font.measure("0")))
        self.fields_scroll = ScrollableFrame(content)
        self.fields_scroll.pack(fill="both", expand=True)
        for index, section in enumerate(self._form_sections):
            self._build_section(self.fields_scroll.content, section, first=index == 0)
        self.fields_scroll.content.update_idletasks()
        self.fields_scroll.canvas.configure(width=self.fields_scroll.content.winfo_reqwidth())
        self.fields_scroll.set_height_cap(self._fields_height_cap())
        first_key = next(iter(self.entries))  # dict order = display order
        first = self.entries[first_key]
        if first_key not in self._form_choices and self._form_vars[first_key].get():
            first.select_range(0, "end")
            first.icursor("end")
        return first

    def _fields_height_cap(self) -> int:
        """Pixels the fields may take: `_FIELDS_HEIGHT_SHARE` of the work area of the parent's monitor.

        Falls back to the Tk screen height when the monitor cannot be determined
        (parent not mapped, e.g. in headless tests).
        """
        from bw_gui.runtime.screen_placement import MonitorQueryError, get_monitor_info

        try:
            height = get_monitor_info(self.master, tk_context=self).work_area.height
        except (ValueError, MonitorQueryError, tk.TclError):
            height = int(self.winfo_screenheight())
        return max(120, int(height * _FIELDS_HEIGHT_SHARE))

    def _build_section(self, content: Any, section: FormSection, *, first: bool) -> None:
        """One section: optional heading, then one grid row per field (wrapped label | entry or list + error line)."""
        from bw_gui.widgets.field_error import FieldErrorLabel

        if section.title:
            widgets.Label(content, text=section.title, style="SectionTitle.TLabel").pack(anchor="w", pady=(0 if first else 12, 4))
        grid = widgets.Frame(content)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        for row, field in enumerate(section.fields):
            cell = widgets.Frame(grid)
            if field.label:
                label = widgets.Label(grid, text=field.label, justify="left", wraplength=_LABEL_WRAP)
                label.grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=(6, 0))
                cell.grid(row=row, column=1, sticky="ew", pady=(0, 4))
            else:
                cell.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 4))
            line = widgets.Frame(cell)  # entry (+ browse button) in one row; created first so it stacks below them
            line.pack(fill="x")
            if field.choices is not None:
                var, entry = self._build_choice(line, field)
            else:
                var = tk.StringVar(cell, value=field.initial)
                entry = ttk.Entry(line, textvariable=var, font=self._entry_font, width=self._entry_chars)
            if field.show is not None:
                entry.configure(show=field.show)
            entry.pack(side="left", fill="x", expand=True, ipady=4)
            if field.browse is not None:
                button = ttk.Button(line, text=BROWSE_BUTTON_TEXT, style="SecondaryAction.TButton", command=lambda key=field.key: self.browse(key))
                button.pack(side="left", padx=(8, 0))
                self.browse_buttons[field.key] = button
            error = FieldErrorLabel(cell, wraplength=_PROMPT_WIDTH - 36, pady=(6, 0))
            var.trace_add("write", lambda *_args, error=error: error.show(None))
            self.entries[field.key], self._form_vars[field.key], self._form_errors[field.key] = entry, var, error

    def _build_choice(self, line: Any, field: FormField) -> tuple[tk.StringVar, ttk.Combobox]:
        """A read-only selection list for a choice field; ``(variable holding the shown label, combobox)``.

        The list shows the option labels; the chosen **key** is read back by position
        (`values`), so two options may even share a label. ``initial`` preselects its
        option, ``""`` the first one. The variable drives the "clear the error on
        change" trace like a text field's.
        """
        options = tuple(field.choices or ())
        self._form_choices[field.key] = options
        start = next((index for index, option in enumerate(options) if option.key == field.initial), 0)
        var = tk.StringVar(line, value=options[start].label)
        combo = widgets.Combobox(
            line, textvariable=var, values=[option.label for option in options], state="readonly",
            font=self._entry_font, width=self._entry_chars,
        )
        combo.current(start)
        return var, combo

    def buttonbox(self) -> None:
        """OK (primary) and Abbrechen right-aligned; Enter/Escape on the window binder."""
        self._body_frame.pack_configure(fill="both", expand=True, padx=0, pady=0)
        box = widgets.Frame(self, padding=(18, 10, 18, 16))
        ttk.Button(box, text="Abbrechen", command=self.cancel, style="SecondaryAction.TButton").pack(side="right")
        ttk.Button(box, text="OK", command=self.ok, style="PrimaryAction.TButton").pack(side="right", padx=(0, 8))
        box.pack(fill="x")
        _bind_dialog_keys(self, on_enter=self.ok, on_escape=self.cancel)
        self.resizable(True, False)
        self.update_idletasks()
        self.minsize(max(_PROMPT_WIDTH, self.winfo_reqwidth()), self.winfo_reqheight())

    def browse(self, key: str) -> None:
        """Open the file dialog of field ``key`` (its :class:`FileBrowse`); a chosen path replaces the text."""
        from pathlib import Path

        from bw_gui.files import query

        from .service import FileDialogService  # service imports this module

        spec = next(field.browse for section in self._form_sections for field in section.fields if field.key == key)
        current = self._form_vars[key].get().strip()
        options: dict[str, Any] = {"parent": self, "title": spec.title}
        if spec.filetypes:
            options["filetypes"] = list(spec.filetypes)
        if current and query.is_dir(Path(current).parent):
            options["initialdir"] = str(Path(current).parent)
        chosen = FileDialogService().askopenfilename(**options)
        if chosen:
            self._form_vars[key].set(chosen)
            self.entries[key].icursor("end")
            self.entries[key].xview_moveto(1.0)

    def error_message_for(self, key: str) -> str:
        """Validation message currently shown below field ``key`` (``""`` when none)."""
        return self._form_errors[key].message

    def values(self) -> dict[str, str]:
        """Current value of every field, by key: the text, or for a choice field the chosen option's key."""
        result = {}
        for key, entry in self.entries.items():
            options = self._form_choices.get(key)
            result[key] = entry.get() if options is None else options[max(0, entry.current())].key
        return result

    def validate(self) -> int:
        """Run the field checks, then the form check; errors are shown inline and keep the dialog open.

        Returns:
            ``1`` to accept (``result`` holds the values), ``0`` to stay open.
        """
        values = self.values()
        problems = {
            field.key: message
            for section in self._form_sections
            for field in section.fields
            if field.validate is not None and (message := field.validate(values[field.key]))
        }
        if not problems and self._form_validate is not None:
            problem = self._form_validate(values)
            if problem:
                problems = {problem[0]: problem[1]}
        if problems:
            for key, message in problems.items():
                self._form_errors[key].show(message)
            self.entries[next(iter(problems))].focus_set()
            return 0
        self.result = values
        return 1


class FormDialogService:
    """Modal form with several text fields, with popup policy tracking (see the module docstring)."""

    def askform(
        self,
        title: str,
        sections: Sequence[FormSection],
        *,
        intro: str | None = None,
        validate: FormValidator | None = None,
        parent: object | None = None,
    ) -> dict[str, str] | None:
        """Ask for several texts at once; return ``{key: text}``, or ``None`` if cancelled.

        Args:
            title: Window title (also used for popup policy tracking).
            sections: At least one field overall; keys unique and non-empty.
            intro: Optional text above the fields.
            validate: Optional check of all values together (runs after the field checks).
            parent: Parent window; defaults to Tk's default root.

        Example:
            >>> service.askform(
            ...     "Neue Klausur",
            ...     [FormSection(None, [FormField("name", "Name"), FormField("subject", "Fach")])],
            ... )  # doctest: +SKIP
            {'name': 'Klausur 1', 'subject': 'Mathe'}
        """
        validated = _validate_sections(sections)
        resolved_parent = _resolve_parent(parent)

        def _show() -> dict[str, str] | None:
            return _FormDialog(title, validated, intro=intro, validate=validate, parent=resolved_parent).result

        return _run_modal(resolved_parent, title, _show)
