"""Reading never blocks writing (Windows delete sharing + POSIX replace) and short locks are retried.

Spike 2026-12-22 (``_platform_share`` docstring). Only ``tmp_path`` files.
"""

from __future__ import annotations

import sys

import pytest

from bw_gui.files import (
    FileLockedError,
    FileReadOnlyError,
    OnExisting,
    atomic_write_bytes,
    copy_file,
    delete_file,
    move,
    read_bytes,
)
from bw_gui.files import _lock_retry, _platform_ops, _platform_share

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Freigaben und Sperren gibt es nur unter Windows")


@pytest.fixture(autouse=True)
def _no_retry_wait(monkeypatch):
    monkeypatch.setattr(_lock_retry, "LOCK_RETRY_DELAY_SECONDS", 0)


@pytest.fixture
def target(tmp_path):
    path = tmp_path / "Bert.pdf"
    path.write_bytes(b"alt" * 1000)
    return path


def test_read_bytes_reads_the_whole_file(target):
    assert read_bytes(target) == b"alt" * 1000


@windows_only
@pytest.mark.parametrize(
    "operation",
    [
        lambda path: atomic_write_bytes(path, b"neu"),
        lambda path: move(path, path.with_name("Anders.pdf")),
        lambda path: move(path.with_name("neu.pdf"), path, on_existing=OnExisting.REPLACE),
        lambda path: delete_file(path),
    ],
    ids=["atomic_write", "move", "move_replace", "delete"],
)
def test_an_open_reader_never_blocks_writing(target, operation):
    target.with_name("neu.pdf").write_bytes(b"neu")
    with _platform_share.open_for_reading(target) as reader:
        start = reader.read(3)
        assert not _platform_ops.is_locked(target)  # a reader with delete sharing is no lock
        operation(target)
        rest = reader.read()
    assert start + rest == b"alt" * 1000  # the reader finishes the old content
    assert not target.exists() or target.read_bytes() == b"neu"


@windows_only
def test_a_reader_without_delete_sharing_is_a_lock_that_is_retried(target, monkeypatch):
    calls = []
    real = _platform_share.replace_file
    monkeypatch.setattr(_platform_share, "replace_file", lambda src, dst: calls.append(dst) or real(src, dst))
    with open(target, "rb"):  # e.g. another program, or Python's own open()
        assert _platform_ops.is_locked(target)
        with pytest.raises(FileLockedError):
            atomic_write_bytes(target, b"neu")
    assert len(calls) == _lock_retry.LOCK_RETRY_ATTEMPTS
    assert target.read_bytes() == b"alt" * 1000
    assert [p.name for p in target.parent.iterdir()] == ["Bert.pdf"]


@windows_only
def test_a_short_lock_is_outlasted(target, monkeypatch):
    calls = []
    real = _platform_share.replace_file

    def released_on_third_try(src, dst):
        calls.append(dst)
        if len(calls) < 3:
            raise OSError(13, "gesperrt", str(dst), 32)
        real(src, dst)

    monkeypatch.setattr(_platform_share, "replace_file", released_on_third_try)
    atomic_write_bytes(target, b"neu")
    assert target.read_bytes() == b"neu" and len(calls) == 3


@windows_only
def test_delete_retries_a_lock_and_then_reports_it(target):
    with open(target, "rb"):
        with pytest.raises(FileLockedError):
            delete_file(target)
    assert target.exists()


@windows_only
def test_write_protection_is_not_retried(target, monkeypatch):
    calls = []
    real = _platform_share.replace_file
    monkeypatch.setattr(_platform_share, "replace_file", lambda src, dst: calls.append(dst) or real(src, dst))
    _platform_ops.set_readonly(target, True)
    try:
        with pytest.raises(FileReadOnlyError):
            atomic_write_bytes(target, b"neu")
    finally:
        _platform_ops.set_readonly(target, False)
    assert len(calls) == 1 and target.read_bytes() == b"alt" * 1000


@windows_only
def test_file_system_without_posix_rename_falls_back_to_os_replace(target, monkeypatch):
    monkeypatch.setattr(_platform_share, "_posix_rename", lambda src, dst: 87)  # ERROR_INVALID_PARAMETER (FAT, some shares)
    atomic_write_bytes(target, b"neu")
    assert target.read_bytes() == b"neu"


@windows_only
def test_other_posix_rename_errors_are_raised_as_os_errors(target, monkeypatch):
    source = target.with_name("neu.pdf")
    source.write_bytes(b"neu")
    monkeypatch.setattr(_platform_share, "_posix_rename", lambda src, dst: 17)  # ERROR_NOT_SAME_DEVICE
    with pytest.raises(OSError) as info:
        _platform_share.replace_file(source, target)
    assert info.value.winerror == 17 and info.value.filename == str(target)


def test_replace_changes_only_the_case_of_a_name(tmp_path):
    lower = tmp_path / "anna.pdf"
    lower.write_bytes(b"x")
    move(lower, tmp_path / "Anna.pdf", on_existing=OnExisting.REPLACE)
    assert [p.name for p in tmp_path.iterdir()] == ["Anna.pdf"]


@windows_only
def test_copy_reads_the_source_with_delete_sharing(target, monkeypatch):
    copies = target.parent / "kopien"
    seen = []
    real_open = _platform_share.open_for_reading

    def recording(path):
        seen.append(path)
        return real_open(path)

    monkeypatch.setattr(_platform_share, "open_for_reading", recording)
    copy_file(target, copies / "Bert.pdf", on_existing=OnExisting.REFUSE)
    assert seen == [target] and (copies / "Bert.pdf").read_bytes() == b"alt" * 1000


def test_reading_a_folder_or_a_missing_file_raises_file_service_errors(tmp_path):
    from bw_gui.files import FileMissingError, FileServiceError

    with pytest.raises(FileMissingError):
        read_bytes(tmp_path / "fehlt.pdf")
    with pytest.raises(FileServiceError):
        read_bytes(tmp_path)
