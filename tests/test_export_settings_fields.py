"""Built-in export settings fields, export feedback texts and the offered-check (plan 4.1g, decision 48)."""

from __future__ import annotations

from pathlib import Path

import pytest

from bw_gui.dialogs import (
    LOCKED_TARGET_POLICY_KEY,
    OPEN_AFTER_EXPORT_KEY,
    SettingsDialogSpec,
    SettingsFieldSpec,
    SettingsSectionSpec,
    coerce_settings_payload,
    export_settings_fields,
    normalize_export_settings,
    text_font_settings_fields,
)
from bw_gui.dialogs.export_feedback import export_error_text, post_export_error_text, published_elsewhere_text
from bw_gui.files import (
    ExportFailedError,
    ExternalOpenError,
    FileLockedError,
    FileMissingError,
    PostExportOutcome,
    apply_export_settings,
    configure_app,
)
from bw_gui.files.export_settings import export_settings_required
from bw_gui.files.context import reset_app_context
from bw_gui.testing.export_settings_check import check_export_settings_offered

LOCKED = FileLockedError("Die Datei „Blatt.pdf“ ist noch in einem anderen Programm geöffnet.", path="Blatt.pdf")


@pytest.fixture(autouse=True)
def _fresh_context():
    """A configured PDF app (offers the fields) with default settings, per test."""
    reset_app_context()
    configure_app("Testprogramm", ["pdf"])
    yield
    reset_app_context()


# --- fields -------------------------------------------------------------------------


def test_fields_keys_types_and_defaults() -> None:
    open_field, lock_field = export_settings_fields()
    assert (open_field.key, open_field.field_type, open_field.default) == (OPEN_AFTER_EXPORT_KEY, "bool", True)
    assert open_field.label == "PDFs nach dem Export automatisch öffnen"
    assert (lock_field.key, lock_field.field_type, lock_field.default) == (LOCKED_TARGET_POLICY_KEY, "enum", "error")
    assert lock_field.label == "Gesperrte Zieldatei"
    assert lock_field.enum_values == ("error", "alternate_name")
    assert lock_field.enum_labels == ("Fehler melden", "Als ‚Name (neu)‘ speichern")
    assert all(hint.endswith(".") for hint in lock_field.enum_hints)
    assert not open_field.live_apply and not lock_field.live_apply


def test_app_may_rename_the_labels_only() -> None:
    open_field, lock_field = export_settings_fields(open_label="Nach Export öffnen", lock_label="Ziel offen")
    assert (open_field.label, lock_field.label) == ("Nach Export öffnen", "Ziel offen")
    assert (open_field.key, lock_field.key) == (OPEN_AFTER_EXPORT_KEY, LOCKED_TARGET_POLICY_KEY)


@pytest.mark.parametrize("raw", [
    {},
    {OPEN_AFTER_EXPORT_KEY: False, LOCKED_TARGET_POLICY_KEY: "alternate_name"},
    {OPEN_AFTER_EXPORT_KEY: None, LOCKED_TARGET_POLICY_KEY: "kaputt"},
])
def test_dialog_coercion_and_normalization_agree(raw) -> None:
    spec = SettingsDialogSpec(sections=(SettingsSectionSpec("export", "Export", export_settings_fields()),))
    assert coerce_settings_payload(raw, spec) == normalize_export_settings(raw)


# --- feedback texts -----------------------------------------------------------------


def test_locked_with_error_policy_points_to_the_other_option() -> None:
    text = export_error_text(LOCKED, policy="error")
    assert text.startswith(str(LOCKED))
    assert "„Gesperrte Zieldatei“ auf „Als ‚Name (neu)‘ speichern“" in text


def test_locked_text_uses_the_app_label_and_the_current_snapshot() -> None:
    assert "„Ziel offen“" in export_error_text(LOCKED, lock_label="Ziel offen")
    apply_export_settings({LOCKED_TARGET_POLICY_KEY: "alternate_name"})
    text = export_error_text(LOCKED)
    assert "Ausweichnamen" in text and "Einstellungen" not in text


def test_locked_cause_of_raise_on_failure_is_recognised() -> None:
    try:
        raise ExportFailedError("Export von „Blatt.pdf“ fehlgeschlagen") from LOCKED
    except ExportFailedError as wrapped:
        assert "Einstellungen" in export_error_text(wrapped, policy="error")


def test_locked_in_an_app_without_the_field_never_points_to_a_setting() -> None:
    configure_app("Nur-PNG", ["png"])
    assert export_error_text(LOCKED) == f"{LOCKED}\nSchließe sie und exportiere erneut."
    assert "Einstellungen" in export_error_text(LOCKED, setting_offered=True)
    reset_app_context()
    with pytest.raises(RuntimeError, match="configure_app"):
        export_error_text(LOCKED)
    assert "Einstellungen" not in export_error_text(LOCKED, setting_offered=False)


def test_one_rule_for_the_field_obligation() -> None:
    assert export_settings_required(["pdf", "csv"]) and not export_settings_required({"png", "csv"})
    assert check_export_settings_offered([], ["png"]) == []


def test_other_errors() -> None:
    missing = FileMissingError("Die Datei „x.csv“ fehlt.")
    assert export_error_text(missing) == "Die Datei „x.csv“ fehlt."
    assert export_error_text(RuntimeError("kaputt")) == "Der Export ist fehlgeschlagen: kaputt"


def test_published_elsewhere_text(tmp_path: Path) -> None:
    target = tmp_path / "Blatt.pdf"
    assert published_elsewhere_text(target, target) is None
    assert published_elsewhere_text(target, tmp_path / "Blatt (neu).pdf") == (
        "„Blatt.pdf“ war geöffnet. Gespeichert als „Blatt (neu).pdf“."
    )


def test_post_export_error_text(tmp_path: Path) -> None:
    assert post_export_error_text(None) is None
    assert post_export_error_text(PostExportOutcome(action="open_document", target=tmp_path)) is None
    failed = PostExportOutcome(action="open_document", target=tmp_path,
                               error=ExternalOpenError("Kein Programm für „a.pdf“."))
    assert post_export_error_text(failed) == "Gespeichert, aber nicht geöffnet: Kein Programm für „a.pdf“."


# --- offered-check ------------------------------------------------------------------


def test_check_passes_for_spec_with_both_fields() -> None:
    spec = SettingsDialogSpec(sections=(
        SettingsSectionSpec("view", "Ansicht", (*text_font_settings_fields(), *export_settings_fields())),
    ))
    assert check_export_settings_offered(spec, ["pdf", "csv"]) == []


def test_check_reports_missing_keys_only_for_pdf_apps() -> None:
    other = SettingsDialogSpec(sections=(SettingsSectionSpec("g", "G", (SettingsFieldSpec("k", "K"),)),))
    assert check_export_settings_offered(other, ["png"]) == []
    assert check_export_settings_offered(other, ["pdf"]) == [OPEN_AFTER_EXPORT_KEY, LOCKED_TARGET_POLICY_KEY]
    assert check_export_settings_offered([LOCKED_TARGET_POLICY_KEY], ("pdf",)) == [OPEN_AFTER_EXPORT_KEY]
