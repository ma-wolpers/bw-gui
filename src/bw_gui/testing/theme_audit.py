"""Theme audit: find every colour on screen that does not come from the bw-gui theme (test helper).

The rule (``docs/THEME_CONTRACT.md``): no widget ever keeps a Tk system colour -
not in any state (readonly, pressed, focus, disabled ...), not in any element
option (border, light/dark bevel, trough, arrow, indicator ...).
:func:`audit_theme` walks a widget tree and reports each violation once per
(style, option, state):

* ``system-colour`` - a ttk style resolves to a colour of Tk's ``clam`` theme
  (read at run time from the theme's own script ``$ttk::library/clamTheme.tcl``,
  never from a copied list) or to a Windows system colour (``System...``).
* ``unset-colour`` - a colour option an element of the widget's layout uses is
  not set in any style of its chain, so the element's compiled-in default shows.
* ``classic-colour`` - a classic Tk widget (``Canvas``, ``Text``, ``Listbox`` ...)
  still holds a system or clam colour in one of its colour options.
* ``box`` - a content widget (label, check/radio button, label frame, frame without
  a style of its own) whose background differs from the surface it sits on
  (``bw_gui.theming._surfaces.surface_of``, the same walk the widgets use). A
  program's own label style with a background of its own is reported too.

Detection limits (deliberate):

* A clam value that is *also* a token value of the active theme (a light theme's
  ``bg_surface`` may be ``#ffffff``) counts as themed.
* Only widgets that exist in the tree are checked, in the states listed in
  :data:`STATES`; a combobox popdown that was never opened is not in the tree (its
  listbox follows the option database of ``_classic_widgets``).
* The native Windows menu bar is drawn by the OS and is out of reach (GRENZE).
"""

from __future__ import annotations

import re
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import ttk
from typing import Iterable, Iterator

from bw_gui.theming._surfaces import requested_style, surface_of

__all__ = ["STATES", "ThemeFinding", "audit_theme", "clam_colours", "format_findings"]

STATES: tuple[tuple[str, ...], ...] = (
    (), ("active",), ("pressed",), ("focus",), ("disabled",), ("readonly",), ("readonly", "focus"),
    ("selected",), ("selected", "focus"), ("disabled", "selected"), ("alternate",), ("disabled", "alternate"),
    ("invalid",), ("user1",), ("selected", "user1"),
)
"""ttk state combinations every style is looked up in."""

_SUB_STYLES = {"TLabelframe": (".Label",), "TNotebook": (".Tab",), "Treeview": (".Heading", ".Item", ".Cell", ".Row")}
_PANED_SASHES = ("Horizontal.Sash", "Vertical.Sash")
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_CONTENT_CLASSES = ("TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe", "TFrame")


@dataclass(frozen=True, slots=True)
class ThemeFinding:
    """One colour that does not come from the theme.

    Attributes:
        kind:   ``system-colour``, ``unset-colour``, ``classic-colour`` or ``box``.
        style:  The ttk style (as Tk resolves it) or ``"(tk) <Class>"``.
        option: The colour option, e.g. ``fieldbackground``.
        state:  The ttk state it was looked up in (``"-"`` = no state).
        value:  The colour found (empty for ``unset-colour``).
        widget: Tk path of the first widget that showed it.
    """

    kind: str
    style: str
    option: str
    state: str
    value: str
    widget: str


def clam_colours(widget: tk.Misc) -> frozenset[str]:
    """Return every colour Tk's ``clam`` theme script sets (lower-case hex plus ``black``/``white``).

    Read from the theme's script in the running Tk (``$ttk::library/clamTheme.tcl``),
    so a Tk update that changes clam's palette is picked up without editing bw-gui.

    Args:
        widget: Any widget of the interpreter to ask.
    """
    library = Path(str(widget.tk.eval("set ttk::library")))
    text = (library / "clamTheme.tcl").read_text(encoding="utf-8")
    return frozenset({match.lower() for match in _HEX.findall(text)} | {"black", "white"})


def _is_colour_option(name: str) -> bool:
    """Return whether an element or widget option *name* holds a colour."""
    return name.endswith(("color", "background", "foreground"))


def _elements(layout: Iterable) -> Iterator[str]:
    """Yield every element name of a ttk layout tree."""
    for element, spec in layout or ():
        yield element
        yield from _elements(spec.get("children", ()))


def _tk_style(widget: tk.Misc) -> str | None:
    """Return the style Tk itself uses for a ttk *widget* (``None`` for classic widgets)."""
    if not isinstance(widget, ttk.Widget):
        return None
    return str(widget.tk.call(widget._w, "cget", "-style")) or widget.winfo_class()


class _Audit:
    """One audit run: caches per style, collects findings in first-seen order."""

    def __init__(self, root: tk.Misc, theme_values: Iterable[str]) -> None:
        self._style = ttk.Style(root)
        themed = {value.lower() for value in theme_values}
        self._foreign = clam_colours(root) - themed
        self._options: dict[str, tuple[str, ...]] = {}
        self._seen: set[tuple[str, str, str, str]] = set()
        self.findings: list[ThemeFinding] = []

    def _is_foreign(self, value: str) -> bool:
        """Return whether *value* is a clam or Windows system colour (not a theme value)."""
        text = str(value).strip().lower()
        return text in self._foreign or text.startswith("system")

    def _add(self, kind: str, style: str, option: str, state: str, value: str, widget: str) -> None:
        """Record a finding unless the same (kind, style, option, state) is known already."""
        key = (kind, style, option, state)
        if key not in self._seen:
            self._seen.add(key)
            self.findings.append(ThemeFinding(kind, style, option, state, value, widget))

    def _colour_options(self, style: str) -> tuple[str, ...]:
        """Return the colour options the elements of *style*'s layout read."""
        if style not in self._options:
            options: set[str] = set()
            try:
                layout = self._style.layout(style)
            except tk.TclError:
                layout = ()
            for element in _elements(layout):
                options.update(opt.lstrip("-") for opt in self._style.element_options(element))
            self._options[style] = tuple(sorted(o for o in options if _is_colour_option(o)))
        return self._options[style]

    def check_style(self, style: str, widget: str) -> None:
        """Look up every colour option of *style* in every state of :data:`STATES`."""
        for option in self._colour_options(style):
            for state in STATES:
                value = str(self._style.lookup(style, option, state))
                label = " ".join(state) or "-"
                if not value:
                    self._add("unset-colour", style, option, label, "", widget)
                elif self._is_foreign(value):
                    self._add("system-colour", style, option, label, value, widget)

    def check_classic(self, widget: tk.Misc) -> None:
        """Check the colour options of a classic Tk *widget*."""
        try:
            options = widget.configure()
        except tk.TclError:
            return
        for name, spec in (options or {}).items():
            if len(spec) < 5 or not _is_colour_option(name.lower()):
                continue
            value = str(spec[4])
            if value and self._is_foreign(value):
                self._add("classic-colour", f"(tk) {widget.winfo_class()}", name, "-", value, str(widget))

    def check_box(self, widget: tk.Misc, style: str) -> None:
        """Report a content *widget* whose background differs from its surface's."""
        base = widget.winfo_class()
        if base not in _CONTENT_CLASSES or (base == "TFrame" and requested_style(widget)):
            return
        surface = surface_of(widget)
        state = tuple(s for s in widget.state() if not s.startswith("!"))
        own = str(self._style.lookup(style, "background", state)).lower()
        expected = str(self._style.lookup(surface, "background")).lower()
        if own != expected:
            self._add("box", style, "background", f"on {surface} ({expected})", own, str(widget))

    def walk(self, widget: tk.Misc) -> None:
        """Audit *widget* and all its descendants (iteratively)."""
        pending = [widget]
        while pending:
            current = pending.pop()
            style = _tk_style(current)
            if style is None:
                self.check_classic(current)
            else:
                self.check_style(style, str(current))
                self.check_box(current, style)
                base = current.winfo_class()
                for suffix in _SUB_STYLES.get(base, ()):
                    self.check_style(style + suffix, str(current))
                if base == "TPanedwindow":
                    for sash in _PANED_SASHES:
                        self.check_style(sash, str(current))
            pending.extend(reversed(current.winfo_children()))


def audit_theme(root: tk.Misc, theme_values: Iterable[str] = ()) -> list[ThemeFinding]:
    """Return every non-theme colour in the widget tree below (and including) *root*.

    Call it after ``configure_ttk_theme`` and an ``update_idletasks``.

    Args:
        root:         Top of the tree to check (a ``Tk``, ``Toplevel`` or any widget).
        theme_values: The colour values of the active theme; a clam colour that is
                      one of them counts as themed (see the module docstring).

    Returns:
        Findings in first-seen order, one per (kind, style, option, state).
    """
    audit = _Audit(root, theme_values)
    audit.walk(root)
    return audit.findings


def format_findings(findings: Iterable[ThemeFinding]) -> str:
    """Render findings one per line, for assertion messages."""
    return "\n".join(
        f"{f.kind}: {f.style} {f.option}[{f.state}] = {f.value or '(unset)'}  ({f.widget})" for f in findings
    )
