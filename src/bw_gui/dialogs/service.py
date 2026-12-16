from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import simpledialog as _tk_simpledialog

from bw_gui.runtime import widgets

# Modal mechanics and the form dialog live in their own modules; the names stay
# importable from here (existing consumers/tests import them from ``service``).
from ._modal import ModalCallback, _bind_dialog_keys, _resolve_parent, _run_modal  # noqa: F401
from .form_dialog import _PROMPT_WIDTH, FormField, FormSection, TextValidator, _FormDialog  # noqa: F401


class _TextPromptDialog(_FormDialog):
    """Roomy one-line text prompt: the single-field case of `_FormDialog`.

    Replaces the stdlib ``_QueryString`` (a cramped entry whose validation errors
    opened a second popup). Layout, Enter/Escape, inline validation (`FieldErrorLabel`
    below the entry, cleared by the next edit) and the minimum width `_PROMPT_WIDTH`
    all come from `_FormDialog`; this class only maps the classic ``askstring``
    signature onto one full-width field with the prompt as intro text.

    Attributes:
        entry: The ttk entry (tests, initial focus).
        result: Accepted text, ``None`` until OK succeeds.
    """

    _FIELD_KEY = "text"

    def __init__(
        self,
        title: str,
        prompt: str,
        *,
        validate: TextValidator | None = None,
        initialvalue: str | None = None,
        show: str | None = None,
        parent: Any = None,
    ) -> None:
        """Build the one-field form and run it modally.

        Args:
            title: Window title.
            prompt: Question shown above the entry (wrapped).
            validate: Error message for a text, or ``None`` to accept it.
            initialvalue: Text inserted and selected at start.
            show: Mask character (e.g. ``"*"``), as in the stdlib ``askstring``.
            parent: Parent window; defaults to Tk's default root.
        """
        field = FormField(self._FIELD_KEY, "", initialvalue or "", validate, show)
        super().__init__(title, (FormSection(None, (field,)),), intro=prompt, parent=parent)

    @property
    def entry(self) -> ttk.Entry:
        """The prompt's only entry."""
        return self.entries[self._FIELD_KEY]

    @property
    def error_message(self) -> str:
        """Validation message currently shown below the entry (``""`` when none)."""
        return self.error_message_for(self._FIELD_KEY)

    def validate(self) -> int:
        """Like `_FormDialog.validate`, but ``result`` is the plain text instead of a dict."""
        accepted = super().validate()
        if accepted:
            self.result = self.result[self._FIELD_KEY]
        return accepted


class MessageDialogService:
    """Wrapper for messagebox calls that keeps popup policy tracking intact."""

    def showerror(self, title: str, message: str, **kwargs: Any) -> str:
        parent = kwargs.get("parent")
        return _run_modal(parent, title, lambda: messagebox.showerror(title, message, **kwargs))

    def showwarning(self, title: str, message: str, **kwargs: Any) -> str:
        parent = kwargs.get("parent")
        return _run_modal(parent, title, lambda: messagebox.showwarning(title, message, **kwargs))

    def showinfo(self, title: str, message: str, **kwargs: Any) -> str:
        parent = kwargs.get("parent")
        return _run_modal(parent, title, lambda: messagebox.showinfo(title, message, **kwargs))

    def askyesno(self, title: str, message: str, **kwargs: Any) -> bool:
        parent = kwargs.get("parent")
        return bool(_run_modal(parent, title, lambda: messagebox.askyesno(title, message, **kwargs)))

    def askyesnocancel(self, title: str, message: str, **kwargs: Any) -> bool | None:
        parent = kwargs.get("parent")
        return _run_modal(parent, title, lambda: messagebox.askyesnocancel(title, message, **kwargs))

    def askretrycancel(self, title: str, message: str, **kwargs: Any) -> bool:
        parent = kwargs.get("parent")
        return bool(_run_modal(parent, title, lambda: messagebox.askretrycancel(title, message, **kwargs)))


class TextPromptDialogService:
    """Wrapper for simpledialog text prompts with popup policy tracking."""

    def askstring(
        self, title: str, prompt: str, *, validate: TextValidator | None = None, **kwargs: Any
    ) -> str | None:
        """Ask for one line of text; ``None`` when cancelled.

        Args:
            title: Dialog title.
            prompt: Label above the entry.
            validate: Optional check of the entered text. It returns an error message
                (shown as a warning; the dialog stays open with the text kept) or
                ``None`` to accept. Consumers use it for rules like uniqueness instead
                of re-opening the prompt in a loop.
            **kwargs: ``initialvalue`` (inserted and selected), ``show`` (mask
                character) and ``parent`` -- the stdlib ``askstring`` keywords the
                roomy `_TextPromptDialog` understands. A rejected text shows its
                message inline below the entry, not as a second popup.

        Returns:
            The accepted text, or ``None`` on cancel.
        """
        parent = kwargs.get("parent")

        def _show() -> str | None:
            dialog = _TextPromptDialog(title, prompt, validate=validate, **kwargs)
            return dialog.result

        return _run_modal(parent, title, _show)


@dataclass(frozen=True)
class ChoiceOption:
    """One answer offered by :meth:`ChoiceDialogService.askchoice`.

    Attributes:
        key: Stable, non-empty identifier returned when this option is chosen.
            Unique within one ``askchoice`` call.
        label: Button text shown to the user.
        description: Optional muted explanation shown directly below the button.
        enabled: ``False`` shows the option greyed out and not clickable; its
            description stays visible (use it for the reason).
        emphasized: Shows the option as the recommended one (primary button
            style) and gives it the initial focus. At most one per call.
    """

    key: str
    label: str
    description: str = ""
    enabled: bool = True
    emphasized: bool = False


def _validate_choice_options(options: Sequence[ChoiceOption]) -> tuple[ChoiceOption, ...]:
    """Return ``options`` as a tuple, rejecting invalid input before anything is shown.

    Raises:
        ValueError: No options, an entry that is not a :class:`ChoiceOption`, an
            empty key, a key that occurs twice, no enabled option, or more than
            one emphasized option.
    """
    normalized = tuple(options)
    if not normalized:
        raise ValueError("askchoice needs at least one option.")
    seen: set[str] = set()
    for option in normalized:
        if not isinstance(option, ChoiceOption):
            raise ValueError(f"askchoice options must be ChoiceOption instances, got {option!r}.")
        if not option.key:
            raise ValueError("askchoice option keys must not be empty.")
        if option.key in seen:
            raise ValueError(f"askchoice option key {option.key!r} is used twice.")
        seen.add(option.key)
    if not any(option.enabled for option in normalized):
        raise ValueError("askchoice needs at least one enabled option.")
    if sum(1 for option in normalized if option.emphasized) > 1:
        raise ValueError("askchoice allows at most one emphasized option.")
    return normalized


class _ChoiceDialog(_tk_simpledialog.Dialog):
    """Modal dialog with one button per :class:`ChoiceOption` plus a cancel button.

    Built on ``simpledialog.Dialog`` for the modal mechanics (transient to the
    parent, ``grab_set``, ``wait_window``), with its default OK/Cancel button
    box replaced. The result is stored in ``self.choice`` (``None`` unless an
    option was chosen).

    Attribute names carry a ``_choice_`` prefix on purpose: ``tkinter.Misc``
    already defines e.g. ``_options`` as an internal method, and shadowing it
    breaks widget construction (``TypeError: 'list' object is not callable``).

    Disabled options are greyed out (ttk ``disabled`` state) and skipped by the
    initial focus; the emphasized option uses ``PrimaryAction.TButton``.

    Keyboard: initial focus is on the emphasized option, otherwise on the first
    enabled one; Enter activates the
    focused button (ttk buttons have no Return binding of their own); Escape
    cancels and is consumed at the dialog (window binder, see ``_bind_dialog_keys``).
    """

    def __init__(
        self,
        parent: object | None,
        title: str,
        message: str,
        options: tuple[ChoiceOption, ...],
        cancel_label: str,
    ) -> None:
        """Store the content, then let ``simpledialog.Dialog`` build and run the modal window.

        Args:
            parent: Parent window (the dialog is transient to it while it is viewable).
            title: Window title.
            message: Question shown above the option buttons.
            options: Already validated options, in display order.
            cancel_label: Text of the cancel button.
        """
        self._choice_message = message
        self._choice_options = options
        self._choice_cancel_label = cancel_label
        self._choice_buttons: list[ttk.Button] = []
        self.choice: str | None = None
        super().__init__(parent, title)

    def body(self, master):
        """Show the question; returning ``None`` lets ``buttonbox`` decide the initial focus."""
        widgets.Label(master, text=self._choice_message, justify="left", wraplength=420).pack(
            anchor="w", padx=4, pady=(4, 0)
        )
        return None

    def buttonbox(self) -> None:
        """Replace the default OK/Cancel box with one button per option and a cancel button."""
        box = widgets.Frame(self, padding=(10, 4, 10, 10))
        initial: ttk.Button | None = None
        for option in self._choice_options:
            button = ttk.Button(box, text=option.label, command=lambda key=option.key: self._choose(key))
            if option.emphasized:
                button.configure(style="PrimaryAction.TButton")
            if not option.enabled:
                button.state(["disabled"])
            elif option.emphasized or initial is None:
                initial = button  # emphasized wins; otherwise the first enabled option
            button.pack(fill="x", pady=(4, 0))
            self._bind_return_to_invoke(button)
            self._choice_buttons.append(button)
            if option.description:
                widgets.Label(box, text=option.description, justify="left", wraplength=400).pack(
                    anchor="w", padx=(4, 0), pady=(2, 4)
                )
        cancel_button = ttk.Button(box, text=self._choice_cancel_label, command=self.cancel)
        cancel_button.pack(fill="x", pady=(12, 0))
        self._bind_return_to_invoke(cancel_button)
        box.pack(fill="both", expand=True)
        _bind_dialog_keys(self, on_enter=None, on_escape=self.cancel)
        self.initial_focus = initial  # validation guarantees at least one enabled option

    @staticmethod
    def _bind_return_to_invoke(button: ttk.Button) -> None:
        """Make Enter (Shift tolerated) activate ``button`` while it has the focus; the key is consumed."""
        from bw_gui.contracts.events import EventResult
        from bw_gui.contracts.key_spec import Key, KeySpec, Mod
        from bw_gui.runtime.widget_keys import WidgetShortcutBinder

        def _invoke(_event: object) -> EventResult:
            button.invoke()
            return EventResult.HANDLED

        WidgetShortcutBinder(button).bind(
            KeySpec(Key.ENTER, (), (Mod.SHIFT,)), _invoke, binding_id="bw_gui.choice.invoke", intent="bw_gui.choice.invoke"
        )

    def _choose(self, key: str) -> None:
        """Record ``key`` as the result and close the dialog (mirrors ``Dialog.ok``)."""
        self.choice = key
        self.withdraw()
        self.update_idletasks()
        self.cancel()



class ChoiceDialogService:
    """Modal "pick one of these answers" dialog with popup policy tracking.

    Complements ``MessageDialogService.askyesno``/``askyesnocancel`` for
    questions whose answers are not yes/no, e.g. "Ordner mit Abgaben" vs.
    "grosse PDF aufteilen". Contract:

    - Synchronous: blocks until the user answers, then returns the chosen
      option's ``key`` - or ``None`` for the cancel button, Escape, or the
      window's close button. No callbacks.
    - Invalid ``options`` raise ``ValueError`` *before* anything is shown.
    - Runs through the same modal runner as the other services, so the
      parent's popup policy tracking (``_run_modal_dialog_call``) stays intact.
    - The grab keeps the user from interacting with other windows of the app
      while it is open. It is not a general guarantee against Tk reentrancy:
      ``after()`` callbacks and already queued events still run.
    - Theming: content uses ttk widgets; the dialog toplevel and its body frame
      come from ``simpledialog.Dialog`` (plain Tk) and follow the theme through
      the classic-widget table (``theming/_classic_widgets.py``), like
      ``TextPromptDialogService.askstring``.
    """

    def askchoice(
        self,
        title: str,
        message: str,
        options: Sequence[ChoiceOption],
        *,
        parent: object | None = None,
        cancel_label: str = "Abbrechen",
    ) -> str | None:
        """Ask the user to pick one option; return its key, or ``None`` if cancelled.

        Args:
            title: Window title (also used for popup policy tracking).
            message: Question shown above the buttons.
            options: At least one :class:`ChoiceOption` with unique, non-empty keys.
            parent: Parent window; defaults to Tk's default root.
            cancel_label: Text of the cancel button.

        Example:
            >>> service.askchoice(
            ...     "Neue Klausur",
            ...     "Wie liegen die Abgaben vor?",
            ...     [ChoiceOption("folder", "Ordner mit Abgaben"), ChoiceOption("split", "Grosse PDF aufteilen")],
            ... )  # doctest: +SKIP
            'split'
        """
        validated = _validate_choice_options(options)
        resolved_parent = _resolve_parent(parent)

        def _show() -> str | None:
            dialog = _ChoiceDialog(resolved_parent, title, message, validated, cancel_label)
            return dialog.choice

        return _run_modal(resolved_parent, title, _show)


class FileDialogService:
    """Wrapper for file dialogs with popup policy tracking."""

    def askdirectory(self, **kwargs: Any) -> str:
        parent = kwargs.get("parent")
        title = str(kwargs.get("title") or "Dateidialog")
        return _run_modal(parent, title, lambda: filedialog.askdirectory(**kwargs))

    def askopenfilename(self, **kwargs: Any) -> str:
        parent = kwargs.get("parent")
        title = str(kwargs.get("title") or "Dateidialog")
        return _run_modal(parent, title, lambda: filedialog.askopenfilename(**kwargs))

    def askopenfilenames(self, **kwargs: Any) -> tuple[str, ...]:
        parent = kwargs.get("parent")
        title = str(kwargs.get("title") or "Dateidialog")
        result = _run_modal(parent, title, lambda: filedialog.askopenfilenames(**kwargs))
        if isinstance(result, tuple):
            return result
        if not result:
            return ()
        return tuple(result)

    def asksaveasfilename(self, **kwargs: Any) -> str:
        parent = kwargs.get("parent")
        title = str(kwargs.get("title") or "Dateidialog")
        return _run_modal(parent, title, lambda: filedialog.asksaveasfilename(**kwargs))
