"""``bw_gui.files`` reading, ``AppPaths`` and temp folders.

``AppPaths`` repeats Kursplaner's characterization (plan 4.0 commit 0a); ``APPDATA`` is
redirected to ``tmp_path``, the real user data folder is never touched. Reading checks
that a default comes back only for the categories named in ``tolerate``.
"""

from __future__ import annotations

import os

import pytest

from bw_gui.files import _platform_share
from bw_gui.files import read as files_read
from bw_gui.files.errors import FileAccessError, FileMissingError, FileParseError
from bw_gui.files.paths import AppPaths
from bw_gui.files.temp import scratch_dir, scratch_file

# --- reading -------------------------------------------------------------------------


def test_read_text_uses_universal_newlines(tmp_path):
    path = tmp_path / "a.txt"
    path.write_bytes("Ä\r\nb\rc\n".encode())
    assert files_read.read_text(path) == "Ä\nb\nc\n"
    assert files_read.read_bytes(path) == "Ä\r\nb\rc\n".encode()


def test_missing_file_raises_file_missing_error(tmp_path):
    with pytest.raises(FileMissingError):
        files_read.read_bytes(tmp_path / "fehlt.txt")


def test_undecodable_text_and_bad_json_are_parse_errors(tmp_path):
    (tmp_path / "bin.txt").write_bytes(b"\xff\xfe\x00")
    (tmp_path / "kaputt.json").write_text("{", encoding="utf-8")
    with pytest.raises(FileParseError):
        files_read.read_text(tmp_path / "bin.txt")
    with pytest.raises(FileParseError):
        files_read.read_json(tmp_path / "kaputt.json")


def test_read_parsed_converts_only_the_named_parse_errors(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("x", encoding="utf-8")

    def bad_parse(text):
        raise KeyError("kopf")

    with pytest.raises(FileParseError):
        files_read.read_parsed(path, bad_parse, parse_errors=(KeyError,))
    with pytest.raises(KeyError):
        files_read.read_parsed(path, bad_parse, parse_errors=(ValueError,))


@pytest.mark.parametrize(
    ("setup", "tolerate", "expect_default"),
    [
        ("missing", {"missing"}, True),
        ("missing", {"invalid"}, False),
        ("invalid", {"invalid"}, True),
        ("invalid", {"missing"}, False),
        ("valid", {"missing", "invalid"}, False),
    ],
)
def test_json_or_default_tolerates_only_what_is_named(tmp_path, setup, tolerate, expect_default):
    path = tmp_path / "e.json"
    if setup == "invalid":
        path.write_text("{", encoding="utf-8")
    elif setup == "valid":
        path.write_text('{"a": 1}', encoding="utf-8")
    if expect_default:
        assert files_read.read_json_or_default(path, {"default": True}, tolerate=tolerate) == {"default": True}
    elif setup == "valid":
        assert files_read.read_json_or_default(path, {}, tolerate=tolerate) == {"a": 1}
    else:
        with pytest.raises((FileMissingError, FileParseError)):
            files_read.read_json_or_default(path, {}, tolerate=tolerate)


def test_unreadable_is_its_own_category(tmp_path, monkeypatch):
    path = tmp_path / "a.txt"
    path.write_text("x", encoding="utf-8")

    def denied(_path):
        raise PermissionError(13, "verweigert")

    monkeypatch.setattr(_platform_share, "read_file", denied)
    assert files_read.read_text_or_default(path, None, tolerate={"unreadable"}) is None
    with pytest.raises(FileAccessError):
        files_read.read_text_or_default(path, None, tolerate={"missing", "invalid"})


def test_programming_errors_in_parse_are_never_tolerated(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(AttributeError):
        files_read.read_or_default(
            path, None, tolerate={"missing", "unreadable", "invalid"}, parse=lambda text: text.nope, parse_errors=()
        )


def test_unknown_tolerate_category_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        files_read.read_or_default(tmp_path / "x", None, tolerate={"alles"})  # type: ignore[arg-type]


# --- AppPaths ------------------------------------------------------------------------


def test_discover_uses_appdata_and_creates_the_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    paths = AppPaths.discover("Testprogramm", start_dir=tmp_path)
    assert paths.data_dir == tmp_path / "roaming" / "Testprogramm"
    assert paths.data_dir.is_dir()
    assert paths.portable_root is None


def test_discover_without_ensure_creates_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    paths = AppPaths.discover("Testprogramm", start_dir=tmp_path, ensure=False)
    assert paths.data_dir == tmp_path / "roaming" / "Testprogramm"
    assert not (tmp_path / "roaming").exists()


def test_discover_finds_a_portable_marker_above(tmp_path):
    (tmp_path / ".portable").write_text("", encoding="utf-8")
    start = tmp_path / "a" / "b"
    start.mkdir(parents=True)
    paths = AppPaths.discover("Testprogramm", start_dir=start)
    assert paths.portable_root == tmp_path
    assert paths.data_dir == tmp_path / ".appdata" / "Testprogramm"


def test_discover_falls_back_to_the_home_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setattr("pathlib.Path.home", classmethod(lambda cls: tmp_path))
    paths = AppPaths.discover("TestProgramm", start_dir=tmp_path, ensure=False)
    assert paths.data_dir == tmp_path / ".testprogramm"


def test_discover_rejects_an_empty_name(tmp_path):
    with pytest.raises(ValueError):
        AppPaths.discover("  ", start_dir=tmp_path)


# --- temp ----------------------------------------------------------------------------


def test_scratch_dir_is_removed_after_success_and_failure():
    with scratch_dir() as folder:
        (folder / "a.txt").write_text("x", encoding="utf-8")
    assert not folder.exists()
    with pytest.raises(KeyError):
        with scratch_dir() as failed:
            raise KeyError("x")
    assert not failed.exists()


def test_scratch_file_is_a_free_path_in_its_own_folder():
    with scratch_file("druck", suffix=".pdf") as pdf:
        assert pdf.name == "druck.pdf"
        assert not pdf.exists()
        assert list(pdf.parent.iterdir()) == []
        pdf.write_bytes(b"%PDF")
    assert not pdf.parent.exists()
