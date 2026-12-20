"""``bw_gui.files.process.run_program``: output, exit code, environment, folder, timeout, start errors."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from bw_gui.files import ExternalProgramError, FileServiceError, ProgramTimeoutError, run_program
from bw_gui.files import process as process_module


def _python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_output_and_non_zero_exit_code_are_returned_not_raised():
    result = run_program(_python("import sys; print('aus'); print('fehler', file=sys.stderr); sys.exit(3)"), timeout=30)
    assert result.returncode == 3
    assert result.stdout.strip() == b"aus" and result.stderr.strip() == b"fehler"


def test_environment_and_working_folder(tmp_path):
    result = run_program(
        _python("import os; print(os.environ['BW_PROBE'], os.getcwd())"),
        timeout=30,
        cwd=tmp_path,
        env={**os.environ, "BW_PROBE": "ja"},
    )
    probe, folder = result.stdout.decode().split(maxsplit=1)
    assert probe == "ja" and os.path.samefile(folder.strip(), tmp_path)


def test_timeout_stops_the_program():
    with pytest.raises(ProgramTimeoutError, match="nicht geantwortet") as info:
        run_program(_python("import time; time.sleep(30)"), timeout=0.5)
    assert isinstance(info.value, FileServiceError)


def test_missing_program_is_an_external_program_error(tmp_path):
    with pytest.raises(ExternalProgramError, match="nicht gestartet"):
        run_program([tmp_path / "fehlt.exe"], timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Konsolenfenster")
def test_no_console_window_on_windows(monkeypatch):
    seen = {}

    def _fake_run(command, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(process_module.subprocess, "run", _fake_run)
    run_program(["tool"], timeout=1)
    assert seen["creationflags"] & subprocess.CREATE_NO_WINDOW
    assert seen["stdin"] is subprocess.DEVNULL and seen["env"] is None
