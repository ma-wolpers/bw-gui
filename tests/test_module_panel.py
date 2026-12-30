"""Real-Tk tests for `ModulePanel` (user-arranged collapsible modules) and `SegmentedButtons`.

Layouts place every module where the contract says (same widgets, never
re-created), `on_change` runs only on user actions and rolls back when it
raises, hidden modules leave every layout, and the tab layout always shows
the chosen tool expanded. Session-scoped `_shared_tk_root` as in
`test_collapsible_section.py`.
"""

from __future__ import annotations

import pytest

from bw_gui.runtime import widgets
from bw_gui.widgets import LAYOUT_COLUMNS, LAYOUT_STACK, LAYOUT_TABS, ModulePanel, ModulePanelState, SegmentedButtons
from bw_gui.widgets.segmented_buttons import ACTIVE_STYLE, STYLE


@pytest.fixture
def root(_shared_tk_root):
    for child in _shared_tk_root.winfo_children():
        child.destroy()
    _shared_tk_root.geometry("700x500+0+0")
    yield _shared_tk_root
    for child in _shared_tk_root.winfo_children():
        child.destroy()


def _panel(root, **kwargs) -> tuple[ModulePanel, list]:
    changes: list[ModulePanelState] = []
    panel = ModulePanel(root, on_change=changes.append, **kwargs)
    panel.pack(fill="both", expand=True)
    for key, title, primary in (("grade", "Bewerten", True), ("marks", "Markierungen", False), ("tools", "Auswahl", False)):
        module = panel.add_module(key, title, primary=primary)
        for row in range(3):
            widgets.Label(module.content, text=f"{title} {row}").pack(anchor="w")
    root.update()
    return panel, changes


def _x(panel, key) -> int:
    return panel.module(key).winfo_rootx() - panel.winfo_rootx()


def _shown(panel) -> list[str]:
    return [key for key in ("grade", "marks", "tools") if panel.module(key).winfo_ismapped()]


def test_stack_is_the_default_and_shows_every_module_below_each_other(root):
    panel, changes = _panel(root)
    assert panel.layout == LAYOUT_STACK
    assert _shown(panel) == ["grade", "marks", "tools"]
    ys = [panel.module(key).winfo_rooty() for key in ("grade", "marks", "tools")]
    assert ys == sorted(ys) and len(set(ys)) == 3
    assert {_x(panel, key) for key in ("grade", "marks", "tools")} == {0}
    assert changes == []


def test_columns_put_primary_left_and_tools_right_and_back_keeps_the_same_widgets(root):
    panel, changes = _panel(root)
    grade = panel.module("grade")
    panel._layout_buttons.button(LAYOUT_COLUMNS).invoke()
    root.update()
    assert changes == [ModulePanelState(LAYOUT_COLUMNS)]
    assert _x(panel, "grade") == 0 and _x(panel, "marks") > 100 and _x(panel, "tools") == _x(panel, "marks")
    assert panel.module("tools").winfo_rooty() > panel.module("marks").winfo_rooty()
    panel._layout_buttons.button(LAYOUT_STACK).invoke()
    root.update()
    assert panel.module("grade") is grade and _shown(panel) == ["grade", "marks", "tools"]
    assert {_x(panel, key) for key in ("grade", "marks", "tools")} == {0}


def test_tabs_show_primary_and_only_the_chosen_tool_always_expanded(root):
    panel, changes = _panel(root, state=ModulePanelState(LAYOUT_TABS, frozenset({"tools"})))
    assert _shown(panel) == ["grade", "marks"]
    assert panel._tab_bar.keys == ("marks", "tools") and panel._tab_bar.selected == "marks"
    panel._tab_bar.button("tools").invoke()  # a collapsed tool opens when its tab is chosen
    root.update()
    assert _shown(panel) == ["grade", "tools"]
    assert panel.module("tools").collapsed is False
    assert changes[-1] == ModulePanelState(LAYOUT_TABS, frozenset(), "tools")
    panel.module("tools").toggle()  # the shown tab cannot be collapsed
    root.update()
    assert panel.module("tools").collapsed is False and len(changes) == 1


def test_collapsing_a_module_is_reported_and_kept_across_layouts(root):
    panel, changes = _panel(root)
    panel.module("marks").toggle()
    assert changes == [ModulePanelState(LAYOUT_STACK, frozenset({"marks"}))]
    panel.select_layout(LAYOUT_COLUMNS)
    assert panel.module("marks").collapsed is True


def test_a_rejecting_on_change_rolls_the_layout_back(root):
    def reject(_state):
        raise RuntimeError("nein")

    panel = ModulePanel(root, on_change=reject)
    panel.pack(fill="both", expand=True)
    panel.add_module("grade", "Bewerten", primary=True)
    panel.add_module("marks", "Markierungen")
    with pytest.raises(RuntimeError):
        panel.select_layout(LAYOUT_COLUMNS)
    assert panel.layout == LAYOUT_STACK
    assert panel._layout_buttons.selected == LAYOUT_STACK
    with pytest.raises(RuntimeError):
        panel.module("marks").toggle()
    assert panel.module("marks").collapsed is False and panel.state.collapsed == frozenset()


def test_hidden_modules_leave_every_layout_and_set_state_never_reports(root):
    panel, changes = _panel(root)
    panel.set_module_hidden("tools", True)
    root.update()
    assert _shown(panel) == ["grade", "marks"]
    panel.set_state(ModulePanelState(LAYOUT_TABS))
    root.update()
    assert panel._tab_bar.keys == ("marks",)
    panel.set_module_hidden("tools", False)
    assert panel._tab_bar.keys == ("marks", "tools")
    assert changes == []


def test_an_unknown_stored_layout_falls_back_to_stack(root):
    panel, _changes = _panel(root, state=ModulePanelState("gitter"))
    assert panel.layout == LAYOUT_STACK


def test_segmented_buttons_style_the_active_one_and_report_only_real_changes(root):
    picked: list[str] = []
    row = SegmentedButtons(root, options=[("a", "A", "Erste"), ("b", "B", None)], selected="a", on_select=picked.append)
    row.pack()
    assert str(row.button("a").cget("style")) == ACTIVE_STYLE and str(row.button("b").cget("style")) == STYLE
    row.button("a").invoke()
    row.button("b").invoke()
    assert picked == ["b"] and row.selected == "b"
    row.set_selected("a")
    assert picked == ["b"]
    row.set_options([("c", "C", None)])
    assert row.keys == ("c",) and row.selected is None
    with pytest.raises(ValueError):
        row.set_options([("x", "X", None), ("x", "Y", None)])


def test_without_layouts_to_choose_the_modules_are_stacked_and_only_collapse(root):
    panel, changes = _panel(root, layout_options=(), state=ModulePanelState(LAYOUT_TABS, frozenset({"marks"}), "tools"))
    assert not panel._layout_buttons.winfo_ismapped() and panel.top_row.winfo_height() <= 1
    assert panel.layout == LAYOUT_STACK and _shown(panel) == ["grade", "marks", "tools"] and panel.module("marks").collapsed
    with pytest.raises(ValueError):
        panel.select_layout(LAYOUT_COLUMNS)
    panel.set_state(ModulePanelState(LAYOUT_COLUMNS, frozenset()))
    assert panel.layout == LAYOUT_STACK and changes == []
    panel._on_section_toggled("marks", True)
    assert changes == [ModulePanelState(LAYOUT_STACK, frozenset({"marks"}))]
