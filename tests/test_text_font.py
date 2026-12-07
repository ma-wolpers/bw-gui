"""Shared font of classic ``Text`` widgets (``theming._text_font``).

Uses the session's shared Tk root; every test restores the default font and the
light theme so later tests see the usual state.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

import pytest

from bw_gui.theming import (
    DEFAULT_TEXT_FONT_FAMILY,
    DEFAULT_TEXT_FONT_SIZE,
    MAX_TEXT_FONT_SIZE,
    MIN_TEXT_FONT_SIZE,
    TEXT_FONT_CHOICES,
    TEXT_FONT_ITALIC_NAME,
    TEXT_FONT_NAME,
    configure_ttk_theme,
    normalize_text_font_choice,
    set_text_font,
    text_font_char_width,
)
from bw_gui.theming._text_font import ensure_text_font

_DARK, _LIGHT = "mono_night", "mono_day"


@pytest.fixture
def root(_shared_tk_root):
    created: list[tk.Misc] = []

    def make(**options) -> tk.Text:
        widget = tk.Text(_shared_tk_root, **options)
        created.append(widget)
        return widget

    configure_ttk_theme(_shared_tk_root, _LIGHT)
    _shared_tk_root.make_text = make
    yield _shared_tk_root
    for widget in created:
        widget.destroy()
    set_text_font(_shared_tk_root, DEFAULT_TEXT_FONT_FAMILY, DEFAULT_TEXT_FONT_SIZE)
    configure_ttk_theme(_shared_tk_root, _LIGHT)


def _installed(root, family: str) -> bool:
    return family.lower() in {name.lower() for name in tkfont.families(root)}


def _actual(root) -> tuple[str, int]:
    font = tkfont.Font(root=root, name=TEXT_FONT_NAME, exists=True)
    return str(font.cget("family")), int(font.cget("size"))


def test_default_family_is_in_the_choices():
    assert DEFAULT_TEXT_FONT_FAMILY in TEXT_FONT_CHOICES
    assert MIN_TEXT_FONT_SIZE <= DEFAULT_TEXT_FONT_SIZE <= MAX_TEXT_FONT_SIZE


def test_new_text_uses_the_shared_font_not_tk_fixed(root):
    assert str(root.make_text().cget("font")) == TEXT_FONT_NAME


def test_explicit_font_stays_across_theme_switch(root):
    text = root.make_text(font=("Arial", 12))
    configure_ttk_theme(root, _DARK)
    assert str(text.cget("font")) != TEXT_FONT_NAME


def test_text_on_tk_default_is_moved_to_shared_font(root):
    text = root.make_text(font="TkFixedFont")  # same as a Text created before any theme
    configure_ttk_theme(root, _DARK)
    assert str(text.cget("font")) == TEXT_FONT_NAME


def test_set_text_font_changes_existing_fields_live(root):
    text = root.make_text()
    family = next(name for name in TEXT_FONT_CHOICES if _installed(root, name) and name != DEFAULT_TEXT_FONT_FAMILY)
    applied = set_text_font(root, family, 14)
    assert str(text.cget("font")) == TEXT_FONT_NAME  # widget unchanged, the named font changed
    assert _actual(root) == applied == (_actual(root)[0], 14)
    assert applied[0].lower() == family.lower()


def test_theme_switch_keeps_the_chosen_font(root):
    applied = set_text_font(root, "Courier New", 12)
    configure_ttk_theme(root, _DARK)
    ensure_text_font(root)
    assert _actual(root) == applied


def test_unknown_family_falls_back(root):
    family, _size = set_text_font(root, "No Such Font 123", 10)
    expected = DEFAULT_TEXT_FONT_FAMILY if _installed(root, DEFAULT_TEXT_FONT_FAMILY) else None
    if expected:
        assert family.lower() == expected.lower()
    assert family.lower() != "no such font 123"


@pytest.mark.parametrize(("raw", "expected"), [(3, MIN_TEXT_FONT_SIZE), (99, MAX_TEXT_FONT_SIZE), ("x", DEFAULT_TEXT_FONT_SIZE), ("11.6", 12)])
def test_size_is_clamped(root, raw, expected):
    assert set_text_font(root, DEFAULT_TEXT_FONT_FAMILY, raw)[1] == expected


def test_italic_twin_follows_family_and_size(root):
    family, size = set_text_font(root, "Courier New", 13)
    italic = tkfont.Font(root=root, name=TEXT_FONT_ITALIC_NAME, exists=True)
    assert (str(italic.cget("family")), int(italic.cget("size")), italic.cget("slant")) == (family, size, "italic")


def test_char_width_grows_with_the_size(root):
    set_text_font(root, DEFAULT_TEXT_FONT_FAMILY, MIN_TEXT_FONT_SIZE)
    small = text_font_char_width(root)
    set_text_font(root, DEFAULT_TEXT_FONT_FAMILY, MAX_TEXT_FONT_SIZE)
    assert text_font_char_width(root) > small >= 1


@pytest.mark.parametrize(
    ("family", "size", "expected"),
    [
        (None, None, (DEFAULT_TEXT_FONT_FAMILY, DEFAULT_TEXT_FONT_SIZE)),
        ("segoe ui", 12, ("Segoe UI", 12)),
        ("Wingdings", "x", (DEFAULT_TEXT_FONT_FAMILY, DEFAULT_TEXT_FONT_SIZE)),
        (42, 99, (DEFAULT_TEXT_FONT_FAMILY, MAX_TEXT_FONT_SIZE)),
    ],
)
def test_normalize_choice_without_tk(family, size, expected):
    assert normalize_text_font_choice(family, size) == expected
