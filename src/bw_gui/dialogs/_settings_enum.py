"""Enum fields of the settings dialog: combobox with display labels and the chosen option's hint.

"Compact surfaces": options read as named levels ("Fehler melden"), not raw keys
("error"); below the field stands only the explanation of the **chosen** option, always
visible and across the full width. The stored value stays the raw enum value: the
field's ``StringVar`` holds it, the combobox shows the label through its own variable,
and both are kept in step in either direction (user choice, reset, programmatic set).
"""

from __future__ import annotations

from bw_gui.runtime import ui, widgets

from ._settings_spec import SettingsFieldSpec

_HINT_WRAP_PX = 560


def render_enum_field(parent, row_index: int, field: SettingsFieldSpec, var) -> int:
    """Place the enum *field* (label column already drawn) in *row_index*; return the next row.

    Args:
        parent: The section's content frame (two grid columns).
        row_index: Row of the field's label.
        field: Enum field spec (``enum_labels``/``enum_hints`` optional).
        var: The field's ``StringVar`` holding the raw value.
    """
    display = ui.StringVar(value=field.enum_label(var.get()))
    labels = list(field.enum_labels) if field.enum_labels else list(field.enum_values)
    combo = widgets.Combobox(parent, textvariable=display, values=labels, state="readonly", width=36)
    combo.grid(row=row_index, column=1, sticky="w", pady=5)
    combo.bind("<<ComboboxSelected>>", lambda _event: var.set(field.enum_value(display.get())), add="+")

    hint = None
    if field.enum_hints:
        hint = widgets.Label(parent, text=field.enum_hint(var.get()), style="SettingsHint.TLabel",
                             wraplength=_HINT_WRAP_PX, justify="left")
        hint.grid(row=row_index + 1, column=0, columnspan=2, sticky="ew", pady=(0, 6))

    def _follow_value(*_args) -> None:
        value = var.get()
        if display.get() != field.enum_label(value):
            display.set(field.enum_label(value))
        if hint is not None:
            hint.configure(text=field.enum_hint(value))

    trace = var.trace_add("write", _follow_value)
    combo.bind("<Destroy>", lambda _event: _remove_trace(var, trace), add="+")
    return row_index + (2 if hint is not None else 1)


def _remove_trace(var, trace: str) -> None:
    """Drop the trace when the section is re-rendered (widgets die, the variable lives on)."""
    try:
        var.trace_remove("write", trace)
    except (ValueError, ui.TclError):
        pass
