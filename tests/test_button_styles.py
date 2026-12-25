"""Tests for the button family (``theming/_button_styles.py``).

One family for every program: a compact, neutral ``TButton``; ``Action.Tinted`` as the
opt-in tint; intent colours that look disabled when disabled; a dialog size step that
only changes the padding; and ``configure_tinted_button_style`` for a program's own
domain colours, built on ``tinted_color``.
"""

from __future__ import annotations

import pytest

from bw_gui.runtime import widgets
from bw_gui.testing.tk_root import create_tk_root
from bw_gui.theming import configure_tinted_button_style, configure_ttk_theme, tinted_color
from bw_gui.theming._button_styles import COMPACT_BUTTON_PADDING, DIALOG_BUTTON_PADDING
from bw_gui.theming._color_math import _mix
from bw_gui.theming._theme_manager import get_theme

INTENTS = ("Action.Tinted.TButton", "Action.Primary.TButton", "Action.Warn.TButton", "Action.Danger.TButton",
           "Action.Success.TButton")
THEME = "mono_night"


@pytest.fixture
def style():
    root = create_tk_root()
    root.withdraw()
    configure_ttk_theme(root, THEME)
    yield widgets.Style(root)
    root.destroy()


def _padding(style, name: str) -> tuple[int, ...]:
    return tuple(int(value) for value in str(style.lookup(name, "padding")).split())


def test_default_button_is_compact_and_neutral(style):
    theme = get_theme(THEME)
    assert str(style.lookup("TButton", "background")) == theme["secondary_soft"]
    assert str(style.lookup("TButton", "background", ["active"])) == theme["accent_soft"]
    assert _padding(style, "TButton") == COMPACT_BUTTON_PADDING


def test_tinted_is_the_opt_in_tint(style):
    theme = get_theme(THEME)
    assert str(style.lookup("Action.Tinted.TButton", "background")) == theme["accent_soft"]
    assert str(style.lookup("Action.Tinted.TButton", "foreground")) == theme["accent"]
    assert _padding(style, "Action.Tinted.TButton") == COMPACT_BUTTON_PADDING


@pytest.mark.parametrize("name", INTENTS)
def test_a_disabled_intent_button_looks_disabled(style, name):
    """ttk does not fall back to TButton's map for an option the intent maps itself."""
    theme = get_theme(THEME)
    assert str(style.lookup(name, "background", ["disabled"])) == theme["bg_panel"]
    assert str(style.lookup(name, "foreground", ["disabled"])) == theme["fg_muted"]


@pytest.mark.parametrize("name", ("TButton", *INTENTS))
def test_dialog_step_changes_only_the_padding(style, name):
    dialog = f"Dialog.{name}"
    assert _padding(style, dialog) == DIALOG_BUTTON_PADDING
    for option in ("background", "foreground"):
        for state in ([], ["active"], ["disabled"]):
            assert str(style.lookup(dialog, option, state)) == str(style.lookup(name, option, state))


def test_tinted_button_style_default_keeps_the_earlier_colour(style):
    configure_tinted_button_style(style.master, "Lesson.Demo.TButton", mix_color="#3E7A5D", theme_key=THEME)
    theme = get_theme(THEME)
    assert str(style.lookup("Lesson.Demo.TButton", "background")) == _mix(theme["bg_surface"], "#3E7A5D", 0.15)
    assert _padding(style, "Lesson.Demo.TButton") == COMPACT_BUTTON_PADDING  # from TButton, not its own


def test_tinted_button_style_takes_base_token_and_foreground(style):
    configure_tinted_button_style(style.master, "Lesson.View.TButton", mix_color="accent", degree=0.3,
                                  base_token="panel_strong", foreground="accent_hover", theme_key=THEME)
    theme = get_theme(THEME)
    expected = tinted_color("accent", degree=0.3, base_token="panel_strong", theme_key=THEME)
    assert str(style.lookup("Lesson.View.TButton", "background")) == expected
    assert str(style.lookup("Lesson.View.TButton", "foreground")) == theme["accent_hover"]
    assert str(style.lookup("Lesson.View.TButton", "background", ["disabled"])) == theme["bg_panel"]


def test_tinted_button_style_rejects_an_unknown_token(style):
    with pytest.raises(ValueError):
        configure_tinted_button_style(style.master, "Lesson.Bad.TButton", mix_color="no_such_token", theme_key=THEME)
