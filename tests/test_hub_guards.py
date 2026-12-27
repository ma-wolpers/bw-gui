"""Tests for ``bw_gui.testing.hub_guards`` with small synthetic packages."""

from pathlib import Path

import pytest

from bw_gui.testing import hub_guards


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_tk_free_module_passes(tmp_path):
    _write(tmp_path / "demo" / "__init__.py", "")
    _write(tmp_path / "demo" / "api.py", "import json\nVALUE = 1\n")

    assert hub_guards.loaded_tk_modules("demo.api", cwd=tmp_path) == []
    hub_guards.assert_import_loads_no_tk("demo.api", cwd=tmp_path)


def test_module_loading_tk_is_reported(tmp_path):
    _write(tmp_path / "demo" / "__init__.py", "")
    _write(tmp_path / "demo" / "gui.py", "import tkinter\n")

    assert "tkinter" in hub_guards.loaded_tk_modules("demo.gui", cwd=tmp_path)
    with pytest.raises(AssertionError, match="lädt Tk"):
        hub_guards.assert_import_loads_no_tk("demo.gui", cwd=tmp_path)


def test_a_library_loaded_only_later_is_not_reported(tmp_path):
    """``assert_import_loads_none``: a lazy import inside a function stays out; a top-level one is named."""
    _write(tmp_path / "demo" / "__init__.py", "")
    _write(tmp_path / "demo" / "light.py", "def draw():\n    import json\n    return json\n")
    _write(tmp_path / "demo" / "heavy.py", "import json.decoder\n")

    assert hub_guards.loaded_modules("demo.light", ("demo", "csv"), cwd=tmp_path) == ["demo", "demo.light"]
    hub_guards.assert_import_loads_none("demo.light", ("csv",), cwd=tmp_path, reason="erst beim Zeichnen")
    with pytest.raises(AssertionError, match="demo.heavy lädt json: erst beim Zeichnen"):
        hub_guards.assert_import_loads_none("demo.heavy", ("json",), cwd=tmp_path, reason="erst beim Zeichnen")


def test_import_failure_is_not_silently_tk_free(tmp_path):
    with pytest.raises(Exception):
        hub_guards.loaded_tk_modules("does_not_exist_anywhere", cwd=tmp_path)


def test_find_imports_of_catches_every_import_form(tmp_path):
    package = tmp_path / "demo"
    _write(package / "__init__.py", "")
    _write(package / "plain.py", "import hub\n")
    _write(package / "dotted.py", "import hub.bridges as b\n")
    _write(package / "sub" / "from_import.py", "from hub.core import x\n")
    _write(package / "inside.py", "def f():\n    from hub import y\n")
    _write(package / "clean.py", "import hubble\nfrom . import plain\nfrom demo import clean\n")
    start = _write(tmp_path / "demo.py", "from hub import main\n")

    found = hub_guards.find_imports_of(package, "hub", extra_files=[start])

    assert found == ["demo.py", "demo/dotted.py", "demo/inside.py", "demo/plain.py", "demo/sub/from_import.py"]


def test_find_imports_of_clean_package_is_empty(tmp_path):
    package = tmp_path / "demo"
    _write(package / "__init__.py", "from demo.api import VALUE\n")
    _write(package / "api.py", "VALUE = 1\n")

    assert hub_guards.find_imports_of(package, "hub") == []
