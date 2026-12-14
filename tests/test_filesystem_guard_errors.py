"""``filesystem_guard`` binding rules of 4.1h: ``expected_errors``, ``dead_oserror_handler``, ``AssetRoot(__file__)``."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from bw_gui.testing import filesystem_guard as guard


def _found(source: str) -> list[tuple[int, str]]:
    return guard.scan_source(textwrap.dedent(source))


def _categories(source: str) -> list[str]:
    return [category for _line, category in _found(source)]


def test_category_sets() -> None:
    assert {"expected_errors", "dead_oserror_handler"} <= set(guard.STAGE_A)
    assert guard.AUDIT == ("oserror_handler",)
    assert "oserror_handler" not in guard.BINDING
    assert set(guard.CATEGORIES) == set(guard.BINDING) | set(guard.AUDIT)


# --- expected_errors: the service's own rule (check_expected_errors) --------------------

EXPORT = "from bw_gui.files import BroadExpectedError, ExportService, FileLockedError\n"


@pytest.mark.parametrize("entry", [
    "ValueError",
    "Exception",
    "OSError",
    "PermissionError",
    "FileLockedError",
    "BroadExpectedError(ValueError, reason='')",
    "BroadExpectedError(OSError, reason='zu breit')",
    "ExportService",  # not an exception class at all
])
def test_rejected_entries_are_findings(entry) -> None:
    source = EXPORT + f"service.export_file('pdf', t, w, on_existing=o, expected_errors=({entry},))"
    assert _found(source) == [(2, "expected_errors")]


@pytest.mark.parametrize("value", [
    "(BroadExpectedError(ValueError, reason='reportlab meldet Layoutfehler als ValueError'),)",
    "(BroadExpectedError(ValueError, 'Begründung'),)",
    "(fitz.FileDataError,)",  # third party: never imported, checked at call time
    "declared",  # a variable: checked at call time
    "()",
])
def test_accepted_or_unresolvable_entries_are_not_findings(value) -> None:
    source = EXPORT + "import fitz\n" + f"service.export_batch('pdf', d, items, expected_errors={value})"
    assert "expected_errors" not in _categories(source)


def test_each_rejected_entry_is_reported_on_its_own_line() -> None:
    source = EXPORT + "service.export_file(\n    k, t, w,\n    expected_errors=(\n        ValueError,\n        KeyError,\n    ),\n)"
    assert [line for line, category in _found(source) if category == "expected_errors"] == [5, 6]


# --- dead_oserror_handler (F7) --------------------------------------------------------


def test_oserror_handler_around_file_service_only_is_dead() -> None:
    source = """
        from bw_gui.files import atomic_write_text
        try:
            atomic_write_text(p, text)
        except OSError:
            pass
    """
    assert _found(source) == [(5, "dead_oserror_handler"), (5, "oserror_handler")]


@pytest.mark.parametrize("import_line, call", [
    ("import bw_gui.files", "bw_gui.files.read_bytes(p)"),
    ("from bw_gui import files", "files.read_bytes(p)"),
    ("from bw_gui.files import read as r", "r.read_bytes(p)"),
])
def test_file_service_calls_are_recognised_through_any_import(import_line, call) -> None:
    source = f"{import_line}\ntry:\n    {call}\nexcept (ValueError, PermissionError):\n    pass\n"
    assert "dead_oserror_handler" in _categories(source)


@pytest.mark.parametrize("source", [
    # still a raw file-system call in the body: the handler is alive
    "from bw_gui.files import read_bytes\ntry:\n    read_bytes(p)\n    open(q)\nexcept OSError:\n    pass\n",
    # the right handler
    "from bw_gui.files import FileServiceError, read_bytes\ntry:\n    read_bytes(p)\nexcept FileServiceError:\n    pass\n",
    # no file service in the body
    "try:\n    run()\nexcept OSError:\n    pass\n",
])
def test_live_or_correct_handlers_are_not_dead(source) -> None:
    assert "dead_oserror_handler" not in _categories(source)


def test_dead_handler_opt_out() -> None:
    source = (
        "from bw_gui.files import read_bytes\ntry:\n    read_bytes(p)\n"
        "except OSError:  # bw-files: dead_oserror_handler fitz meldet OSError selbst\n    pass\n"
    )
    assert _categories(source) == []


# --- AssetRoot(__file__) --------------------------------------------------------------


@pytest.mark.parametrize("source", [
    "from bw_gui.files import AssetRoot\nICONS = AssetRoot(__file__, 'icons')",
    "from bw_gui.files.assets import AssetRoot\nICONS = AssetRoot(anchor=__file__, relative='icons')",
    "import bw_gui.files as f\nICONS = f.AssetRoot(__file__)",
])
def test_file_handed_to_asset_root_is_allowed(source) -> None:
    assert _categories(source) == []


def test_other_file_reads_stay_findings() -> None:
    source = "from bw_gui.files import AssetRoot\nfrom pathlib import Path\nA = AssetRoot(__file__)\nB = Path(__file__).parent"
    assert _found(source) == [(4, "module_file")]


# --- exclude_dirs ---------------------------------------------------------------------


def test_exclude_dirs_skips_exception_folders(tmp_path) -> None:
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "io.py").write_text("open('x')\n", encoding="utf-8")
    (tmp_path / "ui.py").write_text("open('y')\n", encoding="utf-8")
    assert _keys(guard.find_offenders(tmp_path)) == {"files/io.py", "ui.py"}
    assert _keys(guard.find_offenders(tmp_path, exclude_dirs=("files",))) == {"ui.py"}


def _keys(found: dict) -> set[str]:
    """Report keys below the scanned root (keys start with the root's own name)."""
    return {Path(key).as_posix().split("/", 1)[1] for key in found}
