"""bw-gui follows Prinzip F itself: outside ``files/`` and ``testing/`` no direct file-system access.

Exception classes (``FILE_SERVICE_CONTRACT.md``, Prinzip F): ``bw_gui/files`` is the file
layer, ``bw_gui/testing`` is test tooling (guards read source files, ``line_limits`` runs
git). Bundled assets elsewhere go through ``AssetRoot(__file__, ...)``.
"""

from __future__ import annotations

from pathlib import Path

from bw_gui.testing.filesystem_guard import BINDING, RULE, find_offenders

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "bw_gui"


def test_bw_gui_reaches_the_file_system_only_through_files() -> None:
    assert find_offenders(PACKAGE, BINDING, exclude_dirs=("files", "testing")) == {}, RULE
