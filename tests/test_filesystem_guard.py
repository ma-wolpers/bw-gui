"""``filesystem_guard`` (report mode): one fixture per category, plus what must not count."""

from __future__ import annotations

import textwrap

import pytest

from bw_gui.testing import filesystem_guard as guard


def _categories(source: str, *, core: bool = False) -> list[str]:
    return [category for _line, category in guard.scan_source(textwrap.dedent(source), core=core)]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("open('a.txt')", ["handles"]),
        ("from pathlib import Path\nPath('a').read_text(encoding='utf-8')", ["handles"]),
        ("from pathlib import Path\nPath('a').read_text('utf-8')", ["handles"]),
        ("p.open('rb')", ["handles"]),
        ("import logging.handlers\nlogging.handlers.RotatingFileHandler('x.log')", ["handles"]),
        ("p.write_text('x')", ["mutation"]),
        ("import os\nos.replace(a, b)", ["mutation"]),
        ("from shutil import rmtree\nrmtree(d)", ["mutation"]),
        ("p.mkdir(parents=True, exist_ok=True)", ["mutation"]),
        ("import subprocess as sp\nsp.run(['x'])", ["process"]),
        ("import os\nos.startfile(p)", ["process"]),
        ("import tempfile\ntempfile.TemporaryDirectory()", ["temp"]),
        ("from PIL import Image\nImage.open(p)", ["read_boundary"]),
        ("import fitz\nfitz.open(p)", ["read_boundary"]),
        ("import fitz\nfitz.open(filename=p)", ["read_boundary"]),
        ("from reportlab.pdfbase.ttfonts import TTFont\nTTFont('Sans', p)", ["read_boundary"]),
        ("from reportlab.pdfbase.ttfonts import TTFont\nTTFont('Sans', filename=p)", ["read_boundary"]),
        ("from zipfile import ZipFile\nZipFile(p)", ["read_boundary"]),
        ("import zipfile\nzipfile.ZipFile(p, 'w', compression=zipfile.ZIP_DEFLATED)", ["write_boundary"]),
        ("import tarfile\ntarfile.open(p, mode='x:gz')", ["write_boundary"]),
        ("ui.PhotoImage(file=p)", ["read_boundary"]),
        ("from PIL import Image\nimg.save(p)", ["write_boundary"]),
        ("import matplotlib.pyplot as plt\nfig.savefig(p)", ["write_boundary"]),
        ("from reportlab.pdfgen import canvas\ncanvas.Canvas(p)", ["write_boundary"]),
        ("import ctypes\nctypes.windll.kernel32.SetFileAttributesW(p, 2)", ["mutation"]),
        ("self._kernel32.CreateFileW(p, 0, 0, None, 3, 0, None)", ["handles"]),
        ("p.exists()", ["query"]),
        ("import os.path\nos.path.isfile(p)", ["query"]),
        ("import os\nos.listdir(d)", ["query"]),
        ("d.glob('*.md')", ["query"]),
        ("ROOT = __file__", ["module_file"]),
        ("try:\n    x()\nexcept (ValueError, OSError):\n    pass", ["oserror_handler"]),
        ("try:\n    x()\nexcept FileNotFoundError:\n    pass", ["oserror_handler"]),
    ],
)
def test_each_category_is_detected(source, expected):
    assert _categories(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "text.replace('a', 'b')",  # str.replace takes two positional arguments
        "self.exists()",  # own method, not pathlib
        "cls.open()",
        "import webbrowser\nwebbrowser.get()",  # imported module, not in the tables
        "dialog.open(window)",  # open with a non-literal argument
        "core_files().read_text(source_path)",  # an app port, not Path.read_text(encoding)
        "store.save(data)",  # no writer library imported
        "import json\njson.dumps(x)",
        "import dataclasses\ndataclasses.replace(obj, a=1)",
        "from dataclasses import replace\nreplace(obj, a=1)",
        "value.stat(1)",  # arity does not fit Path.stat
        "import io\nfrom PIL import Image\nImage.open(io.BytesIO(data))",  # in memory
        "import io\nimport matplotlib\nbuffer = io.BytesIO()\nfig.savefig(buffer, format='png')",
        "import io\nfrom PIL import Image\nwith io.BytesIO() as out:\n    img.save(out, format='PNG')",
        "import fitz\nfitz.open(stream=data, filetype='pdf')",
        "import fitz\nfitz.open()",  # new empty document
        "import io\nfrom reportlab.pdfbase.ttfonts import TTFont\nTTFont('Sans', io.BytesIO(data))",  # file is arg 1
        "import io\nimport fitz\nfitz.open(filename=io.BytesIO(data))",
        "from bw_gui.files import AssetRoot\nASSETS = AssetRoot(__file__)\nASSETS.read_text(name)",  # reads via files
        "from bw_gui.files import AssetRoot\n_ICONS: AssetRoot = AssetRoot(__file__, 'icons')\n_ICONS.read_bytes(n)",
        "'''__file__ in a docstring'''",
        "try:\n    x()\nexcept ValueError:\n    pass",
    ],
)
def test_lookalikes_are_not_findings(source):
    assert _categories(source) == []


def test_documented_false_positive_rename_on_a_domain_object():
    """Known false positive (module docstring): a domain ``rename(name)`` looks like Path.rename."""
    assert _categories("plan.rename('Neu')") == ["mutation"]


def test_core_import_only_counts_in_the_core():
    source = "from bw_gui.files import atomic_write_text\nimport bw_gui.dialogs"
    assert _categories(source) == []
    assert _categories(source, core=True) == ["core_import", "core_import"]


def test_opt_out_line_is_not_a_finding_but_is_counted(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / "boot.py").write_text("open('log.txt')  # bw-files: handles Startfehler-Log vor bw_gui\nopen('x')\n")

    found = {key.replace("\\", "/"): value for key, value in guard.find_offenders(app).items()}
    assert found == {"app/boot.py": [(2, "handles")]}
    assert list(guard.opt_outs(app).values()) == [[1]]


def test_find_offenders_filters_categories_and_marks_core_dirs(tmp_path):
    app = tmp_path / "app"
    (app / "core").mkdir(parents=True)
    (app / "core" / "model.py").write_text("import bw_gui\np.exists()\n")
    (app / "gui.py").write_text("import bw_gui\np.write_bytes(b'')\n")

    everything = guard.find_offenders(app, core_dirs=("core",))
    stage_b = guard.find_offenders(app, guard.STAGE_B, core_dirs=("core",))

    assert sorted(c for found in everything.values() for _l, c in found) == ["core_import", "mutation", "query"]
    assert [c for found in stage_b.values() for _l, c in found] == ["query"]


def test_unknown_category_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown"):
        guard.find_offenders(tmp_path, ["handels"])


def test_inventory_lists_every_category_and_cli_prints_the_table(tmp_path, capsys):
    app = tmp_path / "demo" / "app"
    app.mkdir(parents=True)
    (app / "x.py").write_text("open('a')\np.exists()\np.exists()\n")

    counts = guard.inventory(app)

    assert list(counts) == list(guard.CATEGORIES)
    assert counts["handles"] == 1 and counts["query"] == 2 and counts["temp"] == 0
    assert guard.main([str(app)]) == 0
    table = capsys.readouterr().out.splitlines()
    assert table[0].startswith("| App | handles |") and table[2].startswith("| demo/app | 1 |")
