"""AST guard for consumer apps: file-system access only through ``bw_gui.files`` (Prinzip F).

Three levels, as in the other guards:

1. **Semantic rule.** App code does not touch the file system itself. Opening, reading,
   writing, moving, deleting, temp files, external programs, third-party readers and
   writers, queries and the app's own location all go through ``bw_gui.files``
   (``FILE_SERVICE_CONTRACT.md``). Role-based exceptions (not scanned by the caller):
   ``bw_gui/files`` itself, the pre-bw_gui bootstrap (entry scripts, ``bw_libs/``) and
   ``tests/``; bundled assets only through ``AssetRoot``.
2. **Statically detected AST patterns** -- the tables in ``_filesystem_rules`` decide:

   * calls whose callable resolves through the module's imports to a listed qualified
     name (``os.replace``, ``shutil.rmtree``, ``PIL.Image.open``, builtin ``open``);
   * ``pathlib.Path`` methods on any receiver except ``self``/``cls`` or an imported
     module, with a positional argument count the ``pathlib`` signature allows;
   * ``.save(``/``.savefig(``/``.ez_save(`` with a positional argument in modules that
     import a writer library (Pillow, matplotlib, PyMuPDF, python-pptx, ...);
   * ``PhotoImage``/``BitmapImage`` with ``file=``;
   * Win32 file functions through ``ctypes`` by name (``SetFileAttributesW``,
     ``CreateFileW``, ...);
   * not counted: a third-party reader/writer whose first argument is an
     ``io.BytesIO``/``StringIO`` (a call or a name bound to one anywhere in the module)
     or that gets no path at all (``fitz.open()``, ``fitz.open(stream=data)``) -- it
     works in memory;
   * ``__file__`` outside ``AssetRoot(...)`` (``module_file``), ``bw_gui`` imports inside
     the app core (``core_import``) and ``except`` clauses of the ``OSError`` family
     (``oserror_handler``, the audit list of finding F7);
   * ``expected_errors`` and ``dead_oserror_handler``: see ``_filesystem_error_checks``.

3. **Known false negatives/positives.**

   * False negatives: aliases of bound methods (``w = path.write_text``), ``getattr``,
     star imports, paths handed to libraries not in the tables, ``Path.open``/
     ``Path.read_text`` with mode or encoding in a variable (a positional first argument
     must be a string literal to count, so a port's ``read_text(path)`` is no finding),
     and ``urllib.request.urlopen`` on a ``file:`` URI (the scheme is a runtime value;
     Blattwerk's editable PPTX export read images this way until 2026-12-25).
   * False positives: domain objects with ``pathlib``-like method names and matching
     arity (``plan.rename(name)``), ``.save(data)`` of an own store in a module that also
     imports Pillow, and a memory stream reached through something other than a plain
     name (``self.buffer``, a parameter).

``find_offenders(...) == {}`` means "no known, statically detectable violation". A
deliberate exception carries ``# bw-files: <category> <reason>`` on its line; such lines
are not findings and are counted by :func:`opt_outs`.

**Binding (bw-gui plan, step 4.1h).** An app switches on a stage once it meets it --
stage A (:data:`STAGE_A`: handles, writes, processes, temp, third-party boundaries,
``__file__``, core imports, ``expected_errors``, ``dead_oserror_handler``) in its 4.2
block, stage B (:data:`STAGE_B`: ``query``) in 4.3 -- and asserts in
``tests/test_no_raw_file_io.py``::

    from bw_gui.testing.filesystem_guard import RULE, STAGE_A, find_offenders
    assert find_offenders(REPO_ROOT / "app", STAGE_A, core_dirs=("core",)) == {}, RULE

There are no exception lists; a deliberate exception is an opt-out line. bw-gui guards
itself the same way (``tests/test_filesystem_self_guard.py``, all of :data:`BINDING`,
``exclude_dirs=("files", "testing")``). :data:`AUDIT` (``oserror_handler``) is never
binding: it lists every ``OSError``-family handler for the audit step of each app block.
:func:`inventory` counts per category, and ``python -m bw_gui.testing.filesystem_guard
<app root> ...`` prints the table for the dev log.
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

from . import _filesystem_rules as rules
from ._filesystem_error_checks import (
    asset_root_file_names,
    asset_root_names,
    catches_oserror,
    dead_oserror_handler_lines,
    expected_errors_lines,
)
from ._filesystem_names import dotted_parts as _dotted_parts
from ._filesystem_names import import_aliases as _import_aliases
from ._filesystem_names import qualified_name as _qualified_name
from ._source_index import parse_text, python_files, read_source, report_key

__all__ = [
    "AUDIT", "BINDING", "CATEGORIES", "OPT_OUT", "RULE", "STAGE_A", "STAGE_B",
    "find_offenders", "inventory", "opt_outs", "scan_source",
]

CATEGORIES = rules.CATEGORIES
STAGE_A = rules.STAGE_A
STAGE_B = rules.STAGE_B
BINDING = rules.BINDING
AUDIT = rules.AUDIT
OPT_OUT = "# bw-files:"
RULE = (
    "Apps reach the file system only through bw_gui.files: no open/Path.read_text/os.replace/"
    "shutil/tempfile/subprocess, no third-party readers or writers given a path, no __file__ "
    "outside AssetRoot (opt-out per line: '# bw-files: <category> <reason>')."
)


def _is_own_or_module(receiver: ast.AST, aliases: dict[str, str], asset_names: frozenset[str] = frozenset()) -> bool:
    """``self``/``cls``, an imported module or a name bound to ``AssetRoot(...)`` (its methods read nothing raw)."""
    return isinstance(receiver, ast.Name) and (
        receiver.id in ("self", "cls") or receiver.id in aliases or receiver.id in asset_names
    )


_LITERAL_FIRST_ARGUMENT = frozenset({"open", "read_text"})
"""``Path.open(mode)``/``Path.read_text(encoding)``: a positional first argument is a string
literal in practice; anything else (``port.read_text(path)``, ``dialog.open(window)``) is an
app's own method with the same name, e.g. Blattwerk's core port ``core_files().read_text``."""


def _path_method_category(
    call: ast.Call, aliases: dict[str, str], asset_names: frozenset[str] = frozenset()
) -> str | None:
    """Category of a ``pathlib.Path`` method call, or ``None`` (see ``PATH_METHODS``)."""
    func = call.func
    if not isinstance(func, ast.Attribute) or func.attr not in rules.PATH_METHODS:
        return None
    if _is_own_or_module(func.value, aliases, asset_names) or any(isinstance(arg, ast.Starred) for arg in call.args):
        return None
    category, lowest, highest = rules.PATH_METHODS[func.attr]
    if not lowest <= len(call.args) <= highest:
        return None
    if func.attr in _LITERAL_FIRST_ARGUMENT and call.args:
        mode = call.args[0]
        if not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
            return None
    return category


def _memory_names(tree: ast.Module) -> frozenset[str]:
    """Names bound anywhere in the module to an ``io.BytesIO()``/``io.StringIO()``."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_memory_stream(node.value, frozenset()):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.withitem) and isinstance(node.optional_vars, ast.Name):
            if _is_memory_stream(node.context_expr, frozenset()):
                names.add(node.optional_vars.id)
    return frozenset(names)


def _is_memory_stream(node: ast.AST, memory_names: frozenset[str]) -> bool:
    """A ``BytesIO``/``StringIO`` call or a name bound to one (in-memory, no file)."""
    if isinstance(node, ast.Name):
        return node.id in memory_names
    parts = _dotted_parts(node.func) if isinstance(node, ast.Call) else None
    return bool(parts) and parts[-1] in rules.MEMORY_STREAMS


def _works_in_memory(call: ast.Call, memory_names: frozenset[str], position: int = 0) -> bool:
    """Third-party reader/writer given a memory stream, or no file at all (``fitz.open()``,
    ``fitz.open(stream=data)``), instead of a path.

    Args:
        call: The reader/writer call.
        memory_names: Names bound to a memory stream in the module.
        position: Index of the positional file argument (``TTFont(name, file)``: 1).
    """
    if len(call.args) > position:
        return _is_memory_stream(call.args[position], memory_names)
    return all(
        _is_memory_stream(kw.value, memory_names) for kw in call.keywords if kw.arg in rules.PATH_KEYWORDS
    )


def _opens_for_writing(call: ast.Call) -> bool:
    """``ZipFile(p, "w")``/``tarfile.open(p, mode="a")``: a literal mode starting with w/a/x."""
    mode = call.args[1] if len(call.args) > 1 else next((kw.value for kw in call.keywords if kw.arg == "mode"), None)
    return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and mode.value[:1] in ("w", "a", "x")


def _call_category(
    call: ast.Call,
    aliases: dict[str, str],
    writes_files: bool,
    memory_names: frozenset[str] = frozenset(),
    asset_names: frozenset[str] = frozenset(),
) -> str | None:
    """Category of one call, or ``None`` when it is no file-system access.

    Args:
        call: The call.
        aliases: Import aliases of the module.
        writes_files: The module imports a writer library (PIL, matplotlib ...).
        memory_names: Names bound to a memory stream.
        asset_names: Names bound to ``AssetRoot(...)``; ``ASSETS.read_text(name)`` is no raw read.
    """
    category = _raw_call_category(call, aliases, writes_files, asset_names)
    if category in ("read_boundary", "write_boundary"):
        position = rules.FILE_ARGUMENT_POSITION.get(_qualified_name(call.func, aliases) or "", 0)
        if _works_in_memory(call, memory_names, position):
            return None
    return category


def _raw_call_category(
    call: ast.Call, aliases: dict[str, str], writes_files: bool, asset_names: frozenset[str] = frozenset()
) -> str | None:
    """Category from the tables alone, before the in-memory exception."""
    qualified = _qualified_name(call.func, aliases)
    if qualified in rules.ARCHIVE_OPENERS and _opens_for_writing(call):
        return "write_boundary"
    if qualified in rules.QUALIFIED_CALLS:
        return rules.QUALIFIED_CALLS[qualified]
    parts = _dotted_parts(call.func) or []
    if parts and parts[-1] in rules.FILE_KEYWORD_CALLS and any(kw.arg == "file" for kw in call.keywords):
        return "read_boundary"
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in rules.WIN32_FILE_APIS:
        return rules.WIN32_FILE_APIS[func.attr]
    if (
        writes_files
        and isinstance(func, ast.Attribute)
        and func.attr in rules.WRITER_METHODS
        and call.args
        and not _is_own_or_module(func.value, aliases, asset_names)
    ):
        return "write_boundary"
    return _path_method_category(call, aliases, asset_names)


def _imports_bw_gui(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(alias.name == "bw_gui" or alias.name.startswith("bw_gui.") for alias in node.names)
    return isinstance(node, ast.ImportFrom) and bool(node.module) and node.level == 0 and (
        node.module == "bw_gui" or node.module.startswith("bw_gui.")
    )


def scan_source(source: str, filename: str = "<source>", *, core: bool = False) -> list[tuple[int, str]]:
    """``(line, category)`` findings in *source*, opt-out lines excluded, sorted.

    Args:
        source: Python source of one module.
        filename: Shown in a ``SyntaxError``.
        core: The module belongs to the app core, so importing ``bw_gui`` is a finding.
    """
    tree = parse_text(source, filename)
    aliases, modules = _import_aliases(tree)
    writes_files = bool(modules & rules.WRITER_LIBRARIES)
    memory_names = _memory_names(tree)
    asset_anchors = asset_root_file_names(tree, aliases)
    asset_names = asset_root_names(tree, aliases)
    findings: set[tuple[int, str]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            category = _call_category(node, aliases, writes_files, memory_names, asset_names)
            if category:
                findings.add((node.lineno, category))
        elif (
            isinstance(node, ast.Name) and node.id == "__file__" and isinstance(node.ctx, ast.Load)
            and id(node) not in asset_anchors
        ):
            findings.add((node.lineno, "module_file"))
        elif isinstance(node, ast.ExceptHandler) and catches_oserror(node):
            findings.add((node.lineno, "oserror_handler"))
        elif core and _imports_bw_gui(node):
            findings.add((node.lineno, "core_import"))
    findings.update((line, "expected_errors") for line in expected_errors_lines(tree, aliases))
    touches = lambda call: _call_category(call, aliases, writes_files, memory_names, asset_names) is not None  # noqa: E731
    findings.update((line, "dead_oserror_handler") for line in dead_oserror_handler_lines(tree, aliases, touches))
    lines = source.splitlines()
    return sorted(
        (line, category) for line, category in findings if not (0 < line <= len(lines) and OPT_OUT in lines[line - 1])
    )


def _in_core(path: Path, app_root: Path, core_dirs: Sequence[str]) -> bool:
    relative = Path(path).relative_to(app_root).parts
    return any(relative[: len(Path(core).parts)] == Path(core).parts for core in core_dirs)


def find_offenders(
    app_root: Path,
    categories: Iterable[str] | None = None,
    *,
    core_dirs: Sequence[str] = (),
    exclude_dirs: Sequence[str] = (),
) -> dict[str, list[tuple[int, str]]]:
    """Findings below *app_root* as ``{relative path: [(line, category), ...]}``.

    Args:
        app_root: Package directory of the app (e.g. ``REPO_ROOT / "app"``).
        categories: Only these categories (default: all of :data:`CATEGORIES`).
        core_dirs: Folders below *app_root* that form the app core (e.g. ``("core",)``);
            ``bw_gui`` imports there are ``core_import`` findings.
        exclude_dirs: Folders below *app_root* that are an exception class of Prinzip F
            and therefore not scanned (bw-gui's self-guard: ``("files", "testing")``).

    Raises:
        ValueError: An unknown category name.
    """
    wanted = set(CATEGORIES if categories is None else categories)
    unknown = wanted - set(CATEGORIES)
    if unknown:
        raise ValueError(f"unknown filesystem_guard categories: {sorted(unknown)}")
    result: dict[str, list[tuple[int, str]]] = {}
    for path in python_files(app_root):
        if exclude_dirs and _in_core(path, Path(app_root), exclude_dirs):
            continue
        core = _in_core(path, Path(app_root), core_dirs)
        found = [item for item in scan_source(read_source(path), str(path), core=core) if item[1] in wanted]
        if found:
            result[report_key(path, app_root)] = found
    return result


def opt_outs(app_root: Path) -> dict[str, list[int]]:
    """Lines carrying ``# bw-files:`` below *app_root* (deliberate, documented exceptions)."""
    result: dict[str, list[int]] = {}
    for path in python_files(app_root):
        numbers = [i for i, line in enumerate(read_source(path).splitlines(), 1) if OPT_OUT in line]
        if numbers:
            result[report_key(path, app_root)] = numbers
    return result


def inventory(app_root: Path, *, core_dirs: Sequence[str] = ()) -> dict[str, int]:
    """Number of findings per category below *app_root* (every category, zeros included)."""
    counts: Counter[str] = Counter()
    for found in find_offenders(app_root, core_dirs=core_dirs).values():
        counts.update(category for _line, category in found)
    return {category: counts[category] for category in CATEGORIES}


def _report_table(roots: Sequence[Path], core_dirs: Sequence[str]) -> str:
    """Markdown table: one row per app root, one column per category, plus opt-outs."""
    header = "| App | " + " | ".join(CATEGORIES) + " | opt-outs |"
    rule = "|---|" + "---|" * (len(CATEGORIES) + 1)
    rows = []
    for root in roots:
        counts = inventory(root, core_dirs=core_dirs)
        opted = sum(len(lines) for lines in opt_outs(root).values())
        rows.append(f"| {root.parent.name}/{root.name} | " + " | ".join(str(counts[c]) for c in CATEGORIES) + f" | {opted} |")
    return "\n".join([header, rule, *rows])


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: print the inventory table of one or more app roots (report mode, exit code 0)."""
    parser = argparse.ArgumentParser(description="Report file-system access outside bw_gui.files.")
    parser.add_argument("roots", nargs="+", type=Path, help="app package directories")
    parser.add_argument("--core", action="append", default=[], help="core folder below each root (repeatable)")
    args = parser.parse_args(argv)
    print(_report_table([root.resolve() for root in args.roots], args.core))
    return 0


if __name__ == "__main__":
    sys.exit(main())
