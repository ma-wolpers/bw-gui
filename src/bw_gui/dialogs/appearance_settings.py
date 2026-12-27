"""The one settings section „Darstellung“ of every bw-gui program and hub.

Rules: ``docs/APPEARANCE_SETTINGS_CONTRACT.md``. Keys, labels, choices, defaults,
normalising and applying live only here; an app

1. adds :func:`appearance_settings_section` to its settings dialog (``None`` when
   embedded in a ``ModuleHost``: the host decides everything here),
2. stores the values as raw values in its own store (``None`` = not set),
3. passes ``appearance=`` (its stored values) to ``BwBaseWindow(...)`` so the scaling acts
   before the first style exists, and calls ``BwBaseWindow.apply_appearance_settings`` in
   ``on_live_apply`` and ``on_commit``; the theme field goes through ``apply_theme``,
   the same path as the Ansicht menu.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from bw_gui.theming import (
    DEFAULT_THEME,
    DEFAULT_THEME_INTENSITY,
    THEME_INTENSITY_LEVELS,
    THEME_ORDER,
    get_theme_intensity,
    set_reduce_motion,
    set_theme_intensity,
)
from bw_gui.theming._theme_manager import get_theme

from ._settings_spec import SettingsFieldSpec, SettingsSectionSpec
from .text_font_settings import (
    DEFAULT_TEXT_FONT_FAMILY_LABEL,
    TEXT_FONT_FAMILY_KEY,
    TEXT_FONT_SIZE_KEY,
    apply_text_font_settings,
    normalize_text_font_settings,
    text_font_settings_fields,
)

__all__ = [
    "APPEARANCE_KEYS",
    "APPEARANCE_SECTION_KEY",
    "APPEARANCE_SECTION_LABEL",
    "REDUCE_MOTION_KEY",
    "REMEMBER_WINDOW_GEOMETRY_KEY",
    "THEME_INTENSITY_KEY",
    "THEME_KEY",
    "UI_SCALE_PERCENT_KEY",
    "UI_SCALE_STEPS",
    "appearance_settings_fields",
    "appearance_settings_section",
    "apply_appearance_values",
    "apply_startup_scaling",
    "normalize_appearance_settings",
]

LOG = logging.getLogger(__name__)

APPEARANCE_SECTION_KEY = "appearance"
APPEARANCE_SECTION_LABEL = "Darstellung"
THEME_KEY = "theme"
THEME_INTENSITY_KEY = "theme_intensity"
UI_SCALE_PERCENT_KEY = "ui_scale_percent"
REDUCE_MOTION_KEY = "reduce_motion"
REMEMBER_WINDOW_GEOMETRY_KEY = "remember_window_geometry"
UI_SCALE_STEPS: tuple[int, ...] = (90, 100, 110, 120, 130)
DEFAULT_UI_SCALE_PERCENT = 100
APPEARANCE_KEYS = frozenset({
    THEME_KEY, THEME_INTENSITY_KEY, UI_SCALE_PERCENT_KEY, TEXT_FONT_FAMILY_KEY,
    TEXT_FONT_SIZE_KEY, REDUCE_MOTION_KEY, REMEMBER_WINDOW_GEOMETRY_KEY,
})
"""Every key of the section. Embedded, an app shows none of them and keeps its stored values."""

_BASE_SCALING_VAR = "::bw_gui_base_tk_scaling"
_logged_unknown: set[str] = set()


def _theme_label(key: str) -> str:
    """Display name of the theme *key* (its ``label``, else the key)."""
    data = get_theme(key)
    return str(data.get("label", key)) if isinstance(data, dict) else key


def appearance_settings_fields(
    *,
    default_theme: str = DEFAULT_THEME,
    font_family_label: str = DEFAULT_TEXT_FONT_FAMILY_LABEL,
) -> tuple[SettingsFieldSpec, ...]:
    """The fields of the section in their fixed order (theme, intensity, scaling, font, motion, geometry).

    Args:
        default_theme: The app's own start theme (Blattwerk: ``slate_indigo``); used as
            the field default, so „Alle Standard“ returns to it. Unknown keys mean
            bw-gui's ``DEFAULT_THEME``.
        font_family_label: Label of the text font family field (an app may name it after
            its main text field, e.g. „Editor-Schrift“).

    Returns:
        The seven ``SettingsFieldSpec`` objects; keys see :data:`APPEARANCE_KEYS`.
    """
    theme_default = default_theme if default_theme in THEME_ORDER else DEFAULT_THEME
    family_field, size_field = text_font_settings_fields(family_label=font_family_label)
    return (
        SettingsFieldSpec(
            key=THEME_KEY, label="Theme", field_type="enum", default=theme_default,
            enum_values=tuple(THEME_ORDER), enum_labels=tuple(_theme_label(k) for k in THEME_ORDER),
            live_apply=True,
        ),
        SettingsFieldSpec(
            key=THEME_INTENSITY_KEY, label="Farbstärke", field_type="enum", default=DEFAULT_THEME_INTENSITY,
            enum_values=tuple(THEME_INTENSITY_LEVELS),
            enum_labels=tuple(level.capitalize() for level in THEME_INTENSITY_LEVELS),
            live_apply=True,
        ),
        SettingsFieldSpec(
            key=UI_SCALE_PERCENT_KEY, label="Skalierung", field_type="enum", default=str(DEFAULT_UI_SCALE_PERCENT),
            enum_values=tuple(str(step) for step in UI_SCALE_STEPS),
            enum_labels=tuple(f"{step} %" for step in UI_SCALE_STEPS),
            hint="Wirkt beim nächsten Start.",
        ),
        family_field,
        size_field,
        SettingsFieldSpec(key=REDUCE_MOTION_KEY, label="Bewegung reduzieren", field_type="bool", default=False),
        SettingsFieldSpec(
            key=REMEMBER_WINDOW_GEOMETRY_KEY, label="Fenstergröße merken", field_type="bool", default=False,
        ),
    )


def appearance_settings_section(
    *,
    embedded: bool,
    default_theme: str = DEFAULT_THEME,
    font_family_label: str = DEFAULT_TEXT_FONT_FAMILY_LABEL,
) -> SettingsSectionSpec | None:
    """The section „Darstellung“ for a settings dialog, or ``None`` when embedded.

    Args:
        embedded: ``BwBaseWindow.is_embedded``. Embedded in a ``ModuleHost`` everything
            here belongs to the whole window and the host decides it
            (``MODULE_HOST_CONTRACT.md``, invariant 5), so the app shows no section.
        default_theme: See :func:`appearance_settings_fields`.
        font_family_label: See :func:`appearance_settings_fields`.
    """
    if embedded:
        return None
    return SettingsSectionSpec(
        key=APPEARANCE_SECTION_KEY,
        label=APPEARANCE_SECTION_LABEL,
        fields=appearance_settings_fields(default_theme=default_theme, font_family_label=font_family_label),
    )


def _log_unknown(key: str, value: object) -> None:
    """Log an unknown stored value once per key (it falls back to the default)."""
    if value is not None and key not in _logged_unknown:
        _logged_unknown.add(key)
        LOG.warning("Darstellung: unbekannter Wert %r für %s, Standard wird verwendet", value, key)


def _as_bool(value: object) -> bool:
    """Stored booleans may come back as ``"true"``/``"1"`` from a text store."""
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "ja", "on"}
    return bool(value)


def _scale_percent(value: object) -> int:
    """*value* as one of :data:`UI_SCALE_STEPS`: the nearest step; unparsable -> 100."""
    try:
        percent = int(float(str(value).strip()))
    except (TypeError, ValueError):
        _log_unknown(UI_SCALE_PERCENT_KEY, value)
        return DEFAULT_UI_SCALE_PERCENT
    return min(UI_SCALE_STEPS, key=lambda step: (abs(step - percent), step))


def normalize_appearance_settings(
    raw: Mapping[str, object] | None,
    *,
    default_theme: str = DEFAULT_THEME,
) -> dict[str, object]:
    """Turn stored raw values (or dialog values) into all keys with valid values; pure, no Tk.

    Never raises. Missing keys and ``None`` give the defaults; unknown values give the
    defaults too and are logged once per key. Other keys of *raw* are ignored.

    Args:
        raw: Any mapping holding (some of) :data:`APPEARANCE_KEYS`; ``None`` is allowed.
        default_theme: The app's start theme (see :func:`appearance_settings_fields`).

    Returns:
        One value per key of :data:`APPEARANCE_KEYS`: theme and intensity as keys,
        ``ui_scale_percent`` as ``int`` (a step), the text font as in
        ``normalize_text_font_settings``, the two flags as ``bool``.
    """
    values = raw or {}
    theme_default = default_theme if default_theme in THEME_ORDER else DEFAULT_THEME
    theme = values.get(THEME_KEY)
    if theme not in THEME_ORDER:
        _log_unknown(THEME_KEY, theme)
        theme = theme_default
    intensity = values.get(THEME_INTENSITY_KEY)
    if intensity not in THEME_INTENSITY_LEVELS:
        _log_unknown(THEME_INTENSITY_KEY, intensity)
        intensity = DEFAULT_THEME_INTENSITY
    scale = values.get(UI_SCALE_PERCENT_KEY)
    return {
        THEME_KEY: theme,
        THEME_INTENSITY_KEY: intensity,
        UI_SCALE_PERCENT_KEY: DEFAULT_UI_SCALE_PERCENT if scale is None else _scale_percent(scale),
        **normalize_text_font_settings(values),
        REDUCE_MOTION_KEY: _as_bool(values.get(REDUCE_MOTION_KEY, False)),
        REMEMBER_WINDOW_GEOMETRY_KEY: _as_bool(values.get(REMEMBER_WINDOW_GEOMETRY_KEY, False)),
    }


def apply_startup_scaling(root, raw: Mapping[str, object] | None) -> float:
    """Set ``tk scaling`` to Tk's own value × ``ui_scale_percent``, before any style exists.

    Tk's own value is read once per interpreter and kept in a Tcl variable, so a second
    call (a restart of the window in the same interpreter, a test) scales from the same
    base instead of compounding. Called by ``BwBaseWindow``/``ModuleHost`` before their
    theme is applied; see the contract, „Scaling“, for why it is not live.

    Args:
        root: The Tk root (or any widget of the interpreter).
        raw: Stored appearance values (only ``ui_scale_percent`` is read).

    Returns:
        The scaling now in effect.
    """
    tk = root.tk
    if not int(tk.call("info", "exists", _BASE_SCALING_VAR)):
        tk.call("set", _BASE_SCALING_VAR, tk.call("tk", "scaling"))
    base = float(tk.call("set", _BASE_SCALING_VAR))
    percent = normalize_appearance_settings(raw)[UI_SCALE_PERCENT_KEY]
    scaling = base * int(percent) / 100.0
    tk.call("tk", "scaling", scaling)
    return scaling


def apply_appearance_values(widget, values: Mapping[str, object]) -> bool:
    """Apply the window-independent part of normalised *values*: intensity, text font, motion.

    Does not touch the theme: the caller applies it through its own ``apply_theme`` /
    ``set_theme`` (one theme path), which is why this tells whether that is needed.

    Args:
        widget: Any widget of the interpreter (for the named text font).
        values: Output of :func:`normalize_appearance_settings`.

    Returns:
        ``True`` if the intensity changed, so the current theme must be applied again.
    """
    intensity_changed = values[THEME_INTENSITY_KEY] != get_theme_intensity()
    if intensity_changed:
        set_theme_intensity(str(values[THEME_INTENSITY_KEY]))
    set_reduce_motion(bool(values[REDUCE_MOTION_KEY]))
    apply_text_font_settings(widget, values)
    return intensity_changed
