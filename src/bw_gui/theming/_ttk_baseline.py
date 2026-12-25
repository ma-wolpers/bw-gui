"""ttk baseline: no style of the ``clam`` theme keeps one of clam's own colours (private).

``configure_ttk_theme`` uses Tk's ``clam`` theme. clam sets grey colours on three
levels, and each one shows through somewhere unless it is replaced
(``docs/THEME_CONTRACT.md``, "ttk baseline"):

1. **Root style** ``.`` - the default of every option for every style. Set here
   for *every* colour option an element can read (:data:`ROOT_COLOURS`).
2. **State maps** - ``ttk::style map`` entries such as "readonly combobox field =
   ``#dcdad5``". ttk checks the maps of the *whole* style chain before it falls
   back to any configured default (verified by a spike, 2026-12-17): clam's map
   ``. background {active #eeebe7}`` beats a ``TLabel`` background. So every
   colour map clam defines is replaced: by bw-gui's own map from
   :func:`_class_maps`, or by an empty map. Which maps clam has is read at run time
   (``style.map(name)`` for each of :data:`CLAM_STYLE_NAMES`), not copied.
3. **Class styles bw-gui did not cover** (``TLabelframe``, ``TPanedwindow`` and
   its sash, ``TRadiobutton``, ``TSeparator``, ``TNotebook``, ``TScale``,
   ``TProgressbar``, ``TSpinbox``, ``TMenubutton`` ...) - :func:`_class_styles`.

``configure_baseline`` runs on every theme switch *before* the specific bw-gui
styles of ``_ttk_theme``, which may then add their own maps on top.

Consequence for consumers: a map a program puts on one of the base style names
(``TButton``, ``TCombobox`` ...) is replaced on the next theme switch - style it
in the theme hook that runs after ``configure_ttk_theme`` (as the contract
already asks for every style).
"""

from __future__ import annotations

from tkinter import ttk
from typing import Mapping

from ._color_math import _mix

__all__ = ["CLAM_STYLE_NAMES", "ROOT_COLOURS", "SEMIBOLD_SMALL_FONT", "configure_baseline", "trough_color"]

SEMIBOLD_SMALL_FONT: tuple[str, int] = ("Segoe UI Semibold", 9)
"""The one small emphasis font of bw-gui styles: group titles (``TLabelframe.Label``),
control-strip labels and the active segment."""

CLAM_STYLE_NAMES: tuple[str, ...] = (
    ".", "TButton", "Toolbutton", "TCheckbutton", "TRadiobutton", "TMenubutton", "TEntry", "TCombobox",
    "ComboboxPopdownFrame", "TSpinbox", "TNotebook", "TNotebook.Tab", "Heading", "Treeview", "TLabelframe",
    "TProgressbar", "Sash", "TScale", "TScrollbar", "TPanedwindow", "TSeparator", "TSizegrip", "TFrame", "TLabel",
)
"""Every style name clam configures or maps (a test checks this against clam's script)."""

ROOT_COLOURS: tuple[str, ...] = (
    "background", "foreground", "fieldbackground", "bordercolor", "lightcolor", "darkcolor", "troughcolor",
    "selectbackground", "selectforeground", "insertcolor", "arrowcolor", "focuscolor",
    "indicatorbackground", "indicatorforeground", "indicatorcolor", "upperbordercolor", "lowerbordercolor",
    "gripcolor",
)
"""Colour options set on the root style ``.`` (every option an element of clam reads)."""

_MAP_COLOURS = frozenset(ROOT_COLOURS)
_SCROLLBAR_STYLES = ("TScrollbar", "Horizontal.TScrollbar", "Vertical.TScrollbar")


def trough_color(theme: Mapping[str, str]) -> str:
    """Return the trough colour of scrollbars, scales and progress bars (one value for all)."""
    return _mix(theme["bg_surface"], theme.get("panel_strong", theme["bg_panel"]), 0.35)


def _root_colours(theme: Mapping[str, str]) -> dict[str, str]:
    """Map every option of :data:`ROOT_COLOURS` to its theme colour."""
    border = theme["border"]
    return {
        "background": theme["bg_main"],
        "foreground": theme["fg_primary"],
        "fieldbackground": theme["bg_surface"],
        "bordercolor": border,
        "lightcolor": border,
        "darkcolor": border,
        "troughcolor": trough_color(theme),
        "selectbackground": theme["selection_bg"],
        "selectforeground": theme["selection_fg"],
        "insertcolor": theme["fg_primary"],
        "arrowcolor": theme["fg_primary"],
        "focuscolor": theme["focus_ring"],
        "indicatorbackground": theme["bg_surface"],
        "indicatorforeground": theme["fg_primary"],
        "indicatorcolor": theme["bg_surface"],
        "upperbordercolor": border,
        "lowerbordercolor": border,
        "gripcolor": border,
    }


def _class_maps(theme: Mapping[str, str]) -> dict[str, dict[str, list[tuple]]]:
    """Return bw-gui's state maps for the base styles; every other clam colour map is emptied.

    Only states whose look must differ from the configured colour get an entry.
    """
    hover = theme["accent_soft"]
    muted_panel = theme["bg_panel"]
    panel = theme.get("panel_strong", theme["bg_panel"])
    scroll_active = _mix(theme["accent_soft"], theme["bg_surface"], 0.66)
    scroll_maps = {"background": [("active", scroll_active), ("pressed", scroll_active)],
                   "arrowcolor": [("active", theme["fg_primary"]), ("pressed", theme["fg_primary"]),
                                  ("disabled", theme["fg_muted"])]}
    focus = theme["focus_ring"]
    indicator = [("pressed", muted_panel), ("disabled", muted_panel), ("alternate", theme["accent"])]
    field_states = {"bordercolor": [("focus", focus)], "arrowcolor": [("disabled", theme["fg_muted"])]}
    return {
        ".": {"foreground": [("disabled", theme["fg_muted"])]},
        "Toolbutton": {"background": [("pressed", hover), ("active", hover), ("selected", hover)]},
        "TCheckbutton": {"indicatorbackground": indicator},
        "TRadiobutton": {"indicatorbackground": indicator},
        "TMenubutton": {"background": [("pressed", hover), ("active", hover)]},
        "TEntry": {"fieldbackground": [("readonly", muted_panel), ("disabled", muted_panel)],
                   "bordercolor": [("focus", focus)], "lightcolor": [("focus", focus)]},
        "TCombobox": {"fieldbackground": [("disabled", muted_panel)],
                      "background": [("pressed", hover), ("active", hover)], **field_states},
        "TSpinbox": {"fieldbackground": [("readonly", muted_panel), ("disabled", muted_panel)],
                     "background": [("pressed", hover), ("active", hover)], **field_states},
        "TNotebook.Tab": {"background": [("selected", theme["bg_surface"]), ("active", hover)],
                          "lightcolor": [("selected", theme["bg_surface"])]},
        "Treeview": {"bordercolor": [("focus", focus)], "background": [("selected", theme["selection_bg"])],
                     "foreground": [("selected", theme["selection_fg"])]},
        "Treeview.Heading": {"background": [("active", _mix(panel, theme["accent"], 0.08))]},
        **{name: scroll_maps for name in _SCROLLBAR_STYLES},
        "TScale": {"background": [("pressed", hover), ("active", hover)]},
    }


def _class_styles(theme: Mapping[str, str]) -> dict[str, dict[str, object]]:
    """Return the configured colours of the base styles bw-gui did not cover before."""
    panel = theme.get("panel_strong", theme["bg_panel"])
    border = theme["border"]
    button = {"background": theme["secondary_soft"], "foreground": theme["fg_primary"]}
    return {
        "TLabelframe": {"background": theme["bg_main"], "relief": "solid", "borderwidth": 1},
        # Group titles: semibold and muted, so the content reads first (user decision 2026-12-25,
        # taken over from Blattwerk as the standard for every program).
        "TLabelframe.Label": {"background": theme["bg_main"], "foreground": theme["fg_muted"],
                              "font": SEMIBOLD_SMALL_FONT},
        "TCheckbutton": {"background": theme["bg_main"], "indicatorbackground": theme["bg_surface"]},
        "TRadiobutton": {"background": theme["bg_main"], "indicatorbackground": theme["bg_surface"]},
        "TPanedwindow": {"background": theme["bg_main"]},
        "Sash": {"background": panel, "bordercolor": panel, "lightcolor": panel, "darkcolor": panel, "gripcount": 0},
        "TSeparator": {"background": border},
        "TNotebook": {"background": theme["bg_main"]},
        "TNotebook.Tab": {"background": panel, "foreground": theme["fg_primary"], "lightcolor": panel},
        "TScale": {"background": theme["secondary_soft"]},
        "TProgressbar": {"background": theme["accent"], "lightcolor": theme["accent"], "darkcolor": theme["accent"]},
        "TSpinbox": {**button, "fieldbackground": theme["bg_surface"]},
        "TMenubutton": button,
        "Toolbutton": button,
        "TSizegrip": {"background": theme["bg_main"]},
        "Heading": {"background": panel, "foreground": theme["fg_primary"]},
        "TEntry": {"fieldbackground": theme["bg_surface"], "foreground": theme["fg_primary"]},
        "TCombobox": {"fieldbackground": theme["bg_surface"], "background": theme["bg_surface"],
                      "foreground": theme["fg_primary"]},
        **{name: {"troughcolor": trough_color(theme), "background": _mix(border, theme["bg_surface"], 0.46),
                  "gripcount": 0} for name in _SCROLLBAR_STYLES},
        "Treeview": {"background": theme["bg_surface"], "fieldbackground": theme["bg_surface"],
                     "foreground": theme["fg_primary"], "lightcolor": theme["bg_surface"],
                     "darkcolor": theme["bg_surface"], "rowheight": 24},
        "Treeview.Heading": {"background": panel, "foreground": theme["fg_primary"], "lightcolor": panel,
                             "darkcolor": panel, "relief": "flat"},
    }


def configure_baseline(style: ttk.Style, theme: Mapping[str, str]) -> None:
    """Replace every clam colour by a theme colour (call once per theme switch, clam active).

    Order: root colours, then the maps (bw-gui's or empty, for each colour option
    clam maps on a style of :data:`CLAM_STYLE_NAMES`), then the class styles.

    Args:
        style: The ``ttk.Style`` of the target interpreter, ``clam`` already in use.
        theme: Resolved bw-gui theme dict.
    """
    style.configure(".", **_root_colours(theme))
    maps = _class_maps(theme)
    for name in dict.fromkeys((*CLAM_STYLE_NAMES, *maps)):
        wanted = dict(maps.get(name, {}))
        for option in style.map(name):
            if option in _MAP_COLOURS:
                wanted.setdefault(option, [])
        for option, spec in wanted.items():
            style.map(name, **{option: spec})
    for name, options in _class_styles(theme).items():
        style.configure(name, **options)
