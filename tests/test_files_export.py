"""``bw_gui.files.export``: the binding Rev. 7 export contract plus Blattwerk's lock handling.

Covers the eight-row ``status`` table, the post-action matrix (via ``RecordingOpener``),
locked targets (``error`` blocks before rendering, ``alternate_name`` writes
"Name (neu)"), the publish retry, batches (names, duplicates, preflight, STOP/CONTINUE,
``exists_refused``) and ``expected_errors``. Lock states come from an injected probe so the
tests run the same everywhere. All files live in ``tmp_path``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from bw_gui.files import _lock_retry, _platform_share, context
from bw_gui.files._export_model import (
    BatchItem,
    BroadExpectedError,
    Container,
    ExportArtifact,
    ExportFailure,
    ExportResult,
    ExportSkipped,
    OnItemFailure,
)
from bw_gui.files.errors import ExportFailedError, FileLockedError
from bw_gui.files.export import ExportService, alternate_target_names
from bw_gui.files.write import OnExisting
from bw_gui.testing.external_open import RecordingOpener

REPLACE, REFUSE = OnExisting.REPLACE, OnExisting.REFUSE


class FormatError(Exception):
    """A library's "bad content" error."""


@pytest.fixture
def opener():
    context.reset_app_context()
    recorder = RecordingOpener()
    context.configure_app("Testprogramm", ["pdf", "csv"], external_opener=recorder)
    yield recorder
    context.reset_app_context()


def _service(locked=()):
    locked = {str(path) for path in locked}
    return ExportService(is_locked=lambda path: str(path) in locked)


def _writes(data=b"%PDF"):
    return lambda path: path.write_bytes(data)


def _fails(error):
    def writer(path):
        path.write_bytes(b"halb")
        raise error

    return writer


def _names(folder):
    return sorted(p.name for p in folder.iterdir())


# --- status truth table ---------------------------------------------------------------

_A = ExportArtifact(Path("a.pdf"), "pdf", Container.FILE)
_F = ExportFailure(Path("f.pdf"), "write", "io", OSError("x"))
_S = ExportSkipped(Path("s.pdf"), "exists_refused")


@pytest.mark.parametrize(
    ("a", "f", "s", "status"),
    [
        (0, 0, 0, "nothing_written"),
        (0, 0, 1, "nothing_written"),
        (0, 1, 0, "failed"),
        (0, 1, 1, "failed"),
        (1, 0, 0, "success"),
        (1, 0, 1, "partial"),
        (1, 1, 0, "partial"),
        (1, 1, 1, "partial"),
    ],
)
def test_status_truth_table(a, f, s, status):
    assert ExportResult((_A,) * a, (_F,) * f, (_S,) * s).status == status


def test_raise_on_failure_chains_the_first_error():
    ExportResult((_A,)).raise_on_failure()
    with pytest.raises(ExportFailedError) as caught:
        ExportResult(failures=(_F,)).raise_on_failure()
    assert caught.value.__cause__ is _F.error


# --- single file ----------------------------------------------------------------------


def test_export_file_publishes_and_opens_the_pdf(tmp_path, opener):
    target = tmp_path / "blatt.pdf"
    result = _service().export_file("pdf", target, _writes(), on_existing=REPLACE)
    assert result.status == "success"
    assert result.artifacts[0].path == target and target.read_bytes() == b"%PDF"
    assert opener.calls == [("open_document", target)]
    assert _names(tmp_path) == ["blatt.pdf"]


def test_undeclared_kind_is_a_value_error(tmp_path, opener):
    with pytest.raises(ValueError, match="png"):
        _service().export_file("png", tmp_path / "x.png", _writes(), on_existing=REPLACE)


def test_locked_target_with_error_policy_blocks_before_rendering(tmp_path, opener):
    target = tmp_path / "blatt.pdf"
    target.write_bytes(b"alt")
    rendered = []
    result = _service(locked=[target]).export_file("pdf", target, rendered.append, on_existing=REPLACE)
    assert rendered == []
    assert result.status == "failed"
    assert isinstance(result.failures[0].error, FileLockedError) and result.failures[0].stage == "preflight"
    assert target.read_bytes() == b"alt" and opener.calls == []


def test_locked_target_with_alternate_policy_writes_name_neu(tmp_path, opener):
    context.apply_export_settings({"export_locked_target_policy": "alternate_name"})
    target = tmp_path / "blatt.pdf"
    target.write_bytes(b"alt")
    result = _service(locked=[target]).export_file("pdf", target, _writes(), on_existing=REPLACE)
    assert result.artifacts[0].path == tmp_path / "blatt (neu).pdf"
    assert target.read_bytes() == b"alt"
    assert opener.calls == [("open_document", tmp_path / "blatt (neu).pdf")]


def test_alternate_names_strip_an_existing_mark(tmp_path):
    names = [p.name for p in alternate_target_names(tmp_path / "A (neu 3).pdf")[:2]]
    assert names == ["A (neu).pdf", "A (neu 2).pdf"]


def _sharing_violation(target):
    return OSError(13, "gesperrt", str(target), 32) if sys.platform == "win32" else PermissionError(13, "gesperrt")


@pytest.mark.skipif(sys.platform != "win32", reason="Sperren gibt es nur unter Windows")
def test_lock_during_the_build_is_retried(tmp_path, opener, monkeypatch):
    monkeypatch.setattr(_lock_retry, "LOCK_RETRY_DELAY_SECONDS", 0)
    calls = []
    real = _platform_share.replace_file

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) < 3:
            raise _sharing_violation(dst)
        return real(src, dst)

    monkeypatch.setattr(_platform_share, "replace_file", flaky)
    result = _service().export_file("pdf", tmp_path / "b.pdf", _writes(), on_existing=REPLACE)
    assert result.status == "success" and len(calls) == 3


@pytest.mark.skipif(sys.platform != "win32", reason="Sperren gibt es nur unter Windows")
def test_lasting_lock_gives_up_after_the_attempts(tmp_path, opener, monkeypatch):
    monkeypatch.setattr(_lock_retry, "LOCK_RETRY_DELAY_SECONDS", 0)
    calls = []

    def locked(src, dst):
        calls.append(dst)
        raise _sharing_violation(dst)

    monkeypatch.setattr(_platform_share, "replace_file", locked)
    result = _service().export_file("pdf", tmp_path / "b.pdf", _writes(), on_existing=REPLACE)
    assert result.status == "failed" and result.failures[0].stage == "commit"
    assert isinstance(result.failures[0].error, FileLockedError)
    assert len(calls) == _lock_retry.LOCK_RETRY_ATTEMPTS
    assert _names(tmp_path) == []


def test_refuse_at_commit_is_skipped_not_failed(tmp_path, opener):
    target = tmp_path / "a.csv"
    target.write_bytes(b"alt")
    result = _service().export_file("csv", target, _writes(b"neu"), on_existing=REFUSE)
    assert result.status == "nothing_written" and result.skipped[0].reason == "exists_refused"
    assert target.read_bytes() == b"alt" and _names(tmp_path) == ["a.csv"]


def test_error_classification_and_programming_errors(tmp_path, opener):
    service = _service()
    io_result = service.export_file("csv", tmp_path / "a.csv", _fails(OSError("Platte voll")), on_existing=REPLACE)
    fmt_result = service.export_file(
        "csv", tmp_path / "b.csv", _fails(FormatError("kaputt")), on_existing=REPLACE, expected_errors=[FormatError]
    )
    broad = BroadExpectedError(ValueError, reason="Bibliothek meldet Formatfehler als ValueError")
    broad_result = service.export_file(
        "csv", tmp_path / "c.csv", _fails(ValueError("x")), on_existing=REPLACE, expected_errors=[broad]
    )
    assert io_result.failures[0].category == "io" and io_result.failures[0].stage == "write"
    assert fmt_result.failures[0].category == "declared_format"
    assert broad_result.failures[0].category == "declared_format"
    with pytest.raises(KeyError):
        service.export_file("csv", tmp_path / "d.csv", _fails(KeyError("bug")), on_existing=REPLACE)
    assert _names(tmp_path) == []


@pytest.mark.parametrize(
    "entry", [Exception, BaseException, ValueError, OSError, FileLockedError, BroadExpectedError(KeyError, " ")]
)
def test_expected_errors_misuse_is_rejected(tmp_path, opener, entry):
    with pytest.raises(ValueError):
        _service().export_file("csv", tmp_path / "a.csv", _writes(), on_existing=REPLACE, expected_errors=[entry])


# --- batch ----------------------------------------------------------------------------


def _items(*names, fail=()):
    return [BatchItem(n, _fails(OSError("x")) if n in fail else _writes(n.encode())) for n in names]


@pytest.mark.parametrize("name", ["", ".", "..", "a/b/c.pdf", "a\\b\\c.pdf", "/b.pdf", "a//b.pdf", "../b.pdf", "a/", "x\0.pdf"])
def test_bad_batch_names_raise_before_writing(tmp_path, opener, name):
    with pytest.raises(ValueError):
        _service().export_batch(
            "pdf", tmp_path, _items("ok.pdf", name), on_existing=REPLACE, on_item_failure=OnItemFailure.CONTINUE
        )
    assert _names(tmp_path) == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Namensregeln")
@pytest.mark.parametrize("name", ["CON", "com1.pdf", "a?.pdf", "a.pdf.", "a.pdf "])
def test_windows_batch_name_rules(tmp_path, opener, name):
    with pytest.raises(ValueError):
        _service().export_batch("pdf", tmp_path, _items(name), on_existing=REPLACE, on_item_failure=OnItemFailure.STOP)


def test_one_subfolder_per_item_is_created(tmp_path, opener):
    """"Anna/Anna.pdf": the service creates the subfolder; post action opens the batch folder."""
    result = _service().export_batch(
        "pdf", tmp_path, _items("10a/Anna.pdf", "10b\\Anna.pdf"), on_existing=REFUSE,
        on_item_failure=OnItemFailure.CONTINUE,
    )
    assert result.status == "success"
    assert (tmp_path / "10a" / "Anna.pdf").read_bytes() == b"10a/Anna.pdf"
    assert (tmp_path / "10b" / "Anna.pdf").exists()
    assert opener.calls == [("open_folder", tmp_path)]


def test_own_empty_subfolders_are_removed_existing_ones_stay(tmp_path, opener):
    """A failed item leaves no empty folder the batch created; a folder that existed before stays."""
    (tmp_path / "alt").mkdir()
    result = _service().export_batch(
        "pdf", tmp_path, _items("neu/a.pdf", "alt/b.pdf", "ok/c.pdf", fail=("neu/a.pdf", "alt/b.pdf")),
        on_existing=REFUSE, on_item_failure=OnItemFailure.CONTINUE,
    )
    assert result.status == "partial"
    assert _names(tmp_path) == ["alt", "ok"]


def test_same_file_name_in_different_subfolders_is_no_duplicate(tmp_path, opener):
    names = ["10a/Anna.pdf", "10b/Anna.pdf", "10A/anna.PDF"] if sys.platform == "win32" else ["10a/Anna.pdf", "10b/Anna.pdf", "10a/Anna.pdf"]
    result = _service().export_batch(
        "pdf", tmp_path, _items(*names), on_existing=REFUSE, on_item_failure=OnItemFailure.CONTINUE
    )
    assert [s.reason for s in result.skipped] == ["duplicate_name", "batch_rejected", "duplicate_name"]
    assert _names(tmp_path) == []


def test_duplicates_write_nothing(tmp_path, opener):
    names = ["a.pdf", "b.pdf", "A.pdf"] if sys.platform == "win32" else ["a.pdf", "b.pdf", "a.pdf"]
    result = _service().export_batch(
        "pdf", tmp_path, _items(*names), on_existing=REPLACE, on_item_failure=OnItemFailure.CONTINUE
    )
    assert [s.reason for s in result.skipped] == ["duplicate_name", "batch_rejected", "duplicate_name"]
    assert result.status == "nothing_written" and _names(tmp_path) == [] and opener.calls == []


def test_preflight_refuse_conflict_writes_nothing(tmp_path, opener):
    (tmp_path / "b.pdf").write_bytes(b"alt")
    result = _service().export_batch(
        "pdf", tmp_path, _items("a.pdf", "b.pdf"), on_existing=REFUSE, on_item_failure=OnItemFailure.CONTINUE,
        preflight=True,
    )
    assert [(s.target.name, s.reason) for s in result.skipped] == [
        ("a.pdf", "preflight_conflict"), ("b.pdf", "exists_refused")
    ]
    assert _names(tmp_path) == ["b.pdf"] and opener.calls == []


def test_preflight_failure_writes_nothing(tmp_path, opener):
    (tmp_path / "b.pdf").write_bytes(b"alt")
    result = _service(locked=[tmp_path / "b.pdf"]).export_batch(
        "pdf", tmp_path, _items("a.pdf", "b.pdf"), on_existing=REPLACE, on_item_failure=OnItemFailure.CONTINUE,
        preflight=True,
    )
    assert result.status == "failed" and result.failures[0].stage == "preflight"
    assert {s.reason for s in result.skipped} == {"preflight_failed"}
    assert _names(tmp_path) == ["b.pdf"]


def test_continue_and_stop(tmp_path, opener):
    service = _service()
    cont = service.export_batch(
        "pdf", tmp_path / "c", _items("a.pdf", "b.pdf", "c.pdf", fail={"b.pdf"}),
        on_existing=REPLACE, on_item_failure=OnItemFailure.CONTINUE,
    )
    stop = service.export_batch(
        "pdf", tmp_path / "s", _items("a.pdf", "b.pdf", "c.pdf", fail={"b.pdf"}),
        on_existing=REPLACE, on_item_failure=OnItemFailure.STOP,
    )
    assert cont.status == "partial" and len(cont.artifacts) == 2
    assert stop.status == "partial" and [s.reason for s in stop.skipped] == ["stopped_after_failure"]
    assert _names(tmp_path / "s") == ["a.pdf"]


def test_exists_refused_does_not_stop_a_batch(tmp_path, opener):
    (tmp_path / "a.pdf").write_bytes(b"alt")
    result = _service().export_batch(
        "pdf", tmp_path, _items("a.pdf", "b.pdf"), on_existing=REFUSE, on_item_failure=OnItemFailure.STOP
    )
    assert [a.path.name for a in result.artifacts] == ["b.pdf"] and result.skipped[0].reason == "exists_refused"
    assert result.status == "partial"


def test_programming_error_in_a_batch_names_the_item(tmp_path, opener):
    items = [BatchItem("a.pdf", _writes()), BatchItem("b.pdf", _fails(KeyError("bug")))]
    with pytest.raises(KeyError) as caught:
        _service().export_batch("pdf", tmp_path, items, on_existing=REPLACE, on_item_failure=OnItemFailure.CONTINUE)
    assert any("b.pdf" in note for note in caught.value.__notes__)
    assert _names(tmp_path) == ["a.pdf"]


# --- post-action matrix (Rev. 7) ------------------------------------------------------


def _batch(service, folder, items, **kwargs):
    kwargs.setdefault("on_existing", REPLACE)
    kwargs.setdefault("on_item_failure", OnItemFailure.CONTINUE)
    return service.export_batch("pdf", folder, items, **kwargs)


def test_post_action_matrix(tmp_path, opener):
    service = _service()
    empty = _batch(service, tmp_path / "leer", [])
    one = _batch(service, tmp_path / "eins", _items("a.pdf"))
    part = _batch(service, tmp_path / "teil", _items("a.pdf", "b.pdf", fail={"b.pdf"}))
    (tmp_path / "konflikt").mkdir()
    (tmp_path / "konflikt" / "a.pdf").write_bytes(b"alt")
    conflict = _batch(service, tmp_path / "konflikt", _items("a.pdf"), on_existing=REFUSE, preflight=True)
    stop = _batch(service, tmp_path / "stop", _items("a.pdf", "b.pdf", "c.pdf", fail={"b.pdf"}),
                  on_item_failure=OnItemFailure.STOP)
    zipped = service.export_file("pdf", tmp_path / "alle.zip", _writes(b"PK"), on_existing=REPLACE,
                                 container=Container.ZIP)
    refused = _batch(service, tmp_path / "konflikt", _items("a.pdf"), on_existing=REFUSE)

    assert empty.post_export.skipped_reason == "no_artifact"
    assert one.post_export.action == "open_folder"
    assert part.post_export.action == "open_folder"
    assert conflict.post_export.skipped_reason == "no_artifact"
    assert stop.post_export.action == "open_folder" and stop.status == "partial"
    assert zipped.post_export.action == "reveal"
    assert refused.post_export.skipped_reason == "no_artifact"
    assert opener.calls == [
        ("open_folder", tmp_path / "eins"), ("open_folder", tmp_path / "teil"),
        ("open_folder", tmp_path / "stop"), ("reveal", tmp_path / "alle.zip"),
    ]


def test_post_action_never_with_the_setting_off_for_non_pdf_or_disabled(tmp_path, opener):
    service = _service()
    context.apply_export_settings({"export_open_after": False})
    off = service.export_file("pdf", tmp_path / "a.pdf", _writes(), on_existing=REPLACE)
    context.apply_export_settings({})
    csv = service.export_file("csv", tmp_path / "a.csv", _writes(), on_existing=REPLACE)
    disabled = service.export_file("pdf", tmp_path / "b.pdf", _writes(), on_existing=REPLACE, post_action=False)
    assert [r.post_export.skipped_reason for r in (off, csv, disabled)] == ["setting_off", "not_pdf", "disabled"]
    assert opener.calls == []


def test_post_action_for_a_quietly_published_artifact(tmp_path, opener):
    service = _service()
    pdf = service.export_file("pdf", tmp_path / "a.pdf", _writes(), on_existing=REPLACE, post_action=False)
    zipped = service.export_file("pdf", tmp_path / "a.zip", _writes(b"PK"), on_existing=REPLACE,
                                 container=Container.ZIP, post_action=False)
    csv = service.export_file("csv", tmp_path / "a.csv", _writes(), on_existing=REPLACE, post_action=False)
    assert opener.calls == []

    opened = service.post_action_for(pdf.artifacts[0])
    revealed = service.post_action_for(zipped.artifacts[0])
    not_pdf = service.post_action_for(csv.artifacts[0])
    context.apply_export_settings({"export_open_after": False})
    off = service.post_action_for(pdf.artifacts[0])

    assert (opened.action, revealed.action) == ("open_document", "reveal")
    assert (not_pdf.skipped_reason, off.skipped_reason) == ("not_pdf", "setting_off")
    assert opener.calls == [("open_document", tmp_path / "a.pdf"), ("reveal", tmp_path / "a.zip")]
