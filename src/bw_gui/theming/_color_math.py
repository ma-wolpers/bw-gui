"""Color math for the theme system (private, pure functions, no state).

Split out of ``_theme_manager`` (file-size rule). ``_theme_manager`` re-exports every
name here, so ``from ._theme_manager import _mix`` etc. keep working.
"""

from __future__ import annotations

from collections.abc import Callable


# ── Private color helpers ────────────────────────────────────────────────────

def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Parse a ``"#RRGGBB"`` string into an (R, G, B) int tuple.

    Strips leading ``#`` and whitespace.  Returns ``(0, 0, 0)`` for any input
    that is not exactly 6 hex digits after stripping.
    """
    text = color.strip().lstrip("#")
    if len(text) != 6:
        return (0, 0, 0)
    return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))


def _mix(color_a: str, color_b: str, ratio: float) -> str:
    """Linearly interpolate between two ``"#RRGGBB"`` hex colors.

    ``ratio=0.0`` returns *color_a* unchanged; ``ratio=1.0`` returns *color_b*.
    Values outside [0, 1] are clamped.  Returns a ``"#RRGGBB"`` string.
    """
    ax, ay, az = _hex_to_rgb(color_a)
    bx, by, bz = _hex_to_rgb(color_b)
    w = max(0.0, min(1.0, ratio))
    return (
        f"#{round(ax + (bx - ax) * w):02X}"
        f"{round(ay + (by - ay) * w):02X}"
        f"{round(az + (bz - az) * w):02X}"
    )


def _is_dark(color: str) -> bool:
    """Return True if *color* is perceptually dark using a fast luminance check.

    Uses weighted-average luminance (the W3C fast approximation) against a
    threshold of 0.45.  Not the full WCAG linearized calculation — use
    ``relative_luminance()`` when WCAG contrast ratios matter.
    """
    r, g, b = _hex_to_rgb(color)
    luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    return luminance < 0.45


# ── Public color utilities ───────────────────────────────────────────────────

def mix_hex(base: str, target: str, ratio: float) -> str:
    """Mix two ``"#RRGGBB"`` hex colors and return the result.

    Thin public alias for the internal ``_mix()`` helper.

    Args:
        base:   Starting color (``ratio=0`` returns this unchanged).
        target: Ending color (``ratio=1`` returns this unchanged).
        ratio:  Blend weight in [0, 1]; values outside that range are clamped.

    Returns:
        A ``"#RRGGBB"`` hex string for the blended color.

    Example — tint ``bg_surface`` with ``accent`` at 20%::

        tinted = mix_hex(theme["bg_surface"], theme["accent"], 0.20)
    """
    return _mix(base, target, ratio)


def relative_luminance(hex_color: str) -> float:
    """Compute the WCAG 2.1 relative luminance of a ``"#RRGGBB"`` hex color.

    Returns a value in [0.0, 1.0], where 0.0 is absolute black and 1.0 is
    absolute white.  Uses the full IEC 61966-2-1 sRGB linearization rather
    than the fast approximation used by ``_is_dark()``.

    Returns 0.0 for any unparseable input rather than raising.
    """
    color = hex_color.strip().lstrip("#")
    if len(color) != 6:
        return 0.0
    try:
        r = int(color[0:2], 16) / 255.0
        g = int(color[2:4], 16) / 255.0
        b = int(color[4:6], 16) / 255.0
    except ValueError:
        return 0.0

    def _srgb(c: float) -> float:
        """Linearise a single sRGB channel component to linear light."""
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _srgb(r) + 0.7152 * _srgb(g) + 0.0722 * _srgb(b)


TEXT_CONTRAST = 4.5  # WCAG 1.4.3 (AA) minimum contrast for normal-size text


def contrast_ratio(color_a: str, color_b: str) -> float:
    """WCAG 2.1 contrast ratio between two ``#rrggbb`` colours (1.0 .. 21.0).

    Order-independent: the lighter colour is always the numerator.
    """
    high, low = sorted((relative_luminance(color_a), relative_luminance(color_b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def contrast_text_color(bg_hex: str) -> str:
    """Return the highest-contrast text color (dark or white) for a given background.

    Compares the real WCAG contrast of ``"#111111"`` and ``"#FFFFFF"`` on *bg_hex*
    and returns the better one (ties go to dark).  The crossover lies near relative
    luminance 0.19, so mid-tone backgrounds get dark text whenever that reads better
    than white (a fixed luminance threshold of 0.38 used to pick white there).

    Useful when computing foreground color for a dynamically-generated button
    background, e.g. inside ``configure_tinted_button_style()``.
    """
    dark, light = "#111111", "#FFFFFF"
    return dark if contrast_ratio(bg_hex, dark) >= contrast_ratio(bg_hex, light) else light


def shift_until(color: str, toward: str, accept: Callable[[str], bool]) -> str:
    """Mix *color* towards *toward* in 5 % steps until *accept* holds; return that colour.

    Step 0 is *color* itself, so a colour that already passes comes back unchanged
    (the default intensity keeps the palette exactly).  If no step passes, *toward*
    is returned.  Shared by every contrast guard of the theme system: the toggle
    guard (3:1 against surfaces) and ``readable_background`` (4.5:1 text).

    Args:
        color:  Starting colour.
        toward: High-contrast target to mix towards (usually ``fg_primary``).
        accept: Predicate that decides whether a candidate colour is good enough.
    """
    for step in range(21):
        candidate = _mix(color, toward, step / 20)
        if accept(candidate):
            return candidate
    return toward


def readable_background(bg_hex: str, preferred: tuple[str, ...], inks: tuple[str, ...], toward: str) -> str:
    """Return *bg_hex*, shifted just far enough that every text on it can reach ``TEXT_CONTRAST``.

    Each text keeps its colour or is inverted (``readable_text_color``); that alone
    fails only on a mid-tone background, where no ink reaches 4.5:1.  Then the
    background is shifted towards *toward* (``shift_until``) until every text of
    *preferred* passes.  The caller sets the texts with ``readable_text_color`` on
    the returned background.  Backgrounds that already pass come back unchanged.

    Args:
        bg_hex:    Background colour.
        preferred: Text colours the theme draws on it (all of them, so one shift
                   serves all; e.g. ``button_fg`` and ``fg_on_accent`` on ``accent``).
        inks:      Fallback text colours (``_theme_manager.text_inks``).
        toward:    Direction of the shift; ``fg_primary`` moves it away from the
                   theme's surfaces, so surface contrast only grows.

    Returns:
        The background colour.
    """
    def _passes(candidate: str) -> bool:
        """Whether every text reaches ``TEXT_CONTRAST`` on *candidate* (inverted where needed)."""
        return all(
            contrast_ratio(candidate, readable_text_color(candidate, text, inks)) >= TEXT_CONTRAST
            for text in preferred
        )

    return shift_until(bg_hex, toward, _passes)


def readable_text_color(bg_hex: str, preferred: str, inks: tuple[str, ...]) -> str:
    """Return *preferred* if it is readable on *bg_hex*, else the best of *inks*.

    "Readable" means ``TEXT_CONTRAST`` (4.5:1).  Below that the text is inverted:
    it switches to whichever of *inks* (and *preferred* itself) reaches the highest
    contrast - dark text on a background that turned light, light text on one that
    turned dark.  Themes therefore keep their own text colour wherever it passes.

    Args:
        bg_hex:    Background the text is drawn on.
        preferred: Text colour the theme intends for that background.
        inks:      Fallback text colours, at least one light and one dark (the
                   theme's own, see ``_theme_manager.text_inks``, so the result is
                   always a theme colour).

    Returns:
        A ``"#RRGGBB"`` text colour.
    """
    if contrast_ratio(bg_hex, preferred) >= TEXT_CONTRAST:
        return preferred
    return max((preferred, *inks), key=lambda ink: contrast_ratio(bg_hex, ink))


def is_dark_color(color: str) -> bool:
    """Return True if *color* is perceptually dark.

    Public alias for ``_is_dark()``.  Use this to decide whether to apply a
    dark or light window chrome (title bar) via ``apply_window_chrome_theme()``.
    """
    return _is_dark(color)
