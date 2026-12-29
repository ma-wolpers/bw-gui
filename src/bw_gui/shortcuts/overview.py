"""Shortcut overview: one line per group of keys, derived from the tables that bind them.

Nobody writes the text of a key by hand: a program turns each of its key tables into
``OverviewEntry``s (:func:`registry_overview_entries` for a key binding registry, an
adapter of its own for any other table), and :func:`iter_overview_lines` makes the lines.
Entries of a group become one line (``humanize_key_group``: "4/Q/5", "Strg+1/2/3"); the
text after the keys is the label of the group. Where the lines are shown, usually as
disabled menu rows, is the program's business.

Without Tk.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from bw_gui.contracts.key_spec import KeySpec
from bw_gui.contracts.keybinding import KeyBindingDefinition

from .label_formatter import humanize_key_group

__all__ = ["OVERVIEW_GROUP_KEY", "OverviewEntry", "iter_overview_lines", "overview_line", "registry_overview_entries"]

OVERVIEW_GROUP_KEY = "overview_group"
"""Metadata key of a registry row that belongs to the group of another row in the overview."""

OVERVIEW_GAP = "   "
"""Space between keys and label of a line."""


@dataclass(frozen=True)
class OverviewEntry:
    """One key (or alternatives for the same thing) in the overview.

    Attributes:
        group: Group id; entries with the same one become one line. Without a group the
            entry's own id.
        keys: The keys of the entry, alternatives included.
        label: Text of the line; exactly one entry of each group has it.
    """

    group: str
    keys: tuple[KeySpec, ...]
    label: str = ""


def overview_line(keys_text: str, label: str) -> str:
    """The one place for the format of a line: ``"Strg+E   Exportieren"``."""
    return f"{keys_text}{OVERVIEW_GAP}{label}"


def iter_overview_lines(entries: Iterable[OverviewEntry]) -> Iterator[str]:
    """One line per group, in the order of each group's first entry.

    Raises:
        ValueError: A group has no label or more than one. Which text belongs to its keys
            would be a guess (an error in the table).
    """
    groups: dict[str, tuple[list[KeySpec], list[str]]] = {}
    for entry in entries:
        keys, labels = groups.setdefault(entry.group, ([], []))
        keys.extend(entry.keys)
        if entry.label:
            labels.append(entry.label)
    for group, (keys, labels) in groups.items():
        if len(labels) != 1:
            raise ValueError(f"overview group {group!r} needs exactly one label, has {labels}")
        yield overview_line(humanize_key_group(keys), labels[0])


def registry_overview_entries(definitions: Iterable[KeyBindingDefinition]) -> tuple[OverviewEntry, ...]:
    """Entries of a key binding registry: ``description`` is the label, ``metadata[OVERVIEW_GROUP_KEY]`` the group.

    The first key of a row is shown (``primary_key``), as in the menu hint.
    """
    return tuple(
        OverviewEntry(definition.metadata.get(OVERVIEW_GROUP_KEY, definition.binding_id), (definition.primary_key,), definition.description)
        for definition in definitions
    )
