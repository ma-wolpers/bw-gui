"""Form dialog: several fields in one window, inline errors per field, one result dict."""

from __future__ import annotations

import pytest

from bw_gui.dialogs import FormDialogService, FormField, FormSection
from bw_gui.dialogs import form_dialog
from bw_gui.dialogs.form_dialog import _FormDialog


class _FakeModalParent:
    def __init__(self):
        self.titles: list[str] = []

    def _run_modal_dialog_call(self, title, callback):
        self.titles.append(title)
        return callback()


def _headless_form(monkeypatch, root, sections, **kwargs):
    """A real form without its modal wait/grab."""
    monkeypatch.setattr(_FormDialog, "wait_window", lambda self, window=None: None)
    monkeypatch.setattr(_FormDialog, "grab_set", lambda self: None)
    return _FormDialog("Titel", sections, parent=root, **kwargs)


def _exam_sections():
    required = lambda text: "Bitte einen Namen eingeben." if not text.strip() else None  # noqa: E731
    return [
        FormSection(None, [FormField("name", "Name", "Klausur 1", validate=required), FormField("subject", "Fach")]),
    ]


def test_ok_returns_every_field_by_key(_shared_tk_root, monkeypatch):
    dialog = _headless_form(monkeypatch, _shared_tk_root, _exam_sections())
    dialog.entries["subject"].insert(0, "Mathe")
    dialog.ok()
    assert dialog.result == {"name": "Klausur 1", "subject": "Mathe"}
    assert not dialog.winfo_exists()


def test_first_field_is_prefilled_selected_and_focused(_shared_tk_root, monkeypatch):
    dialog = _headless_form(monkeypatch, _shared_tk_root, _exam_sections())
    try:
        assert dialog.entries["name"].selection_present()
        assert dialog.initial_focus is dialog.entries["name"]
    finally:
        dialog.destroy()


def test_field_error_shows_below_that_field_and_clears_on_edit(_shared_tk_root, monkeypatch):
    dialog = _headless_form(monkeypatch, _shared_tk_root, _exam_sections())
    try:
        dialog.entries["name"].delete(0, "end")
        dialog.ok()
        assert dialog.winfo_exists()
        assert dialog.error_message_for("name") == "Bitte einen Namen eingeben."
        assert dialog.error_message_for("subject") == ""
        dialog.entries["name"].insert(0, "X")
        assert dialog.error_message_for("name") == ""
    finally:
        if dialog.winfo_exists():
            dialog.destroy()


def test_form_validator_runs_after_field_checks_and_marks_its_field(_shared_tk_root, monkeypatch):
    dialog = _headless_form(
        monkeypatch,
        _shared_tk_root,
        _exam_sections(),
        validate=lambda values: ("subject", "Fach fehlt") if not values["subject"] else None,
    )
    try:
        dialog.ok()
        assert dialog.winfo_exists()
        assert dialog.error_message_for("subject") == "Fach fehlt"
        assert dialog.result is None
    finally:
        if dialog.winfo_exists():
            dialog.destroy()


def test_sections_with_titles_and_cancel(_shared_tk_root, monkeypatch):
    sections = [
        FormSection("Klausur A", [FormField("a.name", "Name", "A")]),
        FormSection("Klausur B", [FormField("b.name", "Name", "B")]),
    ]
    dialog = _headless_form(monkeypatch, _shared_tk_root, sections)
    assert set(dialog.entries) == {"a.name", "b.name"}
    dialog.cancel()
    assert dialog.result is None
    assert not dialog.winfo_exists()


@pytest.mark.parametrize(
    "sections",
    [
        [],
        [FormSection(None, [])],
        [FormSection(None, [FormField("")])],
        [FormSection(None, [FormField("x")]), FormSection("2", [FormField("x")])],
    ],
)
def test_invalid_specs_are_rejected_before_anything_is_shown(sections):
    with pytest.raises(ValueError):
        FormDialogService().askform("T", sections)


def test_askform_runs_through_the_modal_runner(monkeypatch):
    parent = _FakeModalParent()
    seen = {}

    class _FakeForm:
        def __init__(self, title, sections, **kwargs):
            seen.update(kwargs, title=title)
            self.result = {"name": "x"}

    monkeypatch.setattr(form_dialog, "_FormDialog", _FakeForm)
    result = FormDialogService().askform("Neue Klausur", [FormSection(None, [FormField("name")])], intro="Hallo", parent=parent)
    assert result == {"name": "x"}
    assert parent.titles == ["Neue Klausur"]
    assert seen["intro"] == "Hallo"
