"""Shortcut overview (``bw_gui.shortcuts.overview``): format of a line, groups, registry adapter."""

from __future__ import annotations

import pytest

from bw_gui.contracts.key_spec import KeySpec
from bw_gui.contracts.keybinding import KeyBindingDefinition
from bw_gui.shortcuts import OVERVIEW_GROUP_KEY, OverviewEntry, iter_overview_lines, overview_line, registry_overview_entries

_k = KeySpec.parse


def test_line_format_and_grouping():
    entries = [OverviewEntry("a", (_k("4"),), "Format"), OverviewEntry("b", (_k("Ctrl+E"),), "Export"), OverviewEntry("a", (_k("Q"),))]
    assert list(iter_overview_lines(entries)) == ["4/Q   Format", "Strg+E   Export"]
    assert overview_line("Esc", "Zurück") == "Esc   Zurück"


@pytest.mark.parametrize("entries", [[OverviewEntry("a", (_k("4"),))], [OverviewEntry("a", (_k("4"),), "x"), OverviewEntry("a", (_k("5"),), "y")]])
def test_a_group_needs_exactly_one_label(entries):
    with pytest.raises(ValueError, match="exactly one label"):
        list(iter_overview_lines(entries))


def test_a_registry_row_names_its_line_or_joins_another():
    rows = (
        KeyBindingDefinition("view.1", (_k("Ctrl+1"), _k("F5")), "view", description="Vorschau / Text"),
        KeyBindingDefinition("view.2", (_k("Ctrl+2"),), "view", metadata={OVERVIEW_GROUP_KEY: "view.1"}),
        KeyBindingDefinition("back", (_k("Escape"),), "back", description="Zurück"),
    )
    assert list(iter_overview_lines(registry_overview_entries(rows))) == ["Strg+1/2   Vorschau / Text", "Esc   Zurück"]
