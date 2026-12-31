"""Row colours of a Treeview: token names in, readable text, and they follow a theme switch."""

from __future__ import annotations

import pytest

from bw_gui.runtime import widgets
from bw_gui.theming import THEME_ORDER, configure_ttk_theme, theme_tree_tags
from bw_gui.theming._color_math import contrast_ratio
from bw_gui.theming._theme_listeners import _entries
from bw_gui.theming._theme_manager import get_theme

_TAGS = {"new": "info_soft", "gone": "danger_soft"}


@pytest.fixture
def tree(_shared_tk_root):
    configure_ttk_theme(_shared_tk_root, "mono_day")
    tree = widgets.Treeview(_shared_tk_root, columns=["a"], show="headings")
    yield tree
    if tree.winfo_exists():
        tree.destroy()
    configure_ttk_theme(_shared_tk_root, "mono_day")


def test_rows_follow_every_theme_and_stay_readable(tree, _shared_tk_root):
    theme_tree_tags(tree, _TAGS)
    for theme_key in THEME_ORDER:
        configure_ttk_theme(_shared_tk_root, theme_key)
        for tag, token in _TAGS.items():
            background, foreground = (str(tree.tag_configure(tag, option)) for option in ("background", "foreground"))
            assert background == get_theme()[token], (theme_key, tag)
            assert contrast_ratio(background, foreground) >= 4.5, (theme_key, tag)


def test_the_colours_differ_from_a_plain_row_in_every_theme(tree, _shared_tk_root):
    for theme_key in THEME_ORDER:
        configure_ttk_theme(_shared_tk_root, theme_key)
        theme = get_theme()
        assert len({theme["bg_surface"], theme["info_soft"], theme["danger_soft"]}) == 3, theme_key


def test_an_unknown_token_is_refused_and_a_destroyed_list_ends_its_listener(tree, _shared_tk_root):
    with pytest.raises(ValueError, match="no_such"):
        theme_tree_tags(tree, {"new": "no_such"})
    before = len(_entries)
    theme_tree_tags(tree, _TAGS)
    assert len(_entries) == before + 1
    tree.destroy()
    assert len(_entries) == before
    configure_ttk_theme(_shared_tk_root, "mono_night")  # no call into a list that is gone
