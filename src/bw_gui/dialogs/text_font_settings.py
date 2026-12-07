"""Ready-made settings fields for the shared text field font (``theming._text_font``).

Every program whose text fields use bw-gui's ``BwTextFont`` also offers the
setting for it. Keys, labels, choices, defaults and limits live only here and in
``theming._text_font``; an app only

1. adds :func:`text_font_settings_fields` to one of its settings sections,
2. stores the two values under :data:`TEXT_FONT_FAMILY_KEY` / :data:`TEXT_FONT_SIZE_KEY`
   in its own settings store -- as raw values, ``None`` meaning "not set", so a
   persistence layer that must not import bw-gui needs no default literals,
3. passes :func:`normalize_text_font_settings` of the stored values as
   ``initial_values`` and calls :func:`apply_text_font_settings` at start, in
   ``on_live_apply`` and after a commit.

Both fields are ``live_apply``: with an ``on_live_apply`` callback the font
changes while the user picks. Cancel keeps the live choice and reports it
through ``on_commit`` (``docs/TOGGLE_CONTRACT.md``), so apps persist the font in
``on_commit``.
"""

from __future__ import annotations

from collections.abc import Mapping

from bw_gui.theming import (
    DEFAULT_TEXT_FONT_FAMILY,
    DEFAULT_TEXT_FONT_SIZE,
    MAX_TEXT_FONT_SIZE,
    MIN_TEXT_FONT_SIZE,
    TEXT_FONT_CHOICES,
    normalize_text_font_choice,
    set_text_font,
)

from ._settings_spec import SettingsFieldSpec

__all__ = [
    "DEFAULT_TEXT_FONT_FAMILY_LABEL",
    "DEFAULT_TEXT_FONT_SIZE_LABEL",
    "TEXT_FONT_FAMILY_KEY",
    "TEXT_FONT_SIZE_KEY",
    "apply_text_font_settings",
    "normalize_text_font_settings",
    "text_font_settings_fields",
]

TEXT_FONT_FAMILY_KEY = "text_font_family"
TEXT_FONT_SIZE_KEY = "text_font_size"
DEFAULT_TEXT_FONT_FAMILY_LABEL = "Schrift der Textfelder"
DEFAULT_TEXT_FONT_SIZE_LABEL = "Schriftgröße der Textfelder (pt)"


def text_font_settings_fields(
    *,
    family_label: str = DEFAULT_TEXT_FONT_FAMILY_LABEL,
    size_label: str = DEFAULT_TEXT_FONT_SIZE_LABEL,
) -> tuple[SettingsFieldSpec, SettingsFieldSpec]:
    """The two settings fields (family choice, size in points) for the text field font.

    Args:
        family_label: Label of the family field; an app may name it after its
            main text field (Blattwerk: "Editor-Schrift").
        size_label: Label of the size field.

    Returns:
        ``(family_field, size_field)``: an enum over ``TEXT_FONT_CHOICES`` and an
        int within ``MIN_TEXT_FONT_SIZE..MAX_TEXT_FONT_SIZE``, both ``live_apply``.
    """
    return (
        SettingsFieldSpec(
            key=TEXT_FONT_FAMILY_KEY,
            label=family_label,
            field_type="enum",
            default=DEFAULT_TEXT_FONT_FAMILY,
            enum_values=TEXT_FONT_CHOICES,
            live_apply=True,
        ),
        SettingsFieldSpec(
            key=TEXT_FONT_SIZE_KEY,
            label=size_label,
            field_type="int",
            default=DEFAULT_TEXT_FONT_SIZE,
            min_value=MIN_TEXT_FONT_SIZE,
            max_value=MAX_TEXT_FONT_SIZE,
            live_apply=True,
        ),
    )


def normalize_text_font_settings(raw: Mapping[str, object] | None) -> dict[str, object]:
    """Turn stored raw values into the two keys with valid values (no Tk needed).

    Args:
        raw: Any mapping holding :data:`TEXT_FONT_FAMILY_KEY` / :data:`TEXT_FONT_SIZE_KEY`
            (other keys are ignored); missing keys, ``None`` and unknown values
            give the defaults. ``None`` for the whole mapping is allowed.

    Returns:
        ``{TEXT_FONT_FAMILY_KEY: family, TEXT_FONT_SIZE_KEY: size}``, ready as
        ``initial_values`` of the settings dialog.
    """
    values = raw or {}
    family, size = normalize_text_font_choice(values.get(TEXT_FONT_FAMILY_KEY), values.get(TEXT_FONT_SIZE_KEY))
    return {TEXT_FONT_FAMILY_KEY: family, TEXT_FONT_SIZE_KEY: size}


def apply_text_font_settings(widget, raw: Mapping[str, object] | None) -> tuple[str, int]:
    """Normalize *raw* and apply it to every field using the shared text font, live.

    Args:
        widget: Any widget of the app's Tk interpreter (usually the root).
        raw: Stored or dialog values, see :func:`normalize_text_font_settings`.

    Returns:
        ``(family, size)`` actually applied (an uninstalled family falls back, see
        ``set_text_font``).
    """
    values = normalize_text_font_settings(raw)
    return set_text_font(widget, str(values[TEXT_FONT_FAMILY_KEY]), values[TEXT_FONT_SIZE_KEY])
