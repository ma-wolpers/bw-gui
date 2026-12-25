"""Every bw-gui widget in every theme: no Tk system colour in any style, element option or state.

The showcase holds one of each ttk widget class (through the ``bw_gui.runtime.widgets``
facade), every bw-gui style a consumer may name, the composite bw-gui widgets and the
classic Tk widgets of ``bw_gui.runtime.ui``. ``bw_gui.testing.theme_audit`` then looks
every colour up in every state (``docs/THEME_CONTRACT.md``).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from bw_gui.runtime import ui, widgets
from bw_gui.theming import DEFAULT_THEME, THEME_ORDER, configure_ttk_theme
from bw_gui.theming._theme_manager import get_theme
from bw_gui.theming._ttk_baseline import CLAM_STYLE_NAMES
from bw_gui.testing.theme_audit import audit_theme, format_findings
from bw_gui.widgets import (
    CheckList,
    Checkbox,
    CollapsibleSection,
    CountBox,
    ModulePanel,
    RadioGroup,
    ScrollableFrame,
    SegmentedButtons,
    Switch,
)

LABEL_STYLES = ("TLabel", "Muted.TLabel", "Error.TLabel", "SectionTitle.TLabel", "SettingsHint.TLabel",
                "Title.TLabel", "Status.TLabel")
BUTTON_STYLES = ("TButton", "PrimaryAction.TButton", "SecondaryAction.TButton", "SelectedTile.TButton",
                 "NavAction.TButton",
                 "UtilityAction.TButton", "Action.Primary.TButton", "Action.Secondary.TButton",
                 "Action.Warn.TButton", "Action.Danger.TButton", "Action.Success.TButton",
                 "Action.Tinted.TButton", "Dialog.TButton", "Dialog.Action.Primary.TButton",
                 "Segmented.TButton", "SegmentedActive.TButton")
FRAME_STYLES = ("TFrame", "Surface.TFrame", "Panel.TFrame", "Toolbar.TFrame", "ControlStrip.TFrame",
                "Settings.Panel.TFrame", "Settings.Sidebar.TFrame")


def _build_showcase(parent) -> None:
    """Create one of everything bw-gui themes inside *parent*."""
    for frame_style in FRAME_STYLES:
        frame = widgets.Frame(parent, style=frame_style, padding=2)
        frame.pack(fill="x")
        for label_style in LABEL_STYLES:
            widgets.Label(frame, text=label_style, style=label_style).pack(side="left")
        widgets.Checkbutton(frame, text="ttk").pack(side="left")
        widgets.Radiobutton(frame, text="ttk", value="a").pack(side="left")
        Switch(frame, text="Schalter", variable=ui.BooleanVar(master=parent), on_change=lambda _v: None).pack(side="left")
        Checkbox(frame, text="Kästchen", variable=ui.BooleanVar(master=parent)).pack(side="left")
        CountBox(frame, text="Zähler", variable=ui.IntVar(master=parent, value=2), maximum=3).pack(side="left")
        inner = widgets.Frame(frame)
        inner.pack(side="left")
        widgets.Label(inner, text="durchsichtig").pack()
        if frame_style == "ControlStrip.TFrame":
            widgets.Label(frame, text="Leiste", style="ControlStripLabel.TLabel").pack(side="left")
    for button_style in BUTTON_STYLES:
        widgets.Button(parent, text=button_style, style=button_style).pack(side="left")
    row = widgets.Frame(parent)
    row.pack(fill="x")
    widgets.Checkbutton(row, text="ttk").pack(side="left")
    widgets.Radiobutton(row, text="ttk", value="a").pack(side="left")
    combo = widgets.Combobox(row, values=("a", "b"), state="readonly")
    combo.pack(side="left")
    widgets.Combobox(row, values=("a",)).pack(side="left")
    widgets.Entry(row).pack(side="left")
    widgets.Spinbox(row, from_=0, to=3).pack(side="left")
    widgets.Menubutton(row, text="Menü").pack(side="left")
    widgets.Scale(row, from_=0, to=10).pack(side="left")
    widgets.Progressbar(row, value=40).pack(side="left")
    widgets.Separator(row, orient="vertical").pack(side="left", fill="y")
    widgets.Separator(row, orient="vertical", style="ControlStrip.TSeparator").pack(side="left", fill="y")
    widgets.Sizegrip(row).pack(side="left")
    widgets.Scrollbar(row, orient="vertical").pack(side="left")
    labelframe = widgets.Labelframe(parent, text="Rahmen")
    labelframe.pack(fill="x")
    widgets.Label(labelframe, text="innen").pack()
    for notebook_style in ("TNotebook", "ControlStrip.TNotebook"):
        notebook = widgets.Notebook(parent, style=notebook_style)
        notebook.add(widgets.Frame(notebook), text="Eins")
        notebook.add(widgets.Frame(notebook), text="Zwei")
        notebook.pack(fill="x")
    paned = widgets.Panedwindow(parent, orient="horizontal")
    paned.add(widgets.Frame(paned, width=20, height=10))
    paned.add(widgets.Frame(paned, width=20, height=10))
    paned.pack(fill="x")
    tree = widgets.Treeview(parent, columns=("a",), height=2)
    tree.heading("a", text="Spalte")
    tree.selection_set(tree.insert("", "end", text="Zeile", values=("x",)))
    tree.pack(fill="x")
    composite = widgets.Frame(parent, style="Surface.TFrame")
    composite.pack(fill="x")
    Checkbox(composite, text="Kästchen", variable=ui.BooleanVar(master=parent, value=True)).pack(side="left")
    Switch(composite, text="Schalter", variable=ui.BooleanVar(master=parent), on_change=lambda _v: None).pack(side="left")
    SegmentedButtons(composite, options=[("a", "A", None), ("b", "B", "Bee")], selected="a").pack(side="left")
    RadioGroup(composite, options=[("a", "A"), ("b", "B")], variable=ui.StringVar(master=parent, value="a"),
               title="Wahl").pack(side="left")
    CheckList(composite, groups=[("Gruppe", [("x", "X"), ("y", "Y")])], selected=("x",)).pack(side="left")
    section = CollapsibleSection(composite, "Abschnitt")
    section.pack(side="left")
    widgets.Label(section.content, text="Inhalt").pack()
    panel = ModulePanel(parent, style="Surface.TFrame")
    panel.add_module("main", "Haupt", primary=True)
    panel.add_module("tool", "Werkzeug")
    panel.pack(fill="both")
    scroll = ScrollableFrame(parent)
    widgets.Label(scroll.content, text="gescrollt").pack()
    scroll.pack(fill="x")
    for classic in (ui.Text(parent, height=2), ui.Listbox(parent, height=2), ui.Canvas(parent, height=10),
                    ui.Entry(parent), ui.Label(parent, text="tk"), ui.Frame(parent, height=4)):
        classic.pack(fill="x")


@pytest.fixture
def showcase(_shared_tk_root):
    """A toplevel with the showcase; the default theme is restored afterwards."""
    top = ui.Toplevel(_shared_tk_root)
    top.geometry("+3000+3000")
    _build_showcase(top)
    yield top
    top.destroy()
    configure_ttk_theme(_shared_tk_root, DEFAULT_THEME)


@pytest.mark.parametrize("theme_key", THEME_ORDER)
def test_no_system_colour_in_any_theme(showcase, theme_key):
    configure_ttk_theme(showcase, theme_key)
    showcase.update_idletasks()
    findings = audit_theme(showcase, get_theme(theme_key).values())
    assert not findings, f"{theme_key}:\n{format_findings(findings)}"


def test_baseline_covers_every_style_clam_configures(_shared_tk_root):
    """``CLAM_STYLE_NAMES`` names every style clam's own script configures or maps."""
    library = Path(str(_shared_tk_root.tk.eval("set ttk::library")))
    script = (library / "clamTheme.tcl").read_text(encoding="utf-8")
    named = set(re.findall(r"ttk::style (?:configure|map) (\S+)", script)) - {"$style.Tab"}
    named = {name.strip('"') for name in named}
    assert named <= set(CLAM_STYLE_NAMES), sorted(named - set(CLAM_STYLE_NAMES))
