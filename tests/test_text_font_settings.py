"""Ready-made settings fields for the shared text field font (``dialogs.text_font_settings``)."""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

import pytest

from bw_gui.dialogs import (
    DEFAULT_TEXT_FONT_FAMILY_LABEL,
    TEXT_FONT_FAMILY_KEY,
    TEXT_FONT_SIZE_KEY,
    SettingsDialogSpec,
    SettingsSectionSpec,
    apply_text_font_settings,
    coerce_settings_payload,
    normalize_text_font_settings,
    text_font_settings_fields,
)
from bw_gui.theming import (
    DEFAULT_TEXT_FONT_FAMILY,
    DEFAULT_TEXT_FONT_SIZE,
    MAX_TEXT_FONT_SIZE,
    MIN_TEXT_FONT_SIZE,
    TEXT_FONT_CHOICES,
    TEXT_FONT_NAME,
    configure_ttk_theme,
    set_text_font,
)


def test_fields_carry_the_shared_choice_and_limits():
    family, size = text_font_settings_fields()
    assert (family.key, family.field_type, family.enum_values, family.default) == (
        TEXT_FONT_FAMILY_KEY, "enum", TEXT_FONT_CHOICES, DEFAULT_TEXT_FONT_FAMILY,
    )
    assert (size.key, size.field_type, size.min_value, size.max_value, size.default) == (
        TEXT_FONT_SIZE_KEY, "int", MIN_TEXT_FONT_SIZE, MAX_TEXT_FONT_SIZE, DEFAULT_TEXT_FONT_SIZE,
    )
    assert family.live_apply and size.live_apply
    assert family.label == DEFAULT_TEXT_FONT_FAMILY_LABEL


def test_app_may_rename_the_labels_only():
    family, size = text_font_settings_fields(family_label="Editor-Schrift", size_label="Editor-Größe")
    default_family, default_size = text_font_settings_fields()
    assert (family.label, size.label) == ("Editor-Schrift", "Editor-Größe")
    assert family.enum_values == default_family.enum_values and size.max_value == default_size.max_value


def test_dialog_coercion_and_normalization_agree():
    spec = SettingsDialogSpec(sections=(SettingsSectionSpec(key="display", label="Anzeige", fields=text_font_settings_fields()),))
    raw = {TEXT_FONT_FAMILY_KEY: "Arial", TEXT_FONT_SIZE_KEY: "99"}
    assert coerce_settings_payload(raw, spec) == normalize_text_font_settings(raw)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, {TEXT_FONT_FAMILY_KEY: DEFAULT_TEXT_FONT_FAMILY, TEXT_FONT_SIZE_KEY: DEFAULT_TEXT_FONT_SIZE}),
        ({TEXT_FONT_FAMILY_KEY: None, TEXT_FONT_SIZE_KEY: None, "other": 1},
         {TEXT_FONT_FAMILY_KEY: DEFAULT_TEXT_FONT_FAMILY, TEXT_FONT_SIZE_KEY: DEFAULT_TEXT_FONT_SIZE}),
        ({TEXT_FONT_FAMILY_KEY: "calibri", TEXT_FONT_SIZE_KEY: 3}, {TEXT_FONT_FAMILY_KEY: "Calibri", TEXT_FONT_SIZE_KEY: MIN_TEXT_FONT_SIZE}),
    ],
)
def test_normalize_raw_values(raw, expected):
    assert normalize_text_font_settings(raw) == expected


@pytest.fixture
def root(_shared_tk_root):
    configure_ttk_theme(_shared_tk_root, "mono_day")
    yield _shared_tk_root
    set_text_font(_shared_tk_root, DEFAULT_TEXT_FONT_FAMILY, DEFAULT_TEXT_FONT_SIZE)


def test_apply_changes_an_existing_field_live(root):
    text = tk.Text(root)
    try:
        applied = apply_text_font_settings(root, {TEXT_FONT_FAMILY_KEY: "Courier New", TEXT_FONT_SIZE_KEY: 14})
        actual = tkfont.Font(root=root, font=text.cget("font")).actual()
        assert str(text.cget("font")) == TEXT_FONT_NAME
        assert (actual["family"], actual["size"]) == applied
        assert applied[1] == 14
    finally:
        text.destroy()
