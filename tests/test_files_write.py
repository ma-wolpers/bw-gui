"""``bw_gui.files.write``: atomic writing, golden bytes, publish modes, cleanup.

The golden-bytes tests repeat Kursplaner's characterization of ``bw_libs/app_paths.py``
(plan 4.0 commit 0a) against the new code. Deliberate changes (plan, "Bewusste
Verhaltensänderungen" 2a): the temp is ``.{stem}.{token}.tmp{suffix}`` and it is removed
after a failure instead of left behind. All files live in ``tmp_path``.
"""

from __future__ import annotations

import logging
import os
import sys

import pytest

from bw_gui.files import _platform_ops
from bw_gui.files.errors import FileAlreadyExistsError, FileLockedError, FileReadOnlyError
from bw_gui.files.write import (
    OnExisting,
    atomic_output_path,
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_text,
    bytes_writer,
    open_append_stream,
    temp_name_for,
)

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows-Sperren")


def _names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_text_keeps_lf_and_creates_the_parent(tmp_path):
    target = tmp_path / "sub" / "datei.md"
    atomic_write_text(target, "---\nx: 1\n---\n\nText\n")
    assert target.read_bytes() == b"---\nx: 1\n---\n\nText\n"
    assert _names(tmp_path / "sub") == ["datei.md"]


def test_text_is_utf8_without_bom_and_keeps_crlf_as_given(tmp_path):
    target = tmp_path / "datei.txt"
    atomic_write_text(target, "Äpfel\r\nß")
    assert target.read_bytes() == "Äpfel\r\nß".encode()


def test_text_replaces_an_existing_target_without_leftovers(tmp_path):
    target = tmp_path / "datei.md"
    target.write_bytes(b"alt")
    atomic_write_text(target, "neu")
    assert target.read_bytes() == b"neu"
    assert _names(tmp_path) == ["datei.md"]


def test_json_golden_bytes(tmp_path):
    target = tmp_path / "einstellungen.json"
    atomic_write_json(target, {"zweiter": "Ä", "erster": [1, {"x": None}]})
    assert target.read_bytes() == (
        '{\n  "zweiter": "Ä",\n  "erster": [\n    1,\n    {\n      "x": null\n    }\n  ]\n}'
    ).encode()


def test_non_text_is_a_type_error_and_leaves_nothing(tmp_path):
    target = tmp_path / "datei.md"
    target.write_bytes(b"alt")
    with pytest.raises(TypeError):
        atomic_write_text(target, 123)  # type: ignore[arg-type]
    assert target.read_bytes() == b"alt"
    assert _names(tmp_path) == ["datei.md"]


@pytest.mark.parametrize(("name", "expected_end"), [("blatt.pdf", ".tmp.pdf"), ("ohne_endung", ".tmp")])
def test_temp_is_a_hidden_sibling_with_the_suffix_last(tmp_path, name, expected_end):
    temp = temp_name_for(tmp_path / name, "abcd1234")
    assert temp.parent == tmp_path
    assert temp.name == f".{(tmp_path / name).stem}.abcd1234{expected_end}"


def test_output_path_publishes_what_the_writer_wrote(tmp_path):
    target = tmp_path / "bild.png"
    with atomic_output_path(target) as temp:
        assert temp.suffix == ".png" and temp.parent == tmp_path
        temp.write_bytes(b"png")
        assert not target.exists()
    assert target.read_bytes() == b"png"
    assert _names(tmp_path) == ["bild.png"]


def test_failure_in_the_block_keeps_the_target_and_removes_the_temp(tmp_path):
    target = tmp_path / "blatt.pdf"
    target.write_bytes(b"alt")
    with pytest.raises(KeyError):
        with atomic_output_path(target) as temp:
            temp.write_bytes(b"halb")
            raise KeyError("Renderfehler")
    assert target.read_bytes() == b"alt"
    assert _names(tmp_path) == ["blatt.pdf"]


def test_block_without_output_is_a_runtime_error(tmp_path):
    with pytest.raises(RuntimeError):
        with atomic_output_path(tmp_path / "leer.pdf"):
            pass
    assert _names(tmp_path) == []


def test_refuse_never_overwrites(tmp_path):
    target = tmp_path / "datei.txt"
    target.write_bytes(b"alt")
    with pytest.raises(FileAlreadyExistsError) as caught:
        atomic_write_bytes(target, b"neu", on_existing=OnExisting.REFUSE)
    assert isinstance(caught.value.__cause__, FileExistsError)
    assert target.read_bytes() == b"alt"
    assert _names(tmp_path) == ["datei.txt"]


def test_refuse_creates_a_new_file(tmp_path):
    target = tmp_path / "neu.txt"
    atomic_write_bytes(target, b"neu", on_existing=OnExisting.REFUSE)
    assert target.read_bytes() == b"neu"


def test_write_protected_target_stays_protected_and_unchanged(tmp_path):
    target = tmp_path / "schutz.txt"
    target.write_bytes(b"alt")
    _platform_ops.set_readonly(target, True)
    try:
        if sys.platform == "win32":
            with pytest.raises(FileReadOnlyError):
                atomic_write_text(target, "neu")
            assert target.read_bytes() == b"alt"
            assert _platform_ops.is_readonly(target)
            assert _names(tmp_path) == ["schutz.txt"]
    finally:
        _platform_ops.set_readonly(target, False)


@windows_only
def test_open_target_is_reported_as_locked(tmp_path):
    target = tmp_path / "offen.pdf"
    target.write_bytes(b"alt")
    with open(target, "rb"):
        with pytest.raises(FileLockedError):
            atomic_write_bytes(target, b"neu")
    assert target.read_bytes() == b"alt"
    assert _names(tmp_path) == ["offen.pdf"]


def test_temp_is_fsynced_before_publishing(tmp_path, monkeypatch):
    calls = []
    real_fsync = _platform_ops.fsync_file
    monkeypatch.setattr(_platform_ops, "fsync_file", lambda path: calls.append(path) or real_fsync(path))
    atomic_write_bytes(tmp_path / "a.bin", b"x")
    assert len(calls) == 1 and calls[0].name.startswith(".a.")


def test_cleanup_failure_after_a_failure_becomes_a_note(tmp_path, monkeypatch):
    def refuse_remove(path):
        raise PermissionError(13, "gesperrt", str(path))

    monkeypatch.setattr(os, "remove", refuse_remove)
    with pytest.raises(KeyError) as caught:
        with atomic_output_path(tmp_path / "x.pdf") as temp:
            temp.write_bytes(b"halb")
            raise KeyError("Renderfehler")
    assert any("Aufräumen fehlgeschlagen" in note for note in caught.value.__notes__)


def test_append_stream_creates_and_appends_as_given(tmp_path):
    target = tmp_path / "log" / "tag.log"
    with open_append_stream(target) as handle:
        handle.write("a\n")
    with open_append_stream(target) as handle:
        handle.write("b\r\n")
    assert target.read_bytes() == b"a\nb\r\n"


def test_cleanup_after_success_is_only_logged(tmp_path, caplog):
    from bw_gui.files import _cleanup

    def failing():
        raise PermissionError(13, "gesperrt")

    with caplog.at_level(logging.WARNING, logger="bw_gui.files"):
        _cleanup.run_cleanup(failing, what="Test", failure=None)
    assert "Aufräumen fehlgeschlagen (Test)" in caplog.text


def test_bytes_writer_fills_the_temp_it_gets(tmp_path):
    data = bytearray(b"PK\x03\x04 fertig")
    writer = bytes_writer(data)
    data[:] = b"spaeter"  # the bytes are captured when the writer is made
    target = tmp_path / "bilder.zip"
    with atomic_output_path(target) as temp:
        writer(temp)
    assert target.read_bytes() == b"PK\x03\x04 fertig"
    assert [p.name for p in tmp_path.iterdir()] == ["bilder.zip"]


def test_bytes_writer_never_overwrites_and_leaves_oserror_to_the_service(tmp_path):
    existing = tmp_path / "da.zip"
    existing.write_bytes(b"alt")
    with pytest.raises(FileExistsError):
        bytes_writer(b"neu")(existing)
    assert existing.read_bytes() == b"alt"
