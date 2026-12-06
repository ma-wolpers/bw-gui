"""The one font of every classic Tk ``Text`` widget -- no field keeps Tk's Courier.

A classic ``tk.Text`` created without ``font=`` shows Tk's ``TkFixedFont``,
on Windows *Courier New* (serifs + monospace). Nobody chose it; it is just Tk's
compiled-in default. bw-gui replaces it with its own named font
:data:`TEXT_FONT_NAME`:

* ``_classic_widgets`` lists ``{"Text": {"font": TEXT_FONT_NAME}}`` in
  ``CLASSIC_WIDGET_CONSTANTS``, so every ``Text`` created later starts with it
  and every existing ``Text`` still on Tk's default takes it at the next theme
  switch. A font a consumer set explicitly stays.
* :func:`set_text_font` reconfigures the named font. Tk redraws every widget
  that uses a named font when the font changes, so the new family/size shows
  at once in all fields -- no listener, no widget walk.

:data:`TEXT_FONT_CHOICES` is the one list of families apps offer in their
settings, so every program shows the same, short choice.

GRENZE: named fonts live per Tk interpreter. Each interpreter gets its own
:data:`TEXT_FONT_NAME` (created by :func:`ensure_text_font`), and
:func:`set_text_font` changes only the interpreter of the widget passed in.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

__all__ = [
    "DEFAULT_TEXT_FONT_FAMILY",
    "DEFAULT_TEXT_FONT_SIZE",
    "MAX_TEXT_FONT_SIZE",
    "MIN_TEXT_FONT_SIZE",
    "TEXT_FONT_CHOICES",
    "TEXT_FONT_NAME",
    "ensure_text_font",
    "set_text_font",
]

TEXT_FONT_NAME = "BwTextFont"
"""Tk name of the shared ``Text`` font (a named font, see module docstring)."""

TEXT_FONT_CHOICES: tuple[str, ...] = ("Consolas", "Cascadia Mono", "Segoe UI", "Calibri", "Arial", "Courier New")
"""Families apps offer for text fields: monospace without serifs first, then proportional, Courier last."""

DEFAULT_TEXT_FONT_FAMILY = "Consolas"
"""Family used until an app sets another one: monospace like Tk's default, but without serifs."""

DEFAULT_TEXT_FONT_SIZE = 10
"""Size in points, the size of Tk's ``TkFixedFont`` on Windows (unchanged look apart from the family)."""

MIN_TEXT_FONT_SIZE = 8
MAX_TEXT_FONT_SIZE = 20


def _installed_family(widget: tk.Misc, family: str) -> str:
    """Return *family* if installed, else the default family, else Tk's fixed-font family.

    Args:
        widget: Any widget of the interpreter whose fonts are asked.
        family: Requested family name (case-insensitive match against installed fonts).

    Returns:
        A family Tk can actually render. Tk itself would silently substitute an
        unknown family with an arbitrary font, so this fallback keeps the result
        predictable (e.g. "Cascadia Mono" on a system without it).
    """
    installed = {name.lower(): name for name in tkfont.families(widget)}
    for candidate in (family, DEFAULT_TEXT_FONT_FAMILY):
        match = installed.get(str(candidate or "").strip().lower())
        if match:
            return match
    return str(tkfont.nametofont("TkFixedFont", root=widget).actual("family"))


def _clamped_size(size: object) -> int:
    """Return *size* as whole points within ``MIN_TEXT_FONT_SIZE..MAX_TEXT_FONT_SIZE``.

    Args:
        size: Requested size; anything not parseable as a number gives the default.
    """
    try:
        points = int(round(float(str(size))))
    except (TypeError, ValueError):
        points = DEFAULT_TEXT_FONT_SIZE
    return max(MIN_TEXT_FONT_SIZE, min(MAX_TEXT_FONT_SIZE, points))


def ensure_text_font(widget: tk.Misc) -> tkfont.Font:
    """Create :data:`TEXT_FONT_NAME` in *widget*'s interpreter if it is missing.

    Idempotent: an existing font keeps its current family and size, so calling
    it again at every theme switch never resets a user's choice.

    The font is created through Tk's ``font create`` instead of
    ``tkfont.Font(name=...)``: a font created by a ``tkinter.font.Font`` object
    is deleted again when that Python object is garbage-collected, and every
    ``Text`` using it would fall back to Tk's default.

    Args:
        widget: Any widget of the interpreter.

    Returns:
        A handle on the named font (does not own it; dropping it deletes nothing).
    """
    if TEXT_FONT_NAME not in tkfont.names(widget):
        family = _installed_family(widget, DEFAULT_TEXT_FONT_FAMILY)
        widget.tk.call("font", "create", TEXT_FONT_NAME, "-family", family, "-size", DEFAULT_TEXT_FONT_SIZE)
    return tkfont.Font(root=widget, name=TEXT_FONT_NAME, exists=True)


def set_text_font(widget: tk.Misc, family: str, size: object = DEFAULT_TEXT_FONT_SIZE) -> tuple[str, int]:
    """Change the font of every ``Text`` that uses :data:`TEXT_FONT_NAME`, live.

    Args:
        widget: Any widget of the interpreter (usually the app's root).
        family: Wanted family, normally one of :data:`TEXT_FONT_CHOICES`. A family
            that is not installed falls back to :data:`DEFAULT_TEXT_FONT_FAMILY`,
            then to the family of Tk's ``TkFixedFont``.
        size: Wanted size in points; clamped to ``MIN_TEXT_FONT_SIZE..MAX_TEXT_FONT_SIZE``,
            unparseable values give :data:`DEFAULT_TEXT_FONT_SIZE`.

    Returns:
        ``(family, size)`` actually applied.
    """
    applied = (_installed_family(widget, family), _clamped_size(size))
    ensure_text_font(widget).configure(family=applied[0], size=applied[1])
    return applied
