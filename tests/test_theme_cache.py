"""The resolved-theme cache in ``get_theme``: same answer as computing it, never a shared dict."""

from __future__ import annotations

import pytest

from bw_gui.theming import DEFAULT_THEME_INTENSITY, THEME_INTENSITY_LEVELS, set_theme_intensity
from bw_gui.theming import _theme_manager as manager


@pytest.fixture(autouse=True)
def _default_intensity():
    set_theme_intensity(DEFAULT_THEME_INTENSITY)
    yield
    set_theme_intensity(DEFAULT_THEME_INTENSITY)


def _computed(theme_key: str) -> dict[str, str]:
    """The theme as ``get_theme`` resolved it before the cache existed."""
    base = manager._ensure_semantic_defaults(manager.THEMES[manager.normalize_theme_key(theme_key)])
    return manager._ensure_text_contrast(manager._apply_intensity(base))


@pytest.mark.parametrize("level", THEME_INTENSITY_LEVELS)
def test_every_theme_and_intensity_resolves_as_without_cache(level):
    set_theme_intensity(level)
    for theme_key in manager.THEMES:
        assert manager.get_theme(theme_key) == _computed(theme_key)
        assert manager.get_theme(theme_key) == _computed(theme_key)  # second call: from the cache


def test_each_call_gets_its_own_copy():
    first = manager.get_theme("mono_day")
    first["bg_main"] = "#123456"
    assert manager.get_theme("mono_day")["bg_main"] != "#123456"
    assert manager.get_theme("mono_day") is not manager.get_theme("mono_day")


def test_a_new_intensity_is_seen_at_once():
    strong = manager.get_theme("mono_day")
    set_theme_intensity("dezent")
    muted = manager.get_theme("mono_day")
    assert muted == _computed("mono_day")
    assert muted != strong


def test_registering_a_theme_again_is_seen_at_once():
    key = "test_cache_brand"
    try:
        manager.register_theme(key, {**manager.THEMES["mono_day"], "accent": "#aa0000"}, append_order=False)
        assert manager.get_theme(key)["accent"] == _computed(key)["accent"]
        manager.register_theme(key, {**manager.THEMES["mono_day"], "accent": "#0000aa"}, append_order=False)
        assert manager.get_theme(key) == _computed(key)
        assert manager.get_theme(key)["accent"] != "#aa0000"
    finally:
        manager.THEMES.pop(key, None)
        manager._resolved_themes.clear()
