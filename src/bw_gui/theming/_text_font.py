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

:data:`TEXT_FONT_ITALIC_NAME` is the italic twin (same family and size, kept in
sync by :func:`set_text_font`) for consumers that set ``font=`` themselves but
should still follow the choice, e.g. italic cells. :func:`text_font_char_width`
gives the width of one character for layouts that size fields in characters.
The ready-made settings fields live in ``bw_gui.dialogs.text_font_settings``.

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
    "TEXT_FONT_ITALIC_NAME",
    "TEXT_FONT_NAME",
    "ensure_text_font",
    "normalize_text_font_choice",
    "set_text_font",
    "text_font_char_width",
]

TEXT_FONT_NAME = "BwTextFont"
"""Tk name of the shared ``Text`` font (a named font, see module docstring)."""

TEXT_FONT_ITALIC_NAME = "BwTextFontItalic"
"""Tk name of the italic twin of :data:`TEXT_FONT_NAME` (same family and size)."""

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


def normalize_text_font_choice(family: object, size: object) -> tuple[str, int]:
    """Map a stored choice onto :data:`TEXT_FONT_CHOICES` and the size range, without Tk.

    For settings values: ``None``, an empty or unknown family gives
    :data:`DEFAULT_TEXT_FONT_FAMILY`; a known family is matched case-insensitively
    and returned in its canonical spelling. The size goes through the same
    clamping as :func:`set_text_font`. Whether the family is installed is only
    checked when it is applied.

    Args:
        family: Stored family (any type; only strings can match).
        size: Stored size (anything; unparseable gives the default size).

    Returns:
        ``(family, size)`` as the settings dialog and :func:`set_text_font` expect them.
    """
    wanted = str(family).strip().lower() if isinstance(family, str) else ""
    canonical = next((name for name in TEXT_FONT_CHOICES if name.lower() == wanted), DEFAULT_TEXT_FONT_FAMILY)
    return canonical, _clamped_size(DEFAULT_TEXT_FONT_SIZE if size is None else size)


def ensure_text_font(widget: tk.Misc) -> tkfont.Font:
    """Create :data:`TEXT_FONT_NAME` and its italic twin in *widget*'s interpreter if missing.

    Idempotent: an existing font keeps its current family and size, so calling
    it again at every theme switch never resets a user's choice. The italic twin
    is created with the regular font's current family and size.

    The font is created through Tk's ``font create`` instead of
    ``tkfont.Font(name=...)``: a font created by a ``tkinter.font.Font`` object
    is deleted again when that Python object is garbage-collected, and every
    ``Text`` using it would fall back to Tk's default.

    Args:
        widget: Any widget of the interpreter.

    Returns:
        A handle on the regular named font (does not own it; dropping it deletes nothing).
    """
    names = tkfont.names(widget)
    if TEXT_FONT_NAME not in names:
        family = _installed_family(widget, DEFAULT_TEXT_FONT_FAMILY)
        widget.tk.call("font", "create", TEXT_FONT_NAME, "-family", family, "-size", DEFAULT_TEXT_FONT_SIZE)
    regular = tkfont.Font(root=widget, name=TEXT_FONT_NAME, exists=True)
    if TEXT_FONT_ITALIC_NAME not in names:
        widget.tk.call(
            "font", "create", TEXT_FONT_ITALIC_NAME,
            "-family", regular.cget("family"), "-size", regular.cget("size"), "-slant", "italic",
        )
    return regular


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
        ``(family, size)`` actually applied (to the regular font and its italic twin).
    """
    applied = (_installed_family(widget, family), _clamped_size(size))
    ensure_text_font(widget).configure(family=applied[0], size=applied[1])
    tkfont.Font(root=widget, name=TEXT_FONT_ITALIC_NAME, exists=True).configure(family=applied[0], size=applied[1])
    return applied


def text_font_char_width(widget: tk.Misc) -> int:
    """Width in pixels of one character ("0") in the shared text font.

    Tk sizes a ``Text`` given ``width=`` in characters by the width of "0" in its
    font, so ``pixels // text_font_char_width(widget)`` is the number of
    characters that fit into *pixels* -- also after the user picked a larger
    size or a proportional family. Never returns less than 1.

    Args:
        widget: Any widget of the interpreter.
    """
    return max(1, int(ensure_text_font(widget).measure("0")))
