"""Row colours of a ``ttk.Treeview`` that carry meaning (``docs/THEME_CONTRACT.md``, "Rows of a list").

A Treeview colours rows through tags, and a tag holds a fixed colour: set once, it
would keep the colours of the old theme after a switch. :func:`theme_tree_tags` takes
token names instead, sets the tags and sets them again after every theme switch.
"""

from __future__ import annotations

import weakref
from collections.abc import Mapping
from tkinter import ttk

from ._color_math import readable_text_color
from ._theme_listeners import register_theme_listener
from ._theme_manager import get_theme, text_inks

__all__ = ["theme_tree_tags"]


def theme_tree_tags(tree: ttk.Treeview, background_tokens: Mapping[str, str]) -> None:
    """Colour the rows of ``tree`` that carry a tag, now and after every theme switch.

    Call it once, after creating the tree. The text keeps ``fg_primary`` or, where that
    is not readable on the background, takes another ink of the theme. A selected row
    looks like any other selected row. Rows without a tag stay as they are::

        theme_tree_tags(tree, {"new": "info_soft", "gone": "danger_soft"})
        tree.insert("", "end", values=..., tags=("new",))

    Colour must not be the only sign: say the same in the row's text too.

    Args:
        tree: The list; its life ends the listener.
        background_tokens: ``{tag: contract token}``, softest tokens (``…_soft``) for whole rows.

    Raises:
        ValueError: a token the theme does not have.
    """
    unknown = sorted(set(background_tokens.values()) - set(get_theme()))
    if unknown:
        raise ValueError(f"theme_tree_tags: unknown token(s) {', '.join(unknown)}")
    tokens = dict(background_tokens)
    tree_ref = weakref.ref(tree)

    def _apply(_change: object = None) -> None:
        """Set every tag from the active theme."""
        live = tree_ref()
        if live is None:
            return
        theme = get_theme()
        for tag, token in tokens.items():
            background = theme[token]
            live.tag_configure(tag, background=background, foreground=readable_text_color(background, theme["fg_primary"], text_inks(theme)))

    _apply()
    register_theme_listener(_apply, owner=tree)
