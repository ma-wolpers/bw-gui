"""Data classes and value-coercion helpers for the settings dialog.

Defines the three spec classes (``SettingsFieldSpec``, ``SettingsSectionSpec``,
``SettingsDialogSpec``) that consumers use to declare their settings structure,
and the pure helper ``coerce_settings_payload`` that normalises raw form values
back to typed Python objects before handing them to the caller.

This module has no UI or theming dependency so it can be imported independently
of a running Tk display.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FieldType = Literal["bool", "string", "int", "float", "enum"]


@dataclass(frozen=True)
class SettingsFieldSpec:
    """Declares one editable field inside a settings section.

    Args:
        key:          Unique identifier; used as the key in the values dict.
        label:        Human-readable label displayed next to the input widget.
        field_type:   Controls widget type and value coercion (default ``"string"``).
        default:      Value used when no saved setting exists.
        enum_values:  Ordered choices for ``field_type="enum"`` fields.
        min_value:    Lower bound for numeric fields (``None`` = unbounded).
        max_value:    Upper bound for numeric fields (``None`` = unbounded).
        hint:         Optional hint text shown below the entry widget.
        live_apply:   When ``True`` (and the dialog has an ``on_live_apply``
                      callback), the value takes effect in the running app
                      immediately: ``on_live_apply`` fires on every keystroke /
                      user toggle. Bool fields then render as a ``Switch``,
                      otherwise as a ``Checkbox`` (effective on Apply/Save).
                      Says nothing about persistence; Cancel keeps live values
                      (see ``docs/TOGGLE_CONTRACT.md``).
        visible_when: ``(controlling_field_key, required_value)``. When set,
                      this field is only rendered while the field named
                      ``controlling_field_key`` currently holds
                      ``required_value`` — e.g. a "fixed cutoff time" field
                      that only appears once a sibling mode field is switched
                      to ``"fixed"``. ``None`` (default) means always visible.
        enum_labels:  Display text per entry of ``enum_values`` (same order); the
                      stored value stays the raw ``enum_values`` entry. Empty = show
                      the raw values.
        enum_hints:   Explanation per entry of ``enum_values``; the dialog shows only
                      the one of the chosen option, below the field, always visible
                      and in full width ("compact surfaces"). Empty = no explanation.
    """

    key: str
    label: str
    field_type: FieldType = "string"
    default: object = ""
    enum_values: tuple[str, ...] = ()
    min_value: float | None = None
    max_value: float | None = None
    hint: str = ""
    live_apply: bool = False
    visible_when: tuple[str, object] | None = None
    enum_labels: tuple[str, ...] = ()
    enum_hints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.field_type == "enum" and not self.enum_values:
            raise ValueError(f"SettingsFieldSpec '{self.key}' of type enum needs enum_values")
        for name in ("enum_labels", "enum_hints"):
            given = getattr(self, name)
            if given and len(given) != len(self.enum_values):
                raise ValueError(f"SettingsFieldSpec '{self.key}': {name} needs one entry per enum value")
        if self.enum_labels and len(set(self.enum_labels)) != len(self.enum_labels):
            raise ValueError(f"SettingsFieldSpec '{self.key}': enum_labels must be unique")

    def enum_label(self, value: object) -> str:
        """Display text of the enum *value* (the raw value without ``enum_labels``)."""
        text = str(value)
        if self.enum_labels and text in self.enum_values:
            return self.enum_labels[self.enum_values.index(text)]
        return text

    def enum_value(self, label: str) -> str:
        """Raw enum value for a display *label* (inverse of :meth:`enum_label`)."""
        if self.enum_labels and label in self.enum_labels:
            return self.enum_values[self.enum_labels.index(label)]
        return label

    def enum_hint(self, value: object) -> str:
        """Explanation of the enum *value* (``""`` without ``enum_hints``)."""
        text = str(value)
        if self.enum_hints and text in self.enum_values:
            return self.enum_hints[self.enum_values.index(text)]
        return ""


@dataclass(frozen=True)
class SettingsSectionSpec:
    """Groups related fields into a named tab/section.

    Args:
        key:    Unique identifier for the section; also used by ``initial_section``.
        label:  Human-readable name shown in the section list.
        fields: Ordered tuple of field specs belonging to this section.
    """

    key: str
    label: str
    fields: tuple[SettingsFieldSpec, ...]


@dataclass(frozen=True)
class SettingsDialogSpec:
    """Top-level spec aggregating all sections for a settings dialog.

    Args:
        sections: Ordered tuple of section specs; must contain at least one.
    """

    sections: tuple[SettingsSectionSpec, ...]

    def __post_init__(self) -> None:
        if not self.sections:
            raise ValueError("SettingsDialogSpec requires at least one section")
        all_keys = {field.key for section in self.sections for field in section.fields}
        for section in self.sections:
            for field in section.fields:
                if field.visible_when is not None and field.visible_when[0] not in all_keys:
                    raise ValueError(
                        f"SettingsFieldSpec '{field.key}' has visible_when referencing "
                        f"unknown field '{field.visible_when[0]}'"
                    )


_TYPE_HINTS = {"int": "Ganzzahl", "float": "Dezimalzahl"}


def _format_bound(value: float) -> str:
    """Show a bound without a trailing ``.0`` and with a German decimal comma."""
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return str(number).replace(".", ",")


def field_hint_text(field: SettingsFieldSpec) -> str:
    """Return the hint the settings dialog shows below an entry field.

    It is the one place that turns a field's type and bounds into visible text,
    so apps pass only their own extra explanation in ``SettingsFieldSpec.hint``
    and never repeat type or range there. Parts, joined by ``" | "``:

    * the number type: ``"Ganzzahl"`` (``int``) or ``"Dezimalzahl"`` (``float``);
    * the range: ``"8 bis 20"``, ``"ab 8"`` or ``"bis 20"`` (bounds without
      ``.0``, decimals with a comma); left out when the field is unbounded;
    * the field's own ``hint``.

    Type and range form one part (``"Ganzzahl, 8 bis 20"``). An empty string
    means "no hint line".

    Args:
        field: The field to describe.

    Returns:
        The hint text, possibly empty.
    """
    low, high = field.min_value, field.max_value
    if low is not None and high is not None:
        bounds = f"{_format_bound(low)} bis {_format_bound(high)}"
    elif low is not None:
        bounds = f"ab {_format_bound(low)}"
    elif high is not None:
        bounds = f"bis {_format_bound(high)}"
    else:
        bounds = ""
    kind = ", ".join(part for part in (_TYPE_HINTS.get(field.field_type, ""), bounds) if part)
    return " | ".join(part for part in (kind, field.hint) if part)


def _parse_bool(value: object) -> bool:
    """Return the boolean interpretation of a stored settings value."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "yes", "y", "on", "ja"}


def _coerce_number(value: object, *, as_float: bool) -> float | int:
    """Parse *value* as a number; return 0 on empty/None input."""
    if value is None or str(value).strip() == "":
        return 0.0 if as_float else 0
    parsed = float(str(value).strip())
    return parsed if as_float else int(round(parsed))


def _apply_bounds(value: float | int, spec: SettingsFieldSpec) -> float | int:
    """Clamp *value* to the min/max defined in *spec*."""
    bounded = value
    if spec.min_value is not None:
        bounded = max(spec.min_value, float(bounded))
    if spec.max_value is not None:
        bounded = min(spec.max_value, float(bounded))
    if spec.field_type == "int":
        return int(round(float(bounded)))
    return float(bounded)


def _coerce_one(value: object, spec: SettingsFieldSpec) -> object:
    """Coerce a single raw field value to the type declared in *spec*.

    ``None`` means "never saved" for **every** field type (the convention of the
    built-in fields, decision 48: an app's store returns ``None`` for an unset key) and
    gives ``spec.default`` -- so a switch first offered after an update shows its default,
    not "off", and a number field its default, not 0/the minimum.
    """
    if value is None:
        value = spec.default

    if spec.field_type == "bool":
        return _parse_bool(value)

    if spec.field_type == "enum":
        text = str(value if value is not None else "").strip()
        if text in spec.enum_values:
            return text
        if str(spec.default).strip() in spec.enum_values:
            return str(spec.default).strip()
        return spec.enum_values[0]

    if spec.field_type == "int":
        try:
            parsed = _coerce_number(value, as_float=False)
        except Exception:
            parsed = _coerce_number(spec.default, as_float=False)
        return _apply_bounds(parsed, spec)

    if spec.field_type == "float":
        try:
            parsed = _coerce_number(value, as_float=True)
        except Exception:
            parsed = _coerce_number(spec.default, as_float=True)
        return _apply_bounds(parsed, spec)

    return str(value if value is not None else spec.default)


def coerce_settings_payload(raw_values: dict[str, object], spec: SettingsDialogSpec) -> dict[str, object]:
    """Return a fully typed settings dict by coercing every raw form value.

    Iterates all sections and fields in *spec* and applies ``_coerce_one`` to
    each raw value.  Missing keys and ``None`` values in *raw_values* fall back
    to ``field.default`` (for every field type).

    Args:
        raw_values: Mapping of field keys to raw (uncoerced) values from the UI.
        spec:       Full dialog spec that declares field types and defaults.

    Returns:
        A new dict with the same keys, values coerced to their declared types.
    """
    out: dict[str, object] = {}
    for section in spec.sections:
        for field in section.fields:
            out[field.key] = _coerce_one(raw_values.get(field.key, field.default), field)
    return out
