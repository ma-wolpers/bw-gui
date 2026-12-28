"""Ask before personal data is deleted (``docs/RETENTION_CONTRACT.md``).

``RetentionDialogService.ask`` shows every due or announced item with what goes, what
stays and three answers: decide later (the start value), delete, put off. It only returns
the answers; deleting is up to the program.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import tkinter as tk
from tkinter import simpledialog as _tk_simpledialog

from bw_gui.runtime.primitives import widgets

from ._modal import _bind_dialog_keys, _resolve_parent, _run_modal

_LATER, _DELETE, _DEFER = "later", "delete", "defer"
_WIDTH = 640
_WRAP = _WIDTH - 90
_LIST_HEIGHT = 430
_DATE_FORMAT = "%d.%m.%Y"

DeferralCheck = Callable[[str, date, str], None]
"""``(item key, until, reason)``; raises ``ValueError`` with a text for the user if it is not acceptable."""


@dataclass(frozen=True)
class RetentionItem:
    """One thing whose period ends, e.g. a course or a class.

    Attributes:
        key: Identifies the item in the decision.
        label: Visible name.
        state: When it is due, e.g. ``"fällig seit 11.09.2026"``.
        deleted: What will be gone, one entry per line.
        remains: What stays.
        can_delete: ``False`` while it is only announced.
        suggested_until: Prefilled date for putting it off.
    """

    key: str
    label: str
    state: str
    deleted: tuple[str, ...]
    remains: tuple[str, ...] = ()
    can_delete: bool = True
    suggested_until: date | None = None


@dataclass(frozen=True)
class RetentionDecision:
    """The user's answers; items left at „Später entscheiden“ appear in neither.

    Attributes:
        delete: Keys to delete, in display order.
        defer: Date and reason per key that is put off.
    """

    delete: tuple[str, ...] = ()
    defer: dict[str, tuple[date, str]] = field(default_factory=dict)


class _ItemCard:
    """One item: texts, answers and, for putting it off, date and reason."""

    def __init__(self, parent: Any, item: RetentionItem, on_change: Callable[[], None]) -> None:
        """Build the card into *parent*.

        Args:
            parent: Content frame of the scroll area.
            item: The item to show.
            on_change: Called after every change of the answer.
        """
        from bw_gui.widgets.field_error import FieldErrorLabel
        from bw_gui.widgets.radio_group import RadioGroup

        self.item = item
        self.frame = widgets.Frame(parent)
        widgets.Label(self.frame, text=f"{item.label}: {item.state}", style="SectionTitle.TLabel").pack(anchor="w")
        for heading, lines in (("Wird gelöscht", item.deleted), ("Bleibt", item.remains)):
            if lines:
                widgets.Label(self.frame, text=f"{heading}: {', '.join(lines)}", wraplength=_WRAP, justify="left").pack(
                    anchor="w", pady=(2, 0)
                )
        self.answer = tk.StringVar(self.frame, value=_LATER)
        options = [(_LATER, "Später entscheiden"), (_DEFER, "Zurückstellen")]
        if item.can_delete:
            options.insert(1, (_DELETE, "Jetzt endgültig löschen"))
        RadioGroup(self.frame, options=options, variable=self.answer).pack(anchor="w", pady=(4, 0))
        self._defer_row = widgets.Frame(self.frame)
        until = item.suggested_until.strftime(_DATE_FORMAT) if item.suggested_until else ""
        self.until, self.reason = tk.StringVar(self.frame, value=until), tk.StringVar(self.frame)
        for text, variable, width in (("bis", self.until, 11), ("Grund", self.reason, 44)):
            widgets.Label(self._defer_row, text=text).pack(side="left", padx=(0, 4))
            widgets.Entry(self._defer_row, textvariable=variable, width=width).pack(side="left", padx=(0, 10))
        self._error_slot = widgets.Frame(self.frame)
        self._error_slot.pack(fill="x")
        self.error = FieldErrorLabel(self._error_slot, wraplength=_WRAP, pady=(2, 0))

        def changed(*_args: object) -> None:
            """Show date and reason only where they matter; an old error no longer applies."""
            self.error.show(None)
            if self.answer.get() == _DEFER:
                self._defer_row.pack(anchor="w", padx=(24, 0), pady=(2, 0), before=self._error_slot)
            else:
                self._defer_row.pack_forget()
            on_change()

        self.answer.trace_add("write", changed)

    def deferral(self, check: DeferralCheck) -> tuple[date, str]:
        """Date and reason, checked by the program.

        Args:
            check: The program's rule.

        Raises:
            ValueError: No readable date, or the program refuses it.
        """
        try:
            until = datetime.strptime(self.until.get().strip(), _DATE_FORMAT).date()
        except ValueError:
            raise ValueError("Bitte ein Datum wie 31.01.2027 eingeben.") from None
        reason = self.reason.get().strip()
        check(self.item.key, until, reason)
        return until, reason


class _RetentionDialog(_tk_simpledialog.Dialog):
    """Modal list of items with one answer each.

    Attributes:
        cards: One card per item, in display order (tests).
        run_button: Primary button; names how much will be deleted.
        result: The decision once accepted, else ``None``.
    """

    def __init__(
        self, title: str, items: Sequence[RetentionItem], *, notice: str, check_deferral: DeferralCheck, parent: Any
    ) -> None:
        """Store the content, then let ``simpledialog.Dialog`` build and run the modal window.

        Args:
            title: Window title.
            items: Items to show, most urgent first.
            notice: What the program cannot reach; always visible.
            check_deferral: The program's rule for putting off.
            parent: Parent window.
        """
        self._items, self._notice, self._check = tuple(items), notice, check_deferral
        self.cards: list[_ItemCard] = []
        super().__init__(parent, title)

    def body(self, master: Any) -> Any:
        """Scrollable cards, below them the notice."""
        from bw_gui.widgets.scrollable_frame import ScrollableFrame

        self._body_frame = master
        content = widgets.Frame(master, padding=(18, 16, 18, 4))
        content.pack(fill="both", expand=True)
        scroll = ScrollableFrame(content)
        scroll.pack(fill="both", expand=True)
        for item in self._items:
            card = _ItemCard(scroll.content, item, self._sync_button)
            card.frame.pack(fill="x", pady=(0, 16))
            self.cards.append(card)
        scroll.canvas.configure(width=_WIDTH - 50, height=_LIST_HEIGHT)
        if self._notice:
            widgets.Label(content, text=self._notice, wraplength=_WIDTH - 50, justify="left").pack(
                anchor="w", pady=(10, 0)
            )
        return self.cards[0].frame if self.cards else None

    def buttonbox(self) -> None:
        """„Ausführen“ and „Schließen“; Enter does nothing, because it could delete."""
        self._body_frame.pack_configure(fill="both", expand=True, padx=0, pady=0)
        box = widgets.Frame(self, padding=(18, 10, 18, 16))
        widgets.Button(box, text="Schließen", command=self.cancel, style="Dialog.TButton").pack(side="right")
        self.run_button = widgets.Button(box, command=self.ok, style="Dialog.Action.Primary.TButton")
        self.run_button.pack(side="right", padx=(0, 8))
        box.pack(fill="x")
        _bind_dialog_keys(self, on_enter=None, on_escape=self.cancel)
        self._sync_button()

    def _sync_button(self) -> None:
        """Name on the button what it will do; nothing chosen means nothing to run."""
        answers = [card.answer.get() for card in self.cards]
        count = answers.count(_DELETE)
        self.run_button.configure(text=f"{count} endgültig löschen" if count else "Zurückstellen")
        self.run_button.state(["!disabled"] if count or _DEFER in answers else ["disabled"])

    def validate(self) -> int:
        """Check every postponement; a problem is shown at its item and keeps the dialog open."""
        defer: dict[str, tuple[date, str]] = {}
        problems = False
        for card in self.cards:
            if card.answer.get() != _DEFER:
                continue
            try:
                defer[card.item.key] = card.deferral(self._check)
            except ValueError as error:
                card.error.show(str(error))
                problems = True
        if problems:
            return 0
        self.result = RetentionDecision(tuple(c.item.key for c in self.cards if c.answer.get() == _DELETE), defer)
        return 1


class RetentionDialogService:
    """Shows the dialog as a modal invocation (popup policy and overlay stack as for the other services)."""

    def ask(
        self,
        title: str,
        items: Sequence[RetentionItem],
        *,
        check_deferral: DeferralCheck,
        notice: str = "",
        parent: object | None = None,
    ) -> RetentionDecision | None:
        """Ask what to do with every item.

        Args:
            title: Window title.
            items: At least one item with unique keys.
            check_deferral: The program's rule for putting off (contract, invariant 3).
            notice: What the program cannot reach (invariant 4).
            parent: Parent window; defaults to Tk's default root.

        Returns:
            The answers, or ``None`` if the window was closed without running anything.

        Raises:
            ValueError: No items or duplicate keys; nothing is shown.
        """
        keys = [item.key for item in items]
        if not keys or len(set(keys)) != len(keys):
            raise ValueError("the retention dialog needs at least one item and unique keys")
        resolved = _resolve_parent(parent)

        def _show() -> RetentionDecision | None:
            """Build and run the modal window."""
            return _RetentionDialog(title, items, notice=notice, check_deferral=check_deferral, parent=resolved).result

        return _run_modal(resolved, title, _show)
