"""Editing commands of the multi-cursor ``Text`` and their keys (pure, no Tk).

The single source for the keys ``MultiCursorController`` binds (undo, redo, copy, cut,
paste, select all) and for the keys a consumer shows next to the same commands in a
menu (``compose_menu_label(label, command.primary_key)``). Consumers name the commands
themselves; the table holds no labels. Run a command from a menu with
``MultiCursorController.invoke(name)`` (``docs/MULTICURSOR_CONTRACT.md``, "Commands for
menus").
"""

from __future__ import annotations

from dataclasses import dataclass

from .key_spec import KeySpec


@dataclass(frozen=True)
class MultiCursorCommand:
    """One editing command of the multi-cursor ``Text``.

    Attributes:
        name: Stable command name (``"undo"``, ``"copy"`` ...); also the suffix of the
            binding id ``multicursor.<name>``.
        keys: The key alternatives that run the command (any-of, like
            ``KeyBindingDefinition.keys``).
    """

    name: str
    keys: tuple[KeySpec, ...]

    @property
    def primary_key(self) -> KeySpec:
        """The first key: the one shown in menu hints and overviews."""
        return self.keys[0]


_k = KeySpec.parse

MULTICURSOR_COMMANDS: tuple[MultiCursorCommand, ...] = (
    MultiCursorCommand("undo", (_k("Ctrl+Z"),)),
    MultiCursorCommand("redo", (_k("Ctrl+Y"), _k("Ctrl+Shift+Z"))),
    MultiCursorCommand("cut", (_k("Ctrl+X"),)),
    MultiCursorCommand("copy", (_k("Ctrl+C"),)),
    MultiCursorCommand("paste", (_k("Ctrl+V"),)),
    MultiCursorCommand("select_all", (_k("Ctrl+A"),)),
)
"""All commands in the usual menu order (history, then clipboard, then select all)."""


def multicursor_command(name: str) -> MultiCursorCommand:
    """Return the command called *name*.

    Raises:
        ValueError: No command has that name.
    """
    for command in MULTICURSOR_COMMANDS:
        if command.name == name:
            return command
    known = ", ".join(command.name for command in MULTICURSOR_COMMANDS)
    raise ValueError(f"Unknown multi-cursor command {name!r} (known: {known})")
