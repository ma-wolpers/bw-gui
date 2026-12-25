"""Button style catalog of every bw-gui theme (private).

One family, decided 2026-12-25 for all programs:

- ``TButton`` — the default: compact and neutral, so rows of buttons do not stand out.
- ``Action.Tinted.TButton`` — opt-in tint for buttons that open something or lead
  somewhere ("Klausur öffnen", "Ordner öffnen").
- ``Action.Primary/Warn/Danger/Success.TButton`` — emphasis and warning colours.
- ``Dialog.TButton`` and ``Dialog.Action.<Intent>.TButton`` — the closing buttons of a
  dialog (OK, Abbrechen, Speichern): only a larger padding. Colours and states come from
  the intent style through ttk's style chain (``Dialog.Action.Primary.TButton`` falls
  back to ``Action.Primary.TButton``, then ``TButton``).
- ``SelectedTile.TButton`` — the selected one of several image buttons.
- :func:`configure_tinted_button_style` — a program's own domain button (a colour that
  carries meaning, e.g. a lesson type), built on :func:`tinted_color`.

Every intent's state map lists ``disabled`` itself: ttk does not fall back to the
parent style's map for an option the child maps, so without it a disabled
``Action.Primary`` button kept its full accent colour (checked with a probe).

Split out of ``_ttk_theme`` (file-size rule); ``_ttk_theme._configure_styles`` calls
:func:`configure_button_styles` as part of the style phase.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Mapping
from tkinter import ttk

from ._color_math import _mix, contrast_text_color
from ._theme_manager import _resolve_color, get_theme, tinted_color

DIALOG_BUTTON_PADDING = (12, 5)
"""Padding of the dialog size step (``Dialog.*``); every other button is compact (4, 2)."""

COMPACT_BUTTON_PADDING = (4, 2)
"""Padding of ``TButton``; every other button style inherits it through the style chain."""


def _intent_colours(theme: Mapping[str, str]) -> dict[str, tuple[str, str, str]]:
    """``{style name: (background, foreground, hover/pressed background)}`` per intent.

    Args:
        theme: Resolved theme dict.

    Returns:
        One entry per intent style of the family (``Action.Tinted`` included).
    """
    tinted_hover = _mix(theme["accent_soft"], theme["accent"], 0.12)
    return {
        "Action.Tinted.TButton": (theme["accent_soft"], theme["accent"], tinted_hover),
        "Action.Primary.TButton": (theme["accent"], theme["fg_on_accent"], theme["accent_hover"]),
        "Action.Warn.TButton": (theme["warning"], theme["fg_on_warning"], theme["warning_hover"]),
        "Action.Danger.TButton": (theme["danger"], theme["fg_on_danger"], theme["danger_hover"]),
        "Action.Success.TButton": (theme["success"], theme["fg_on_success"], theme["success_hover"]),
    }


def configure_button_styles(style: ttk.Style, theme: Mapping[str, str]) -> None:
    """Register the button family (see module docstring) for *theme*.

    Args:
        style: The ``ttk.Style`` of the target interpreter (``clam`` in use).
        theme: Resolved theme dict.
    """
    border = theme["border"]
    disabled_bg, disabled_fg = theme["bg_panel"], theme["fg_muted"]
    style.configure(
        "TButton",
        background=theme["secondary_soft"],
        foreground=theme["fg_primary"],
        bordercolor=border,
        lightcolor=border,
        darkcolor=border,
        focuscolor=theme["focus_ring"],
        padding=COMPACT_BUTTON_PADDING,
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("disabled", disabled_bg), ("active", theme["accent_soft"]), ("pressed", theme["accent_soft"])],
        foreground=[("disabled", disabled_fg)],
    )
    intents = _intent_colours(theme)
    for name, (background, foreground, hover) in intents.items():
        style.configure(name, background=background, foreground=foreground)
        style.map(
            name,
            background=[("disabled", disabled_bg), ("active", hover), ("pressed", hover)],
            foreground=[("disabled", disabled_fg), ("active", foreground), ("pressed", foreground)],
        )
    for name in ("TButton", *intents):
        style.configure(f"Dialog.{name}", padding=DIALOG_BUTTON_PADDING)
    _configure_selected_tile(style, theme)
    _configure_retired_names(style, theme)


def _configure_selected_tile(style: ttk.Style, theme: Mapping[str, str]) -> None:
    """``SelectedTile.TButton``: selected image button whose icon carries its own colour.

    A full accent fill would swallow the icon, so the selection is a soft tint plus a
    2 px accent frame (clam border: bordercolor outside, light/darkcolor inside).
    """
    style.configure(
        "SelectedTile.TButton",
        background=theme["accent_soft"],
        foreground=theme["fg_primary"],
        bordercolor=theme["accent"],
        lightcolor=theme["accent"],
        darkcolor=theme["accent"],
    )
    selected_hover = _mix(theme["accent_soft"], theme["accent"], 0.12)
    style.map(
        "SelectedTile.TButton",
        background=[("active", selected_hover), ("pressed", selected_hover)],
        bordercolor=[("active", theme["accent_hover"]), ("pressed", theme["accent_hover"])],
        lightcolor=[("active", theme["accent_hover"]), ("pressed", theme["accent_hover"])],
        darkcolor=[("active", theme["accent_hover"]), ("pressed", theme["accent_hover"])],
    )


def _configure_retired_names(style: ttk.Style, theme: Mapping[str, str]) -> None:
    """Old names, kept until every program uses the family above.

    BAUSTELLE(knopf-familie): ``PrimaryAction`` → ``Action.Primary`` or
    ``Dialog.Action.Primary``, ``SecondaryAction``/``UtilityAction``/``Action.Secondary``
    → ``TButton`` or ``Dialog.TButton``, ``NavAction`` → ``Action.Tinted``. Removed once no
    program uses them (bw-gui CHANGELOG, "Buttons: one family").
    """
    border = theme["border"]
    style.configure(
        "PrimaryAction.TButton",
        background=theme["accent"],
        foreground=theme["fg_on_accent"],
        bordercolor=theme["accent_hover"],
        lightcolor=theme["accent_hover"],
        darkcolor=theme["accent_hover"],
        padding=(12, 5),
    )
    style.map(
        "PrimaryAction.TButton",
        background=[("active", theme["accent_hover"]), ("pressed", theme["accent_hover"])],
        foreground=[("disabled", theme["fg_muted"])],
    )
    for name in ("SecondaryAction.TButton", "Action.Secondary.TButton", "UtilityAction.TButton"):
        style.configure(name, background=theme["secondary_soft"], foreground=theme["fg_primary"])
        style.map(name, background=[("active", theme["accent_soft"]), ("pressed", theme["accent_soft"])])
    style.configure("UtilityAction.TButton", bordercolor=border, lightcolor=border, darkcolor=border, padding=(8, 4))
    style.configure(
        "NavAction.TButton",
        background=theme["accent_soft"],
        foreground=theme["accent"],
        bordercolor=border,
        lightcolor=border,
        darkcolor=border,
        padding=(8, 4),
    )
    nav_hover = _mix(theme["accent_soft"], theme["accent"], 0.12)
    style.map(
        "NavAction.TButton",
        background=[("active", nav_hover), ("pressed", nav_hover)],
        foreground=[("active", theme["accent"]), ("pressed", theme["accent"])],
    )


def configure_tinted_button_style(
    root: tk.Misc,
    style_name: str,
    *,
    mix_color: str,
    degree: float = 0.15,
    base_token: str = "bg_surface",
    foreground: str | None = None,
    theme_key: str | None = None,
) -> None:
    """Register a program's own button style with a tint that carries meaning.

    For domain buttons whose colour means something, e.g. lesson-type buttons in a
    schedule app (regular, test, observation, cancelled). Not for emphasis in general:
    that is ``Action.Primary``/``Action.Tinted`` (``THEME_CONTRACT.md``, "Style ownership":
    the style name must be the program's own).

    The colours come from :func:`tinted_color` (one tint calculation for all of bw-gui)::

        bg = tinted_color(mix_color, degree=degree, base_token=base_token)

    Hover and pressed step *degree* up by +0.12 and +0.25 (capped at 1). Padding, relief
    and border width come from ``TButton`` through the style chain, so the button is as
    compact as every other one. Call it inside the program's theme hook after
    ``configure_ttk_theme`` so the colours follow every theme switch.

    Args:
        root: Any Tk widget (used to retrieve the ttk.Style instance).
        style_name: The program's own style name, e.g. ``"Action.Lesson.TButton"``.
        mix_color: Tint as ``"#RRGGBB"`` or a theme token name (``"accent"``).
        degree: Blend ratio in [0, 1]; 0.15 is very subtle, 0.70 strong.
        base_token: Theme token blended with *mix_color* (``tinted_color``'s *base_token*;
            the default keeps the earlier ``bg_surface`` base).
        foreground: Text colour at rest (``"#RRGGBB"`` or token), e.g. the hue itself on a
            soft tint; ``None`` picks the contrast colour. Hover and pressed always use the
            contrast colour of the hover background.
        theme_key: Active theme; falls back to the current theme if None or unknown.

    Raises:
        ValueError: *mix_color*, *base_token* or *foreground* is neither a hex literal
            nor a token of the theme (from ``tinted_color``).
    """
    theme = get_theme(theme_key)

    def tint(step: float) -> str:
        return tinted_color(mix_color, degree=min(1.0, degree + step), base_token=base_token, theme_key=theme_key)

    bg, hover_bg, pressed_bg = tint(0.0), tint(0.12), tint(0.25)
    fg = _resolve_color(theme, foreground) if foreground else contrast_text_color(bg)
    hover_fg = contrast_text_color(hover_bg)
    style = ttk.Style(root)
    style.configure(
        style_name,
        background=bg,
        foreground=fg,
        bordercolor=theme["border"],
        lightcolor=bg,
        darkcolor=bg,
        focuscolor=theme["focus_ring"],
    )
    style.map(
        style_name,
        background=[("disabled", theme["bg_panel"]), ("active", hover_bg), ("pressed", pressed_bg)],
        foreground=[("disabled", theme["fg_muted"]), ("active", hover_fg), ("pressed", hover_fg)],
    )
