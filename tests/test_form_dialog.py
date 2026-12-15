"""Form dialog: several fields in one window, inline errors per field, one result dict."""

from __future__ import annotations

import pytest

from bw_gui.dialogs import FileBrowse, FormDialogService, FormField, FormSection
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


def _browse_sections():
    browse = FileBrowse((("Blattwerk-Klausur", "*.kbw"),), "Klausur wählen")
    return [FormSection(None, [FormField("name", "Name", "K"), FormField("source", "Quelle", "", browse=browse)])]


def test_only_a_browse_field_gets_the_button(_shared_tk_root, monkeypatch):
    dialog = _headless_form(monkeypatch, _shared_tk_root, _browse_sections())
    try:
        assert list(dialog.browse_buttons) == ["source"]
        assert dialog.browse_buttons["source"].cget("text") == form_dialog.BROWSE_BUTTON_TEXT
    finally:
        dialog.destroy()


def test_browse_fills_in_the_chosen_file_and_cancel_keeps_the_text(_shared_tk_root, monkeypatch, tmp_path):
    from bw_gui.dialogs import service

    calls = []
    answers = iter([str(tmp_path / "a.kbw"), ""])
    monkeypatch.setattr(service.FileDialogService, "askopenfilename", lambda self, **kw: calls.append(kw) or next(answers))
    dialog = _headless_form(monkeypatch, _shared_tk_root, _browse_sections())
    try:
        dialog.browse_buttons["source"].invoke()
        assert dialog.values()["source"] == str(tmp_path / "a.kbw")
        assert calls[0]["filetypes"] == [("Blattwerk-Klausur", "*.kbw")] and calls[0]["title"] == "Klausur wählen"
        assert "initialdir" not in calls[0]
        dialog.browse("source")  # cancelled
        assert dialog.values()["source"] == str(tmp_path / "a.kbw")
        assert calls[1]["initialdir"] == str(tmp_path)
    finally:
        dialog.destroy()
