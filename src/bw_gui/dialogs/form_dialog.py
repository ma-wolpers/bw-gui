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
- Invalid specs (no fields, empty or duplicate keys) raise ``ValueError`` before
  anything is shown.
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


TextValidator = Callable[[str], "str | None"]
"""Checks one field's text: an error message keeps the dialog open, ``None`` accepts it."""

FormValidator = Callable[[Mapping[str, str]], "tuple[str, str] | None"]
"""Checks all values together: ``(field key, message)`` keeps the dialog open, ``None`` accepts."""

_PROMPT_WIDTH = 520
"""Minimum width of the dialog in pixels (also the wrap length of intro texts plus padding)."""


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
    """One text field of a form.

    Attributes:
        key: Stable, non-empty identifier; the result maps it to the entered text.
            Unique within one form.
        label: Text left of the entry; ``""`` lets the entry use the full width.
        initial: Text inserted at start (the first field's text is also selected).
        validate: Optional check of this field's text (see :data:`TextValidator`).
        show: Optional mask character (e.g. ``"*"``).
        browse: Optional :class:`FileBrowse`: a button right of the entry opens the
            file dialog (starting in the folder of the current text) and replaces the
            text with the chosen path; cancelling leaves the text as it was. The field
            stays an ordinary text field (paths can still be typed or pasted).
    """

    key: str
    label: str = ""
    initial: str = ""
    validate: TextValidator | None = None
    show: str | None = None
    browse: FileBrowse | None = None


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
    """Return ``sections`` as a tuple; raise ``ValueError`` for no fields, empty or duplicate keys."""
    normalized = tuple(sections)
    keys = [field.key for section in normalized for field in section.fields]
    if not keys:
        raise ValueError("askform needs at least one field.")
    if any(not key for key in keys):
        raise ValueError("askform field keys must not be empty.")
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise ValueError(f"askform field keys are used twice: {', '.join(duplicates)}.")
    return normalized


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
        super().__init__(_resolve_parent(parent), title)

    def body(self, master: Any) -> Any:
        """Intro, sections and the (hidden) error lines; the first entry gets the initial focus."""
        from tkinter import font as tkfont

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
        for index, section in enumerate(self._form_sections):
            self._build_section(content, section, first=index == 0)
        first_key = next(iter(self.entries))  # dict order = display order
        first = self.entries[first_key]
        if self._form_vars[first_key].get():
            first.select_range(0, "end")
            first.icursor("end")
        return first

    def _build_section(self, content: Any, section: FormSection, *, first: bool) -> None:
        """One section: optional heading, then one grid row per field (label | entry + error line)."""
        from bw_gui.widgets.field_error import FieldErrorLabel

        if section.title:
            widgets.Label(content, text=section.title, style="SectionTitle.TLabel").pack(anchor="w", pady=(0 if first else 12, 4))
        grid = widgets.Frame(content)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        for row, field in enumerate(section.fields):
            cell = widgets.Frame(grid)
            if field.label:
                widgets.Label(grid, text=field.label).grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=(6, 0))
                cell.grid(row=row, column=1, sticky="ew", pady=(0, 4))
            else:
                cell.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 4))
            var = tk.StringVar(cell, value=field.initial)
            line = widgets.Frame(cell)  # entry (+ browse button) in one row; created first so it stacks below them
            line.pack(fill="x")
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
        """Current text of every field, by key."""
        return {key: entry.get() for key, entry in self.entries.items()}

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
