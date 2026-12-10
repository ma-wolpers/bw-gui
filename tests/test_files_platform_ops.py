"""``bw_gui.files._platform_ops``: the primitives moved up from Blattwerk ``fs_ops``.

The first block repeats Blattwerk's characterization (``tests/test_fs_ops_characterization.py``,
plan 4.0 commit 0c) against the moved code, so the behaviour is proven identical; the
rest covers what is new here (``set_hidden``, the lock probe, ``access_failure``).
Time precision is measured, not assumed (NTFS keeps 100 ns). All files live in ``tmp_path``.
"""

from __future__ import annotations

import errno
import os
import sys

import pytest

from bw_gui.files import _platform_ops as ops

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows-Attribute/NTFS")
_NTFS_TICK_NS = 100


def _file(tmp_path, name="datei.txt", data=b"x"):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def test_rename_no_replace_moves_when_the_target_is_free(tmp_path):
    src, dst = _file(tmp_path, "a.txt", b"inhalt"), tmp_path / "b.txt"
    ops.rename_no_replace(src, dst)
    assert not src.exists()
    assert dst.read_bytes() == b"inhalt"


def test_rename_no_replace_never_overwrites_and_leaves_both_files_unchanged(tmp_path):
    src, dst = _file(tmp_path, "a.txt", b"neu"), _file(tmp_path, "b.txt", b"alt")
    with pytest.raises(FileExistsError):
        ops.rename_no_replace(src, dst)
    assert src.read_bytes() == b"neu"
    assert dst.read_bytes() == b"alt"


def test_write_new_file_creates_exclusively_and_returns_its_stat(tmp_path):
    path = tmp_path / "neu.bin"
    result = ops.write_new_file(path, b"12345")
    assert path.read_bytes() == b"12345"
    assert result.st_size == 5
    assert result.st_mtime_ns == os.stat(path).st_mtime_ns
    with pytest.raises(FileExistsError):
        ops.write_new_file(path, b"anders")
    assert path.read_bytes() == b"12345"


def test_fsync_file_keeps_the_content(tmp_path):
    path = _file(tmp_path, data=b"fest")
    ops.fsync_file(path)
    assert path.read_bytes() == b"fest"


def test_set_times_keeps_whole_ticks_exactly(tmp_path):
    path = _file(tmp_path)
    mtime = 1_700_000_000_123_456_700
    ops.set_times(path, 1_600_000_000_000_000_000, mtime)
    assert os.stat(path).st_mtime_ns == mtime


@windows_only
def test_set_times_truncates_below_the_ntfs_tick(tmp_path):
    path = _file(tmp_path)
    mtime = 1_700_000_000_123_456_789
    ops.set_times(path, mtime, mtime)
    assert os.stat(path).st_mtime_ns == mtime // _NTFS_TICK_NS * _NTFS_TICK_NS


def test_set_readonly_round_trip(tmp_path):
    path = _file(tmp_path)
    assert not ops.is_readonly(path)
    ops.set_readonly(path, True)
    try:
        assert ops.is_readonly(path)
        assert ops.readonly_state(path) is True
    finally:
        ops.set_readonly(path, False)
    assert ops.readonly_state(path) is False


def test_readonly_state_of_a_missing_file_is_unknown(tmp_path):
    assert ops.readonly_state(tmp_path / "fehlt.txt") is None


@windows_only
def test_set_windows_attributes_sets_hidden_without_touching_read_only(tmp_path):
    path = _file(tmp_path, "sichtbar.txt")
    assert not ops.is_hidden(path, os.stat(path))
    assert ops.set_windows_attributes(path, ops.FILE_ATTRIBUTE_HIDDEN) is True
    assert ops.is_hidden(path, os.stat(path))
    assert not ops.is_readonly(path)
    assert ops.set_windows_attributes(path, 0) is True
    assert not ops.is_hidden(path, os.stat(path))


@windows_only
def test_set_hidden_round_trip_keeps_archive(tmp_path):
    path = _file(tmp_path, "fortschritt.json")
    archive_before = ops.file_attributes(os.stat(path)) & ops.FILE_ATTRIBUTE_ARCHIVE
    assert ops.set_hidden(path, True) is True
    assert ops.file_attributes(os.stat(path)) & ops.FILE_ATTRIBUTE_HIDDEN
    assert ops.set_hidden(path, False) is True
    attributes = ops.file_attributes(os.stat(path))
    assert not attributes & ops.FILE_ATTRIBUTE_HIDDEN
    assert attributes & ops.FILE_ATTRIBUTE_ARCHIVE == archive_before


def test_dot_names_count_as_hidden_everywhere(tmp_path):
    path = _file(tmp_path, ".versteckt")
    assert ops.is_hidden(path, os.stat(path))


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX-Verhalten")
def test_attributes_and_hidden_are_no_ops_elsewhere(tmp_path):
    path = _file(tmp_path)
    assert ops.set_windows_attributes(path, ops.FILE_ATTRIBUTE_HIDDEN) is True
    assert ops.set_hidden(path, True) is True
    assert ops.file_attributes(os.stat(path)) == 0
    assert ops.is_locked(path) is False


@windows_only
def test_set_creation_time_is_read_back_in_whole_ticks(tmp_path):
    path = _file(tmp_path, "geburt.txt")
    creation = 1_500_000_000_987_654_321
    assert ops.set_creation_time(path, creation) is True
    assert ops.birthtime_ns(os.stat(path)) == creation // _NTFS_TICK_NS * _NTFS_TICK_NS


def test_set_creation_time_with_none_is_a_successful_no_op(tmp_path):
    assert ops.set_creation_time(_file(tmp_path), None) is True


def test_same_inode_tells_hard_links_from_copies(tmp_path):
    original, copy = _file(tmp_path, "a.txt"), _file(tmp_path, "kopie.txt")
    link = tmp_path / "link.txt"
    os.link(original, link)
    assert ops.same_inode(original, link)
    assert not ops.same_inode(original, copy)


def test_regular_files_are_no_reparse_points(tmp_path):
    assert not ops.is_link_or_reparse(_file(tmp_path))


def test_a_missing_file_is_never_locked(tmp_path):
    assert ops.is_locked(tmp_path / "fehlt.pdf") is False


@windows_only
def test_lock_probe_sees_an_open_handle_and_its_release(tmp_path):
    path = _file(tmp_path, "offen.pdf")
    assert ops.is_locked(path) is False
    with open(path, "rb"):
        assert ops.is_locked(path) is True
    assert ops.is_locked(path) is False


def _winerror(code: int) -> OSError:
    error = PermissionError(errno.EACCES, "Zugriff verweigert")
    error.winerror = code
    return error


def test_is_lock_error_knows_the_export_retry_codes():
    assert all(ops.is_lock_error(_winerror(code)) for code in (5, 32, 33))
    assert not ops.is_lock_error(_winerror(2))
    assert not ops.is_lock_error(OSError(errno.ENOSPC, "voll"))


def test_access_failure_classifies_only_access_errors(tmp_path):
    path = _file(tmp_path)
    assert ops.access_failure(OSError(errno.ENOSPC, "voll"), path) is None
    assert ops.access_failure(_winerror(32), path) == "locked"
    assert ops.access_failure(_winerror(5), path) == "denied"
    ops.set_readonly(path, True)
    try:
        assert ops.access_failure(_winerror(5), path) == "readonly"
    finally:
        ops.set_readonly(path, False)
