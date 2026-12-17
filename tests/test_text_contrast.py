"""Text on coloured backgrounds stays readable in every theme and intensity.

Regression: at intensity "dezent"/"mittel" the selection and accent backgrounds were
muted towards the panel while their text stayed white (down to 2.2:1). The text now
flips to the theme's own dark/light ink wherever its own colour misses 4.5:1, and a
mid-tone background, where no ink reaches 4.5:1, is shifted just far enough.
"""

from __future__ import annotations

import pytest

from bw_gui.theming._color_math import (
    TEXT_CONTRAST,
    contrast_text_color,
    readable_background,
    readable_text_color,
)
from bw_gui.theming._theme_data import TEXT_ON_BACKGROUND, THEME_TOKEN_ALIASES
from bw_gui.theming._theme_manager import (
    DEFAULT_THEME_INTENSITY,
    THEME_INTENSITY_LEVELS,
    THEME_ORDER,
    contrast_ratio,
    get_theme,
    set_theme_intensity,
)
from bw_gui.theming._toggle_assets import count_text_color, role_colors

INKS = ("#111827", "#F2F3F5", "#FFFFFF")  # mono_day: fg_primary, bg_main, bg_surface


@pytest.fixture
def each_intensity():
    """Yield all intensity levels and restore the default afterwards."""
    yield THEME_INTENSITY_LEVELS
    set_theme_intensity(DEFAULT_THEME_INTENSITY)


def test_contrast_text_color_picks_the_better_of_dark_and_white() -> None:
    for bg in ("#000000", "#647CB2", "#839CE4", "#2563EB", "#FFFFFF"):
        chosen = contrast_text_color(bg)
        assert contrast_ratio(bg, chosen) == max(contrast_ratio(bg, "#111111"), contrast_ratio(bg, "#FFFFFF"))


def test_readable_text_color_keeps_passing_theme_text() -> None:
    assert readable_text_color("#1C2230", "#F8FAFC", INKS) == "#F8FAFC"


def test_readable_text_color_inverts_failing_text() -> None:
    # The reported case: white on the muted mono_day selection ("dezent").
    assert readable_text_color("#839CE4", "#FFFFFF", INKS) == "#111827"


def test_readable_background_leaves_passing_backgrounds_alone() -> None:
    assert readable_background("#839CE4", ("#FFFFFF",), INKS, "#111827") == "#839CE4"


def test_readable_background_shifts_a_mid_tone_until_text_passes() -> None:
    mid_tone = "#647CB2"  # no ink reaches 4.5:1 here
    assert max(contrast_ratio(mid_tone, ink) for ink in INKS) < TEXT_CONTRAST
    shifted = readable_background(mid_tone, ("#FFFFFF",), INKS, "#111827")
    assert shifted != mid_tone
    assert contrast_ratio(shifted, readable_text_color(shifted, "#FFFFFF", INKS)) >= TEXT_CONTRAST


def test_every_text_pair_is_readable_in_every_theme_and_intensity(each_intensity) -> None:
    failures = []
    for level in each_intensity:
        set_theme_intensity(level)
        for key in THEME_ORDER:
            theme = get_theme(key)
            for text_key, bg_key in TEXT_ON_BACKGROUND.items():
                if contrast_ratio(theme[bg_key], theme[text_key]) < TEXT_CONTRAST:
                    failures.append((level, key, text_key, theme[bg_key], theme[text_key]))
    assert failures == []


def test_countbox_number_is_readable_in_every_theme_and_intensity(each_intensity) -> None:
    failures = []
    for level in each_intensity:
        set_theme_intensity(level)
        for key in THEME_ORDER:
            theme = get_theme(key)
            for overlay in ("rest", "hover"):
                fill = role_colors(theme, "countbox", f"on-{overlay}").fill
                number = count_text_color(theme, overlay)
                if contrast_ratio(fill, number) < TEXT_CONTRAST:
                    failures.append((level, key, overlay, fill, number))
    assert failures == []


def test_aliases_follow_their_source_at_every_intensity(each_intensity) -> None:
    for level in each_intensity:
        set_theme_intensity(level)
        for key in THEME_ORDER:
            theme = get_theme(key)
            for alias_key, canonical_key in THEME_TOKEN_ALIASES.items():
                assert theme[alias_key] == theme[canonical_key], (level, key, alias_key)
