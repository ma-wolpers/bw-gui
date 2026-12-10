"""``bw_gui.files.errors``: the error classes and the one ``OSError`` translation.

Read-only vs. locked: both give WinError 5 on Windows (spike 2026-12-10); the
translation tells them apart by the file's write protection, never by the code alone.
All files live in ``tmp_path``.
"""

from __future__ import annotations

import errno
import sys

import pytest

from bw_gui.files import _platform_ops
from bw_gui.files.errors import (
    FileAccessError,
    FileLockedError,
    FileMissingError,
    FileReadOnlyError,
    FileServiceError,
    to_file_service_error,
)

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows-Sperren")


def _winerror(code: int) -> OSError:
    error = PermissionError(errno.EACCES, "Zugriff verweigert")
    error.winerror = code
    return error


def test_file_service_errors_are_no_oserrors():
    """An ``except OSError`` in app code must not swallow them by accident."""
    assert not issubclass(FileServiceError, OSError)
    assert issubclass(FileLockedError, FileAccessError)
    assert issubclass(FileReadOnlyError, FileAccessError)


def test_error_keeps_the_path_and_a_message_naming_the_file(tmp_path):
    error = FileMissingError("Die Datei „x.pdf“ wurde nicht gefunden.", path=tmp_path / "x.pdf")
    assert error.path == tmp_path / "x.pdf"
    assert "x.pdf" in str(error)
    assert FileServiceError("ohne Pfad").path is None


def test_missing_file_becomes_file_missing_error(tmp_path):
    target = tmp_path / "fehlt.pdf"
    result = to_file_service_error(FileNotFoundError(errno.ENOENT, "nicht da"), target)
    assert type(result) is FileMissingError
    assert result.path == target
    assert "„fehlt.pdf“" in str(result)


def test_access_denied_on_a_read_only_file_is_reported_as_write_protected(tmp_path):
    target = tmp_path / "schutz.pdf"
    target.write_bytes(b"x")
    _platform_ops.set_readonly(target, True)
    try:
        result = to_file_service_error(_winerror(5), target)
    finally:
        _platform_ops.set_readonly(target, False)
    assert type(result) is FileReadOnlyError
    assert "schreibgeschützt" in str(result)


@pytest.mark.parametrize("code", [32, 33])
def test_sharing_violations_are_locks(tmp_path, code):
    target = tmp_path / "offen.pdf"
    target.write_bytes(b"x")
    result = to_file_service_error(_winerror(code), target)
    assert type(result) is FileLockedError
    assert "anderen Programm geöffnet" in str(result)


@windows_only
def test_access_denied_on_an_open_writable_file_is_a_lock(tmp_path):
    target = tmp_path / "offen.pdf"
    target.write_bytes(b"x")
    with open(target, "rb"):
        result = to_file_service_error(_winerror(5), target)
    assert type(result) is FileLockedError


def test_access_denied_on_a_free_writable_file_is_plain_access_error(tmp_path):
    target = tmp_path / "frei.pdf"
    target.write_bytes(b"x")
    result = to_file_service_error(_winerror(5), target)
    assert type(result) is FileAccessError
    assert "Kein Zugriff" in str(result)


def test_other_oserrors_become_the_base_class(tmp_path):
    result = to_file_service_error(OSError(errno.ENOSPC, "Kein Platz"), tmp_path / "voll.pdf")
    assert type(result) is FileServiceError
    assert "Kein Platz" in str(result)


def test_translation_is_raised_from_the_oserror(tmp_path):
    """Callers raise ``from error`` so the original stays the cause."""
    original = FileNotFoundError(errno.ENOENT, "nicht da")
    with pytest.raises(FileMissingError) as caught:
        raise to_file_service_error(original, tmp_path / "x") from original
    assert caught.value.__cause__ is original
