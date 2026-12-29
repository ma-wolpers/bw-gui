"""What the rows of a menu popup look like (private to bw-gui, used by ``MenuPopupStack``).

Builds and colours the row widgets of one popup. What a row does when it is hovered, clicked
or reached by keyboard belongs to the stack.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Mapping

from ._menu_mnemonics import mnemonic_row_texts
from ._toggle_glyphs import glyph_image, glyph_row_pady, is_binary, text_prefix
from .menu_types import MenuItem

_ROW_FONT = ("Segoe UI", 9)
"""Font of every popup row; also measured for the mnemonic column, so both stay in sync."""


def build_rows(
    body: tk.Widget, items: tuple[MenuItem, ...], theme: Mapping[str, str]
) -> list[tuple[tk.Widget, MenuItem]]:
    """Pack one widget per item into *body* and return the rows the user can pick, in order.

    Separators, descriptions and disabled items are drawn but not returned. Every row and
    separator is tagged (``_bw_menu_row``, ``_bw_menu_separator``) for :func:`recolor_rows`.
    """
    navigable_rows: list[tuple[tk.Widget, MenuItem]] = []
    text_rows: list[tuple[tk.Label, str, str | None, int]] = []
    for item in items:
        if item.type == "separator":
            separator = tk.Frame(body, height=1, bg=theme["border"], bd=0, highlightthickness=0)
            setattr(separator, "_bw_menu_separator", True)
            separator.pack(fill="x", padx=8, pady=4)
            continue

        if item.type == "description":
            description_label = tk.Label(
                body,
                text=item.label,
                anchor="w",
                justify="left",
                bg=theme["bg_surface"],
                fg=theme["fg_muted"],
                padx=10,
                pady=6,
                wraplength=280,
                font=_ROW_FONT,
            )
            setattr(description_label, "_bw_menu_row", True)
            setattr(description_label, "_bw_menu_base_fg", theme["fg_muted"])
            description_label.pack(fill="x")
            continue

        fg = theme["fg_muted"] if item.type == "disabled" else theme["fg_primary"]
        prefix = ""
        suffix = ""
        if item.type == "radio":
            prefix = "● " if item.checked else "○ "
        glyph = glyph_image(body, item.type, item.checked, item.mixed) if is_binary(item) else None
        prefix = text_prefix(item.type, item.checked, item.mixed) if is_binary(item) and glyph is None else prefix
        if item.type == "submenu":
            suffix = "   ›"  # "▸" is missing from Segoe UI (tiny fallback font); "›" is not

        row = tk.Label(
            body,
            text=f"{prefix}{item.label}{suffix}",
            image=glyph or "", compound="left", anchor="w",
            justify="left",
            bg=theme["bg_surface"],
            fg=fg,
            padx=10,
            pady=glyph_row_pady(body, glyph, base_pady=6, font=_ROW_FONT),
            font=_ROW_FONT,
        )
        setattr(row, "_bw_menu_row", True)
        setattr(row, "_bw_menu_base_fg", fg)
        row.pack(fill="x")
        text_rows.append((row, f"{prefix}{item.label}{suffix}", item.mnemonic, glyph.width() if glyph else 0))
        if item.type != "disabled":
            navigable_rows.append((row, item))

    _apply_mnemonic_column(body, text_rows)
    return navigable_rows


def _apply_mnemonic_column(body: tk.Widget, text_rows: list) -> None:
    """Show each row's mnemonic right-aligned inside the row's own label (see ``mnemonic_row_texts``)."""
    if not any(letter for _row, _text, letter, _extra in text_rows):
        return
    measure = tkfont.Font(root=body, font=_ROW_FONT).measure
    texts = mnemonic_row_texts([(text, letter, extra) for _row, text, letter, extra in text_rows], measure)
    for (row, _text, letter, _extra), text in zip(text_rows, texts):
        if letter is not None:
            row.configure(text=text)


def highlight_row(row: tk.Widget, theme: Mapping[str, str], active: bool) -> None:
    """Colour *row* as the picked one, or back to how it was built."""
    if active:
        row.configure(bg=theme["accent_soft"], fg=theme["fg_primary"])
    else:
        row.configure(bg=theme["bg_surface"], fg=getattr(row, "_bw_menu_base_fg", theme["fg_primary"]))


def recolor_rows(body: tk.Widget, theme: Mapping[str, str]) -> None:
    """Colour the rows and separators of an open popup for *theme*."""
    body.configure(bg=theme["bg_surface"])
    for child in body.winfo_children():
        if getattr(child, "_bw_menu_separator", False):
            child.configure(bg=theme["border"])
        elif getattr(child, "_bw_menu_row", False):
            highlight_row(child, theme, False)
