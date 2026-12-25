"""Public metadata layer ``bw_gui.files.metadata``: status as data, error translation.

The primitives underneath are characterised in ``test_files_platform_ops.py``; here only
what the public functions add. All files live in ``tmp_path``.
"""

from __future__ import annotations

import os
import sys

import pytest

from bw_gui.files import (
    FileAlreadyExistsError,
    FileMissingError,
    create_new_file,
    file_status,
    flush_file,
    set_creation_time,
    set_readonly,
    set_times,
    transfer_attributes,
)
from bw_gui.files import metadata

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows attributes/NTFS")


def test_file_status_matches_os_stat(tmp_path):
    path = tmp_path / "datei.txt"
    path.write_bytes(b"12345")
    result = os.stat(path)

    status = file_status(path)

    assert (status.size, status.mtime_ns, status.atime_ns) == (5, result.st_mtime_ns, result.st_atime_ns)
    assert (status.dev, status.ino) == (result.st_dev, result.st_ino)
    assert status.path == path and not status.is_dir and not status.readonly
    assert not status.is_link_or_reparse and not status.hidden and not status.is_cloud_placeholder


def test_file_status_of_a_folder_and_of_a_missing_path(tmp_path):
    assert file_status(tmp_path).is_dir
    with pytest.raises(FileMissingError):
        file_status(tmp_path / "fehlt.txt")


def test_readonly_and_hidden_come_from_the_same_stat(tmp_path):
    path = tmp_path / ".versteckt"
    path.write_bytes(b"x")
    set_readonly(path, True)
    try:
        status = file_status(path)
    finally:
        set_readonly(path, False)
    assert status.readonly and status.hidden


def test_same_file_needs_a_known_file_id(tmp_path):
    original = tmp_path / "a.txt"
    original.write_bytes(b"x")
    link = tmp_path / "link.txt"
    os.link(original, link)
    copy = tmp_path / "kopie.txt"
    copy.write_bytes(b"x")

    assert file_status(original).same_file_as(file_status(link))
    assert not file_status(original).same_file_as(file_status(copy))
    unknown = metadata.FileStatus(original, 1, 0, 0, None, 0, 0, 0, False, False, False)
    assert not unknown.same_file_as(unknown)


def test_cloud_placeholder_attributes(tmp_path):
    status = metadata.FileStatus(tmp_path / "x", 1, 0, 0, None, 0, 1, metadata.FILE_ATTRIBUTE_OFFLINE, False, False, False)
    assert status.is_cloud_placeholder


def test_create_new_file_writes_exclusively_and_reports_its_status(tmp_path):
    path = tmp_path / "neu.bin"

    status = create_new_file(path, b"12345")

    assert path.read_bytes() == b"12345"
    assert status.size == 5 and status.mtime_ns == os.stat(path).st_mtime_ns
    with pytest.raises(FileAlreadyExistsError):
        create_new_file(path, b"anders")
    assert path.read_bytes() == b"12345"


def test_create_new_file_in_a_missing_folder_is_a_missing_error(tmp_path):
    with pytest.raises(FileMissingError):
        create_new_file(tmp_path / "fehlt" / "neu.bin", b"x")


def test_set_times_and_flush(tmp_path):
    path = tmp_path / "zeit.txt"
    path.write_bytes(b"x")
    mtime = 1_700_000_000_123_456_700

    set_times(path, atime_ns=1_600_000_000_000_000_000, mtime_ns=mtime)
    flush_file(path)

    assert file_status(path).mtime_ns == mtime


def test_missing_files_raise_file_service_errors(tmp_path):
    missing = tmp_path / "fehlt.txt"
    with pytest.raises(FileMissingError):
        set_times(missing, atime_ns=0, mtime_ns=0)
    with pytest.raises(FileMissingError):
        flush_file(missing)


@windows_only
def test_transfer_attributes_and_creation_time(tmp_path):
    path = tmp_path / "datei.txt"
    path.write_bytes(b"x")
    creation = 1_500_000_000_987_654_300

    assert transfer_attributes(path, metadata._platform_ops.FILE_ATTRIBUTE_HIDDEN) is True
    assert set_creation_time(path, creation) is True

    status = file_status(path)
    assert status.hidden and status.birthtime_ns == creation
    with pytest.raises(FileMissingError):
        transfer_attributes(tmp_path / "fehlt.txt", 0)


def test_set_creation_time_never_raises_for_a_missing_file(tmp_path):
    assert set_creation_time(tmp_path / "fehlt.txt", None) is True
    assert set_creation_time(tmp_path / "fehlt.txt", 1) is False
