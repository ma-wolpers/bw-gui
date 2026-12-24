"""``bw_gui.files.ops`` and ``bw_gui.files.query``. All files live in ``tmp_path``.

``ops``: nothing is overwritten unless ``REPLACE`` is asked for; ``copy_file`` keeps
times (whole NTFS ticks) and only applies mode bits on request.
``query``: ``list_entries`` takes size, time and hidden flag from the listing itself.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from bw_gui.files import _platform_ops, _platform_share
from bw_gui.files.errors import FileAlreadyExistsError, FileMissingError, FileServiceError
from bw_gui.files.ops import copy_file, delete_empty_dir, delete_file, delete_tree, ensure_dir, move
from bw_gui.files.query import exists, file_entry, find_files, is_dir, is_file, list_entries, real_path, same_file
from bw_gui.files.write import OnExisting

_TICK = 100


def _names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_ensure_dir_creates_parents_and_returns_the_path(tmp_path):
    assert ensure_dir(tmp_path / "a" / "b") == tmp_path / "a" / "b"
    assert (tmp_path / "a" / "b").is_dir()
    ensure_dir(tmp_path / "a" / "b")  # second call is fine


def test_delete_file_and_missing_ok(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes(b"x")
    delete_file(path)
    assert not path.exists()
    with pytest.raises(FileMissingError):
        delete_file(path)
    delete_file(path, missing_ok=True)


def test_delete_empty_dir_removes_only_an_empty_folder(tmp_path):
    """Empty -> removed (True); with content -> stays untouched (False); missing -> error unless missing_ok."""
    empty = ensure_dir(tmp_path / "leer")
    full = ensure_dir(tmp_path / "voll")
    (full / "rest.pdf").write_bytes(b"x")

    assert delete_empty_dir(empty) is True and not empty.exists()
    assert delete_empty_dir(full) is False
    assert (full / "rest.pdf").read_bytes() == b"x"
    with pytest.raises(FileMissingError):
        delete_empty_dir(tmp_path / "fehlt")
    assert delete_empty_dir(tmp_path / "fehlt", missing_ok=True) is False


def test_delete_empty_dir_refuses_a_file(tmp_path):
    """A file is no folder: FileServiceError, the file stays."""
    file = tmp_path / "datei.txt"
    file.write_text("x", encoding="utf-8")
    with pytest.raises(FileServiceError):
        delete_empty_dir(file)
    assert file.exists()


def test_delete_tree_removes_everything(tmp_path):
    (tmp_path / "d" / "e").mkdir(parents=True)
    (tmp_path / "d" / "e" / "f.txt").write_bytes(b"x")
    delete_tree(tmp_path / "d")
    assert _names(tmp_path) == []
    with pytest.raises(FileMissingError):
        delete_tree(tmp_path / "d")
    delete_tree(tmp_path / "d", missing_ok=True)


def test_move_refuses_by_default_and_keeps_both(tmp_path):
    src, dst = tmp_path / "a.txt", tmp_path / "b.txt"
    src.write_bytes(b"neu")
    dst.write_bytes(b"alt")
    with pytest.raises(FileAlreadyExistsError):
        move(src, dst)
    assert src.read_bytes() == b"neu" and dst.read_bytes() == b"alt"


def test_move_replace_must_be_asked_for(tmp_path):
    src, dst = tmp_path / "a.txt", tmp_path / "b.txt"
    src.write_bytes(b"neu")
    dst.write_bytes(b"alt")
    move(src, dst, on_existing=OnExisting.REPLACE)
    assert _names(tmp_path) == ["b.txt"]
    assert dst.read_bytes() == b"neu"


def test_move_creates_the_target_folder_and_moves_folders(tmp_path):
    (tmp_path / "einheit").mkdir()
    (tmp_path / "einheit" / "stunde.md").write_bytes(b"x")
    move(tmp_path / "einheit", tmp_path / "2026" / "einheit")
    assert (tmp_path / "2026" / "einheit" / "stunde.md").read_bytes() == b"x"
    assert not (tmp_path / "einheit").exists()


def test_move_refuses_onto_an_existing_folder(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    with pytest.raises(FileAlreadyExistsError):
        move(tmp_path / "a", tmp_path / "b")
    assert (tmp_path / "a").is_dir()


def test_move_of_a_missing_source_names_the_source(tmp_path):
    with pytest.raises(FileMissingError) as caught:
        move(tmp_path / "fehlt.txt", tmp_path / "ziel.txt")
    assert caught.value.path == tmp_path / "fehlt.txt"


def test_copy_file_keeps_content_and_times_and_honours_refuse(tmp_path):
    src = tmp_path / "quelle.pdf"
    src.write_bytes(b"%PDF")
    mtime = 1_700_000_000_123_456_700
    _platform_ops.set_times(src, 1_600_000_000_000_000_000, mtime)
    dst = tmp_path / "kopie" / "ziel.pdf"

    copy_file(src, dst, on_existing=OnExisting.REFUSE)

    assert dst.read_bytes() == b"%PDF"
    assert os.stat(dst).st_mtime_ns == mtime // _TICK * _TICK
    assert _names(dst.parent) == ["ziel.pdf"]
    with pytest.raises(FileAlreadyExistsError):
        copy_file(src, dst, on_existing=OnExisting.REFUSE)
    assert _names(dst.parent) == ["ziel.pdf"]


def test_copy_file_has_no_default_overwrite_policy(tmp_path):
    (tmp_path / "a").write_bytes(b"x")
    with pytest.raises(TypeError):
        copy_file(tmp_path / "a", tmp_path / "b")  # type: ignore[call-arg]


def test_copy_file_applies_metadata_to_the_temp_before_publishing(tmp_path, monkeypatch):
    """Rev. 7: utime/chmod hit the temp, then replace; nothing touches the target afterwards."""
    src = tmp_path / "quelle.txt"
    src.write_bytes(b"x")
    dst = tmp_path / "ziel.txt"
    dst.write_bytes(b"alt")
    calls = []
    for module, name in ((os, "utime"), (os, "chmod"), (_platform_share, "replace_file")):
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda *a, _n=name, _r=real, **k: calls.append((_n, Path(a[0]).name)) or _r(*a, **k))

    copy_file(src, dst, on_existing=OnExisting.REPLACE)

    assert [name for name, _ in calls] == ["utime", "chmod", "replace_file"]
    assert all(target.startswith(".ziel.") for name, target in calls)
    assert dst.read_bytes() == b"x"


def test_copy_file_publishes_a_write_protected_copy(tmp_path):
    src = tmp_path / "schutz.txt"
    src.write_bytes(b"x")
    _platform_ops.set_readonly(src, True)
    try:
        copy_file(src, tmp_path / "mit.txt", on_existing=OnExisting.REFUSE)
        copy_file(src, tmp_path / "ohne.txt", on_existing=OnExisting.REFUSE, preserve_metadata=False)
        assert _platform_ops.is_readonly(tmp_path / "mit.txt")
        assert not _platform_ops.is_readonly(tmp_path / "ohne.txt")
    finally:
        for name in ("schutz.txt", "mit.txt"):
            _platform_ops.set_readonly(tmp_path / name, False)


def test_failed_publish_removes_even_a_write_protected_temp(tmp_path):
    src = tmp_path / "schutz.txt"
    src.write_bytes(b"neu")
    dst = tmp_path / "ziel.txt"
    dst.write_bytes(b"alt")
    _platform_ops.set_readonly(src, True)
    try:
        with pytest.raises(FileAlreadyExistsError) as caught:
            copy_file(src, dst, on_existing=OnExisting.REFUSE)
        assert not getattr(caught.value, "__notes__", [])
    finally:
        _platform_ops.set_readonly(src, False)
    assert _names(tmp_path) == ["schutz.txt", "ziel.txt"]
    assert dst.read_bytes() == b"alt"


def test_copy_of_a_missing_source_leaves_nothing(tmp_path):
    with pytest.raises(FileMissingError):
        copy_file(tmp_path / "fehlt.txt", tmp_path / "ziel.txt", on_existing=OnExisting.REFUSE)
    assert _names(tmp_path) == []


def test_simple_questions(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "f.txt").write_bytes(b"x")
    assert exists(tmp_path / "d") and is_dir(tmp_path / "d") and not is_file(tmp_path / "d")
    assert is_file(tmp_path / "f.txt") and not exists(tmp_path / "nein")


def test_list_entries_sorted_with_size_time_and_hidden(tmp_path):
    (tmp_path / "b.txt").write_bytes(b"12345")
    (tmp_path / "A").mkdir()
    (tmp_path / ".versteckt").write_bytes(b"")
    entries = list_entries(tmp_path)
    assert [entry.name for entry in entries] == [".versteckt", "A", "b.txt"]
    by_name = {entry.name: entry for entry in entries}
    assert by_name["b.txt"].size == 5 and not by_name["b.txt"].is_dir
    assert by_name["b.txt"].mtime_ns == os.stat(tmp_path / "b.txt").st_mtime_ns
    assert by_name["b.txt"].ctime_ns == os.stat(tmp_path / "b.txt").st_ctime_ns
    assert by_name["A"].is_dir and by_name["A"].size == 0
    assert by_name[".versteckt"].hidden
    assert [entry.name for entry in list_entries(tmp_path, include_hidden=False)] == ["A", "b.txt"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Attribut HIDDEN")
def test_list_entries_sees_the_windows_hidden_attribute(tmp_path):
    path = tmp_path / "fortschritt.json"
    path.write_bytes(b"{}")
    _platform_ops.set_hidden(path, True)
    assert list_entries(tmp_path)[0].hidden


def test_list_entries_of_a_missing_folder(tmp_path):
    with pytest.raises(FileMissingError):
        list_entries(tmp_path / "fehlt")


def test_file_entry_and_find_files(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.pdf").write_bytes(b"x")
    (tmp_path / "sub" / "b.pdf").write_bytes(b"xy")
    (tmp_path / "c.txt").write_bytes(b"")
    assert file_entry(tmp_path / "fehlt") is None
    assert file_entry(tmp_path / "sub" / "b.pdf").size == 2
    assert find_files(tmp_path, "*.pdf") == [tmp_path / "a.pdf"]
    assert find_files(tmp_path, "*.pdf", recursive=True) == [tmp_path / "a.pdf", tmp_path / "sub" / "b.pdf"]
    assert find_files(tmp_path / "fehlt") == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows attributes")
def test_set_hidden_sets_and_clears_the_attribute(tmp_path):
    from bw_gui.files.ops import set_hidden

    path = tmp_path / "log.json"  # no leading dot: that alone counts as hidden
    path.write_bytes(b"{}")
    assert set_hidden(path) is True
    assert file_entry(path).hidden is True
    assert set_hidden(path, False) is True
    assert file_entry(path).hidden is False


def test_set_hidden_on_a_missing_file_is_a_file_service_error(tmp_path):
    from bw_gui.files.ops import set_hidden

    if sys.platform != "win32":
        pytest.skip("POSIX: no-op without checking the file")
    with pytest.raises(FileMissingError):
        set_hidden(tmp_path / "missing.json")


def test_set_readonly_is_explicit_and_reversible(tmp_path):
    from bw_gui.files.errors import FileReadOnlyError
    from bw_gui.files.ops import set_readonly
    from bw_gui.files.write import atomic_write_text

    path = tmp_path / "log.json"
    path.write_bytes(b"alt")
    set_readonly(path, True)
    with pytest.raises(FileReadOnlyError):
        atomic_write_text(path, "neu")  # files never lifts the protection itself
    assert path.read_bytes() == b"alt"
    set_readonly(path, False)
    atomic_write_text(path, "neu")
    assert path.read_bytes() == b"neu"


def test_set_readonly_on_a_missing_file_is_a_file_service_error(tmp_path):
    from bw_gui.files.ops import set_readonly

    with pytest.raises(FileMissingError):
        set_readonly(tmp_path / "missing.json", False)


def test_empty_string_is_no_path_not_the_current_folder(tmp_path, monkeypatch):
    """``Path("")`` is ``.``; ``os.path`` says "nothing there" and so does ``files.query``."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "liegt.txt").write_bytes(b"")

    assert not exists("") and not is_dir("") and not is_file("")
    assert file_entry("") is None
    assert find_files("") == []
    with pytest.raises(FileMissingError):
        list_entries("")
    with pytest.raises(ValueError):
        real_path("")
    assert is_dir(str(tmp_path)) and exists(str(tmp_path / "liegt.txt"))  # non-empty strings work


def test_real_path_normalises_and_keeps_missing_parts(tmp_path):
    (tmp_path / "Ordner").mkdir()

    assert real_path(tmp_path / "Ordner" / ".." / "Ordner") == (tmp_path / "Ordner").resolve()
    assert real_path(tmp_path / "noch_nicht" / "da.txt") == (tmp_path / "noch_nicht" / "da.txt").resolve()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows: Gross-/Kleinschreibung egal")
def test_real_path_gives_one_spelling_for_one_file(tmp_path):
    (tmp_path / "Bild.PNG").write_bytes(b"")

    assert real_path(tmp_path / "bild.png") == real_path(tmp_path / "Bild.PNG")


def test_same_file_compares_objects_and_is_false_for_missing(tmp_path):
    (tmp_path / "Ordner").mkdir()
    (tmp_path / "a.pdf").write_bytes(b"x")
    (tmp_path / "b.pdf").write_bytes(b"x")

    assert same_file(tmp_path / "Ordner" / ".." / "a.pdf", tmp_path / "a.pdf")
    assert not same_file(tmp_path / "a.pdf", tmp_path / "b.pdf")
    assert not same_file(tmp_path / "a.pdf", tmp_path / "fehlt.pdf")
    assert not same_file("", tmp_path / "a.pdf")
    if sys.platform == "win32":
        assert same_file(tmp_path / "ordner", tmp_path / "Ordner")  # case-only spelling
