"""``bw_gui.files.locks``, ``assets`` and ``logs``. All files live in ``tmp_path``.

Locks: the "other process" is a real second Python process holding the lock (byte
locks belong to processes, so a second handle in this process would not prove it).
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from bw_gui.files.assets import AssetRoot
from bw_gui.files.errors import FileMissingError
from bw_gui.files.locks import held_elsewhere, remove_stale, try_acquire
from bw_gui.files.logs import rotating_handler

_HOLD_LOCK = (
    "import sys, time; sys.path.insert(0, sys.argv[2]);"
    "from bw_gui.files.locks import try_acquire;"
    "lock = try_acquire(sys.argv[1]); print('held' if lock else 'busy', flush=True); time.sleep(30)"
)


@pytest.fixture
def other_process_lock(tmp_path):
    """Hold ``app-1.lock`` in a real second process (the protocol is between processes)."""
    import bw_gui

    src = str(Path(bw_gui.__file__).resolve().parents[1])
    path = tmp_path / "locks" / "app-1.lock"
    process = subprocess.Popen(
        [sys.executable, "-c", _HOLD_LOCK, str(path), src], stdout=subprocess.PIPE, text=True
    )
    try:
        assert process.stdout.readline().strip() == "held"
        yield path
    finally:
        process.kill()
        process.wait()


def test_lock_is_taken_released_and_idempotent(tmp_path):
    lock = try_acquire(tmp_path / "locks" / "migration.lock")
    assert lock is not None and lock.held
    lock.release()
    lock.release()
    assert not lock.held
    assert not held_elsewhere(tmp_path / "locks" / "migration.lock")


def test_lock_held_by_another_process_is_seen_and_kept(other_process_lock):
    assert held_elsewhere(other_process_lock)
    assert try_acquire(other_process_lock) is None
    assert remove_stale(other_process_lock) is False
    assert other_process_lock.exists()


def test_lock_of_an_ended_process_is_stale(other_process_lock, tmp_path):
    stale = tmp_path / "locks" / "app-2.lock"
    stale.write_bytes(b"")
    assert remove_stale(stale) is True
    assert not stale.exists()
    assert held_elsewhere(tmp_path / "locks" / "fehlt.lock") is False


def test_assets_read_cached_text_and_library_path(tmp_path):
    (tmp_path / "pkg" / "icons").mkdir(parents=True)
    module = tmp_path / "pkg" / "modul.py"
    module.write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "icons" / "a.svg").write_bytes(b"<svg/>\r\n")
    icons = AssetRoot(module, "icons")

    assert icons.read_bytes("a.svg") == b"<svg/>\r\n"
    assert icons.read_text("a.svg") == "<svg/>\n"
    (tmp_path / "pkg" / "icons" / "a.svg").write_bytes(b"geaendert")
    assert icons.read_bytes("a.svg") == b"<svg/>\r\n"  # assets do not change at runtime: cached
    assert icons.path_for_library("a.svg") == (tmp_path / "pkg" / "icons" / "a.svg").resolve()


def test_assets_never_leave_their_root_and_report_missing_files(tmp_path):
    module = tmp_path / "pkg" / "modul.py"
    module.parent.mkdir()
    module.write_text("", encoding="utf-8")
    assets = AssetRoot(module)
    with pytest.raises(ValueError):
        assets.read_bytes("../geheim.txt")
    with pytest.raises(ValueError):
        assets.path_for_library(tmp_path / "x")
    with pytest.raises(FileMissingError):
        assets.path_for_library("fehlt.png")
    with pytest.raises(FileMissingError):
        assets.read_bytes("fehlt.png")


def test_rotating_handler_creates_its_folder_and_rotates(tmp_path):
    path = tmp_path / "Temp" / "logs" / "start.log"
    handler = rotating_handler(path, max_bytes=200, backup_count=2)
    logger = logging.getLogger("bw_gui.test.rotating")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        for index in range(30):
            logger.info("Zeile %s mit etwas Text", index)
    finally:
        logger.removeHandler(handler)
        handler.close()
    assert path.exists()
    assert sorted(p.name for p in path.parent.iterdir()) == ["start.log", "start.log.1", "start.log.2"]
