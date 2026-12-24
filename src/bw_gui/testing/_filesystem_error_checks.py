"""Error-handling rules of ``filesystem_guard`` and the ``AssetRoot(__file__)`` exemption.

* ``expected_errors`` -- a literal ``expected_errors=(...)`` argument that the export
  service would reject. The rule is **not** repeated here: each entry the guard can
  resolve statically (builtins, ``bw_gui.*`` classes, ``BroadExpectedError(cls,
  reason="...")`` with a constant reason) goes through ``files._export_model
  .check_expected_errors``, the same function the service calls; its ``ValueError`` is the
  finding. Third-party classes (``fitz.FileDataError``) are never imported, so they are
  not checked here -- the service still checks them at call time.
* ``dead_oserror_handler`` (finding F7) -- ``except`` of the ``OSError`` family whose
  ``try`` body calls ``bw_gui.files`` and touches the file system in no other way.
  ``FileServiceError`` is no ``OSError``, so the handler can never fire for the file
  service: catch ``FileServiceError`` (or a subclass) instead.
* ``AssetRoot(__file__, ...)`` -- the one allowed use of ``__file__`` in app code
  (exception class 4 of Prinzip F); other ``__file__`` reads stay ``module_file``.

Known false negatives: a call on an object the guard cannot trace back to ``bw_gui.files``
(``self._exports.export_file(...)`` inside the ``try``), ``expected_errors`` passed as a
variable, and an ``OSError`` raised by a third-party call in the same ``try`` body (then the
handler is not dead; opt out with ``# bw-files: dead_oserror_handler <reason>``).
"""

from __future__ import annotations

import ast
import builtins
import importlib
from collections.abc import Callable

from bw_gui.files._export_model import BroadExpectedError, check_expected_errors

from . import _filesystem_rules as rules
from ._filesystem_names import dotted_parts, qualified_name

__all__ = ["asset_root_file_names", "catches_oserror", "dead_oserror_handler_lines", "expected_errors_lines"]

_FILES_PACKAGE = "bw_gui.files"
_ASSET_ROOT = frozenset({"bw_gui.files.AssetRoot", "bw_gui.files.assets.AssetRoot"})
_BROAD = frozenset({"bw_gui.files.BroadExpectedError", "bw_gui.files._export_model.BroadExpectedError"})


def _resolve_class(node: ast.AST, aliases: dict[str, str]) -> type | None:
    """The class *node* names, if statically resolvable without importing third-party code."""
    parts = dotted_parts(node)
    if not parts:
        return None
    if parts[0] not in aliases:
        found = getattr(builtins, parts[0], None) if len(parts) == 1 else None
        return found if isinstance(found, type) else None
    qualified = ".".join([aliases[parts[0]], *parts[1:]])
    if not qualified.startswith("bw_gui."):
        return None
    module_name, _, attribute = qualified.rpartition(".")
    try:
        found = getattr(importlib.import_module(module_name), attribute, None)
    except ImportError:
        return None
    return found if isinstance(found, type) else None


def _entry(node: ast.AST, aliases: dict[str, str]) -> object | None:
    """The ``expected_errors`` entry *node* stands for (class or ``BroadExpectedError``), if known."""
    if isinstance(node, ast.Call) and qualified_name(node.func, aliases) in _BROAD:
        reason = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "reason"), None)
        cls = _resolve_class(node.args[0], aliases) if node.args else None
        if cls is None or not (isinstance(reason, ast.Constant) and isinstance(reason.value, str)):
            return None
        return BroadExpectedError(cls, reason.value)
    return _resolve_class(node, aliases)


def expected_errors_lines(tree: ast.Module, aliases: dict[str, str]) -> set[int]:
    """Lines of ``expected_errors=`` literals holding an entry the export service rejects."""
    lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg != "expected_errors" or not isinstance(keyword.value, (ast.Tuple, ast.List, ast.Set)):
                continue
            for element in keyword.value.elts:
                entry = _entry(element, aliases)
                if entry is None:
                    continue
                try:
                    check_expected_errors((entry,))
                except ValueError:
                    lines.add(element.lineno)
    return lines


def catches_oserror(handler: ast.ExceptHandler) -> bool:
    """The handler names a class of the ``OSError`` family (alone or in a tuple)."""
    caught = handler.type
    names = caught.elts if isinstance(caught, ast.Tuple) else [caught] if caught is not None else []
    return any(isinstance(name, ast.Name) and name.id in rules.OSERROR_FAMILY for name in names)


def dead_oserror_handler_lines(
    tree: ast.Module, aliases: dict[str, str], touches_file_system: Callable[[ast.Call], bool]
) -> set[int]:
    """Lines of ``OSError``-family handlers that can no longer fire (see module docstring).

    Args:
        tree: The module.
        aliases: Its import aliases (``import_aliases``).
        touches_file_system: The guard's own test for a raw file-system call; a ``try``
            body with such a call keeps its ``OSError`` handler alive.
    """
    lines: set[int] = set()
    try_nodes = (ast.Try, *((ast.TryStar,) if hasattr(ast, "TryStar") else ()))
    for node in ast.walk(tree):
        if not isinstance(node, try_nodes):
            continue
        calls = [call for statement in node.body for call in ast.walk(statement) if isinstance(call, ast.Call)]
        uses_files = any(
            (qualified_name(call.func, aliases) or "").startswith(_FILES_PACKAGE + ".") for call in calls
        )
        if uses_files and not any(touches_file_system(call) for call in calls):
            lines.update(handler.lineno for handler in node.handlers if catches_oserror(handler))
    return lines


def asset_root_file_names(tree: ast.Module, aliases: dict[str, str]) -> set[int]:
    """``id()`` of every ``__file__`` name handed to ``AssetRoot`` (not a ``module_file`` finding)."""
    exempt: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and qualified_name(node.func, aliases) in _ASSET_ROOT:
            for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
                if isinstance(argument, ast.Name) and argument.id == "__file__":
                    exempt.add(id(argument))
    return exempt


def asset_root_names(tree: ast.Module, aliases: dict[str, str]) -> frozenset[str]:
    """Names bound anywhere in the module to ``AssetRoot(...)`` (``ASSETS = AssetRoot(__file__)``).

    Their ``read_text``/``read_bytes`` look like ``Path`` methods but read through
    ``bw_gui.files`` (exception class 4), so the guard skips them as receivers.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.Assign, ast.AnnAssign))
            and isinstance(node.value, ast.Call)
            and qualified_name(node.value.func, aliases) in _ASSET_ROOT
        ):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(target.id for target in targets if isinstance(target, ast.Name))
    return frozenset(names)
