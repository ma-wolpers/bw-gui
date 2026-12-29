"""Tool bar, pure side: what is offered, what is chosen, and what each slot shows (``docs/TOOL_BAR_CONTRACT.md``).

A bar is a row of **slots** that never move. A slot stands for one tool, or for a group of
similar ones: then its face is the one used last, and a drawer holds them all. The bar, the
drawer (floating or pinned) and the toolbox at the pointer are views of one
:class:`ToolBarModel`, so they can never disagree about what is chosen.

What a tool does, and where the memory is stored, is the program's business.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum

__all__ = ["ToolBarMemory", "ToolBarModel", "ToolItem", "ToolKind", "ToolSlot"]


class ToolKind(str, Enum):
    """What using an item means."""

    CHOICE = "choice"
    """It stays chosen until another one of the same choice is used (the tool, the colour)."""
    COMMAND = "command"
    """It does something at once and leaves no trace on the bar (undo, larger)."""
    TICK = "tick"
    """A command with a state the program shows on it (on, off)."""


@dataclass(frozen=True)
class ToolItem:
    """One thing the user can click.

    Attributes:
        key: Unique in the whole bar.
        name: What the user reads, e.g. "Falsch".
        kind: See :class:`ToolKind`.
        shortcut: The key as it is typed, shown small on the tile: ``"t"`` is the key T,
            ``"T"`` the same with Shift. The bar binds no keys, it only shows them.
        choice: Which selection a ``CHOICE`` item belongs to. Of each selection at most one
            item is chosen, so a bar can hold the tool and the colour side by side.
    """

    key: str
    name: str
    kind: ToolKind = ToolKind.CHOICE
    shortcut: str = ""
    choice: str = ""


@dataclass(frozen=True)
class ToolSlot:
    """One place on the bar.

    Attributes:
        key: Unique among the slots.
        name: Name of the group, shown in its drawer.
        items: What it offers, in the order of the drawer. The first is its face until
            another one was used. Without items the slot only opens its drawer.
        opens_only: A click only opens the drawer, although there are items, and the face is
            a picture of the slot itself. For groups in which none is the obvious one
            (commands for a selection), or where using the last one again would surprise (a
            colour would be given to the selected objects before the user picks another).
        own_content: The program puts widgets of its own into the drawer, below the tiles.
        starts_group: A dividing line stands before this slot.
    """

    key: str
    name: str
    items: tuple[ToolItem, ...] = ()
    own_content: bool = False
    starts_group: bool = False
    opens_only: bool = False

    @property
    def has_drawer(self) -> bool:
        """Whether there is more to see than the face."""
        return self.own_content or self.opens_only or len(self.items) > 1

    @classmethod
    def single(cls, item: ToolItem, *, starts_group: bool = False) -> ToolSlot:
        """A slot for exactly one item, without a drawer."""
        return cls(item.key, item.name, (item,), starts_group=starts_group)


@dataclass(frozen=True)
class ToolBarMemory:
    """What the program keeps for the next start: the last used item of each slot, and the pinned drawer."""

    last_used: Mapping[str, str] = field(default_factory=dict)
    pinned: str | None = None


class ToolBarModel:
    """The state of one bar. Nothing here calls back; the widgets tell the program."""

    def __init__(self, slots: Iterable[ToolSlot], memory: ToolBarMemory = ToolBarMemory()) -> None:
        """Start with ``slots`` and what was remembered.

        Entries of ``memory`` that fit no slot or item any more are ignored: a program may
        have fewer tools than when it was stored.

        Raises:
            ValueError: Two slots or two items share a key.
        """
        self._slots: tuple[ToolSlot, ...] = ()
        self._selected: dict[str, str] = {}
        self._last_used: dict[str, str] = dict(memory.last_used)
        self._pinned: str | None = memory.pinned
        self._ticked: set[str] = set()
        self._disabled: set[str] = set()
        self._hidden: set[str] = set()
        self.set_slots(slots)

    # -- what there is ---------------------------------------------------------------

    @property
    def slots(self) -> tuple[ToolSlot, ...]:
        """All slots that are shown now, in order."""
        return tuple(slot for slot in self._slots if slot.key not in self._hidden)

    @property
    def all_slots(self) -> tuple[ToolSlot, ...]:
        """All slots, also hidden ones."""
        return self._slots

    def set_slots(self, slots: Iterable[ToolSlot]) -> None:
        """Offer other slots; what was chosen, ticked or remembered stays wherever it still exists.

        Raises:
            ValueError: Two slots or two items share a key; the old slots stay then.
        """
        offered = tuple(slots)
        _refuse_duplicates("slot", [slot.key for slot in offered])
        _refuse_duplicates("item", [item.key for slot in offered for item in slot.items])
        self._slots = offered
        items = {item.key: item for slot in offered for item in slot.items}
        self._selected = {choice: key for choice, key in self._selected.items() if key in items}
        self._last_used = {
            slot.key: self._last_used[slot.key]
            for slot in offered
            if self._last_used.get(slot.key) in {item.key for item in slot.items if item.kind is ToolKind.CHOICE}
        }
        self._ticked &= items.keys()
        self._disabled &= items.keys()
        if self._pinned is not None and not any(slot.key == self._pinned and slot.has_drawer for slot in offered):
            self._pinned = None

    def set_hidden(self, slot_keys: Iterable[str]) -> None:
        """Hide exactly these slots (another mode of the program); hidden ones keep their state."""
        self._hidden = {self.slot(key).key for key in slot_keys}

    def slot(self, key: str) -> ToolSlot:
        """The slot with this key, also a hidden one.

        Raises:
            KeyError: There is none.
        """
        return _by_key(self._slots, key)

    def item(self, key: str) -> ToolItem:
        """The item with this key, also one of a hidden slot.

        Raises:
            KeyError: There is none.
        """
        return _by_key([item for slot in self._slots for item in slot.items], key)

    def face(self, slot_key: str) -> ToolItem | None:
        """What the slot shows and what a click on it uses: the item used last, else its first.

        ``None`` if a click only opens the drawer (no items, or ``opens_only``).
        """
        slot = self.slot(slot_key)
        if slot.opens_only or not slot.items:
            return None
        return self.item(self._last_used.get(slot_key, slot.items[0].key))

    # -- what is chosen ----------------------------------------------------------------

    def selected(self, choice: str = "") -> str | None:
        """Key of the chosen item of this selection, or ``None``."""
        return self._selected.get(choice)

    def select(self, key: str) -> None:
        """Choose an item, however it came about (click, key, program); its slot shows it from now on.

        Raises:
            KeyError: There is no such item.
            ValueError: The item is no ``CHOICE``.
        """
        item = self.item(key)
        if item.kind is not ToolKind.CHOICE:
            raise ValueError(f"{key!r} is a {item.kind.value}, it cannot be chosen")
        self._selected[item.choice] = key
        self._last_used[self._slot_of(key).key] = key

    def deselect(self, choice: str = "") -> None:
        """Nothing of this selection is chosen (several objects with different colours); the faces stay."""
        self._selected.pop(choice, None)

    def is_marked(self, key: str) -> bool:
        """Whether the item's tile is highlighted: chosen, or ticked."""
        return key in self._ticked or self._selected.get(self.item(key).choice) == key

    def set_ticked(self, key: str, ticked: bool) -> None:
        """Show the state of a ``TICK`` item.

        Raises:
            KeyError: There is no such item.
            ValueError: The item is no ``TICK``.
        """
        if self.item(key).kind is not ToolKind.TICK:
            raise ValueError(f"{key!r} is no tick")
        (self._ticked.add if ticked else self._ticked.discard)(key)

    def is_enabled(self, key: str) -> bool:
        """Whether the item can be used now."""
        return key not in self._disabled

    def set_enabled(self, key: str, enabled: bool) -> None:
        """Allow or refuse the use of an item; a refused one stays visible.

        Raises:
            KeyError: There is no such item.
        """
        (self._disabled.discard if enabled else self._disabled.add)(self.item(key).key)

    # -- the drawer that stays open -------------------------------------------------------

    @property
    def pinned(self) -> str | None:
        """Slot whose drawer is pinned and shown; ``None`` also while that slot is hidden."""
        return None if self._pinned in self._hidden else self._pinned

    def pin(self, slot_key: str | None) -> None:
        """Pin the drawer of this slot instead of any other, or none.

        Raises:
            KeyError: There is no such slot.
            ValueError: The slot has no drawer.
        """
        if slot_key is not None and not self.slot(slot_key).has_drawer:
            raise ValueError(f"slot {slot_key!r} has no drawer")
        self._pinned = slot_key

    @property
    def memory(self) -> ToolBarMemory:
        """What to store now. A pinned drawer counts even while its slot is hidden."""
        return ToolBarMemory(dict(self._last_used), self._pinned)

    def _slot_of(self, item_key: str) -> ToolSlot:
        """The slot that offers this item."""
        return next(slot for slot in self._slots if any(item.key == item_key for item in slot.items))


def _by_key(entries: Sequence, key: str):
    """The entry with this key, or ``KeyError``."""
    for entry in entries:
        if entry.key == key:
            return entry
    raise KeyError(key)


def _refuse_duplicates(what: str, keys: Sequence[str]) -> None:
    """Raise if a key occurs twice."""
    twice = sorted({key for key in keys if keys.count(key) > 1})
    if twice:
        raise ValueError(f"{what} keys must be unique: {', '.join(twice)}")
