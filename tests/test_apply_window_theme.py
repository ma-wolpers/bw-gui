"""``apply_window_theme`` themes background and title bar together (one place for both).

Before 2026-12-25 it set only the background; ``BwBaseWindow`` and ``ModuleHost`` added
the title bar themselves and Blattwerk and namenfit kept their own copies, while
dialogs that used it (bw-gui's settings dialog, Kursplaner's popups) kept a light
title bar in dark themes.
"""

from __future__ import annotations

import pytest

from bw_gui.runtime import platform, ui
from bw_gui.theming import apply_window_theme
from bw_gui.theming._theme_manager import get_theme


@pytest.mark.parametrize(("theme_key", "dark"), [("mono_day", False), ("mono_night", True)])
def test_background_and_title_bar(_shared_tk_root, monkeypatch, theme_key, dark):
    calls = []
    monkeypatch.setattr(platform, "apply_window_chrome_theme", lambda window, prefer_dark: calls.append(
        (window, prefer_dark)))
    top = ui.Toplevel(_shared_tk_root)
    top.geometry("+3000+3000")
    try:
        apply_window_theme(top, theme_key)
        assert str(top.cget("bg")).lower() == get_theme(theme_key)["bg_main"].lower()
        assert calls == [(top, dark)]
    finally:
        top.destroy()
