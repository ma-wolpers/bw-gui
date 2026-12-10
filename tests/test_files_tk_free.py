"""``bw_gui.files`` stays Tk-free (``FILE_SERVICE_CONTRACT.md``, "Tk-free").

A module of ``bw_gui/files/`` may import only the standard library and other modules of
``bw_gui.files`` (relative ``from . import`` or absolute ``bw_gui.files...``). ``tkinter``
is part of the standard library and is excluded explicitly.

Checked statically: importing the ``bw_gui`` package itself loads ``tkinter`` (its
``__init__`` exports the windows and dialogs), so a runtime ``sys.modules`` check could
not tell a Tk import in ``files`` from the package's own one.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

FILES = Path(__file__).resolve().parents[1] / "src" / "bw_gui" / "files"
_TK_MODULES = {"tkinter", "_tkinter", "turtle", "idlelib"}


def _imports(tree: ast.AST):
    """Yield ``(lineno, top-level module, level)`` for every import of *tree*."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name, 0
        elif isinstance(node, ast.ImportFrom):
            yield node.lineno, node.module or "", node.level


def _offence(module: str, level: int) -> str | None:
    """Why the import is not allowed in ``files`` (``None`` if it is)."""
    top = module.split(".")[0]
    if level == 1:
        return None
    if level > 1:
        return "relative import out of bw_gui.files"
    if top in _TK_MODULES:
        return "Tk import"
    if top == "bw_gui":
        return None if module == "bw_gui.files" or module.startswith("bw_gui.files.") else "bw_gui outside files"
    if top == "__future__" or top in sys.stdlib_module_names:
        return None
    return "not standard library"


def test_files_modules_import_only_stdlib_and_files():
    offenders = []
    for path in sorted(FILES.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        for lineno, module, level in _imports(tree):
            reason = _offence(module, level)
            if reason:
                offenders.append(f"{path.relative_to(FILES)}:{lineno} {module} ({reason})")
    assert offenders == []


def test_the_rule_rejects_what_it_should():
    assert _offence("tkinter", 0) == "Tk import"
    assert _offence("tkinter.ttk", 0) == "Tk import"
    assert _offence("bw_gui.runtime", 0) == "bw_gui outside files"
    assert _offence("runtime", 2) == "relative import out of bw_gui.files"
    assert _offence("fitz", 0) == "not standard library"
    assert _offence("os", 0) is None
    assert _offence("errors", 1) is None
    assert _offence("bw_gui.files.errors", 0) is None
