"""Text on coloured backgrounds stays readable in every theme and intensity.

Regression: at intensity "dezent"/"mittel" the selection and accent backgrounds were
muted towards the panel while their text stayed white (down to 2.2:1). The text now
flips to the theme's own dark/light ink wherever the theme's own text colour misses 4.5:1.
"""

from __future__ import annotations

import pytest

from bw_gui.theming._color_math import TEXT_CONTRAST, readable_text_color
from bw_gui.theming._theme_data import TEXT_ON_BACKGROUND
from bw_gui.theming._theme_manager import (
    DEFAULT_THEME_INTENSITY,
    THEME_INTENSITY_LEVELS,
    THEME_ORDER,
    contrast_ratio,
    get_theme,
    set_theme_intensity,
    text_inks,
)
from bw_gui.theming._toggle_assets import count_text_color, role_colors


@pytest.fixture
def each_intensity():
    """Yield all intensity levels and restore the default afterwards."""
    yield THEME_INTENSITY_LEVELS
    set_theme_intensity(DEFAULT_THEME_INTENSITY)


INKS = ("#111827", "#F2F3F5", "#FFFFFF")  # mono_day: fg_primary, bg_main, bg_surface


def _best_possible(theme: dict[str, str], bg: str) -> float:
    """Highest contrast any of the theme's inks reaches on *bg*."""
    return max(contrast_ratio(bg, ink) for ink in text_inks(theme))


def test_readable_text_color_keeps_passing_theme_text() -> None:
    assert readable_text_color("#1C2230", "#F8FAFC", INKS) == "#F8FAFC"


def test_readable_text_color_inverts_failing_text() -> None:
    # The reported case: white on the muted mono_day selection ("dezent").
    assert readable_text_color("#839CE4", "#FFFFFF", INKS) == "#111827"


def test_every_text_pair_is_readable_in_every_theme_and_intensity(each_intensity) -> None:
    failures = []
    for level in each_intensity:
        set_theme_intensity(level)
        for key in THEME_ORDER:
            theme = get_theme(key)
            for text_key, bg_key in TEXT_ON_BACKGROUND.items():
                bg, text = theme[bg_key], theme[text_key]
                if contrast_ratio(bg, text) < min(TEXT_CONTRAST, _best_possible(theme, bg)):
                    failures.append((level, key, text_key, bg, text))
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
                if contrast_ratio(fill, number) < min(TEXT_CONTRAST, _best_possible(theme, fill)):
                    failures.append((level, key, overlay, fill, number))
    assert failures == []
