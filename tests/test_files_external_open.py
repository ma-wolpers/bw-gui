"""``bw_gui.files._external_open``: opening files and folders, never for real in tests.

The live behaviour (``os.startfile`` returns at once, Explorer selects the file) is
covered by the opt-in ``tests/live/test_live_open.py``; here a ``RecordingOpener`` or
the test safety net stands in. All files live in ``tmp_path``.
"""

from __future__ import annotations

import pytest

from bw_gui.files import _external_open, context
from bw_gui.files._external_open import (
    open_folder,
    open_with_default_app,
    reveal_command,
    reveal_in_file_manager,
)
from bw_gui.files.errors import ExternalOpenError, FileMissingError
from bw_gui.testing.external_open import RecordingOpener


@pytest.fixture(autouse=True)
def _fresh_context():
    context.reset_app_context()
    yield
    context.reset_app_context()


@pytest.fixture
def recorder():
    opener = RecordingOpener()
    context.configure_app("Testprogramm", ["pdf"], external_opener=opener)
    return opener


def test_reveal_command_is_the_spike_verified_string_form(tmp_path):
    path = tmp_path / "Ordner mit Leerzeichen (1)" / "Blatt [neu].pdf"
    assert reveal_command(path) == f'explorer /select,"{path}"'


def test_actions_go_to_the_configured_opener(tmp_path, recorder):
    pdf = tmp_path / "blatt.pdf"
    pdf.write_bytes(b"%PDF")
    open_with_default_app(pdf)
    open_folder(tmp_path)
    reveal_in_file_manager(pdf)
    assert recorder.calls == [("open_document", pdf), ("open_folder", tmp_path), ("reveal", pdf)]


def test_missing_targets_are_reported_before_anything_opens(tmp_path, recorder):
    with pytest.raises(FileMissingError):
        open_with_default_app(tmp_path / "fehlt.pdf")
    with pytest.raises(FileMissingError):
        reveal_in_file_manager(tmp_path / "fehlt.pdf")
    with pytest.raises(FileMissingError):
        open_folder(tmp_path / "fehlt")
    (tmp_path / "datei.txt").write_bytes(b"")
    with pytest.raises(FileMissingError):
        open_folder(tmp_path / "datei.txt")
    assert recorder.calls == []


def test_system_errors_become_external_open_errors(tmp_path):
    class Failing:
        def open_document(self, path):
            raise OSError(1155, "Keine Anwendung zugeordnet")

    context.configure_app("Testprogramm", ["pdf"], external_opener=Failing())
    pdf = tmp_path / "x.unbekannt"
    pdf.write_bytes(b"")
    with pytest.raises(ExternalOpenError) as caught:
        open_with_default_app(pdf)
    assert isinstance(caught.value.__cause__, OSError)
    assert "x.unbekannt" in str(caught.value)


def test_safety_net_blocks_the_real_opener_without_configuration(tmp_path):
    pdf = tmp_path / "blatt.pdf"
    pdf.write_bytes(b"%PDF")
    with pytest.raises(RuntimeError, match="RecordingOpener"):
        open_with_default_app(pdf)
    with pytest.raises(RuntimeError, match="RecordingOpener"):
        reveal_in_file_manager(pdf)


def test_system_opener_reveal_uses_the_string_command_on_windows(tmp_path, monkeypatch):
    launched = []
    monkeypatch.setattr(_external_open, "_launch", launched.append)
    monkeypatch.setattr(_external_open.sys, "platform", "win32")
    _external_open.SystemOpener().reveal(tmp_path / "a b.pdf")
    assert launched == [f'explorer /select,"{tmp_path / "a b.pdf"}"']
