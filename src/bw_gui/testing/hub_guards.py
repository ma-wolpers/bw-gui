"""Consumer-side guards for the hub model: several apps embedded in one process.

A hub (Schulpilot) imports bw-gui apps such as Korrektor and Kartograph and shows
them in one window. Two rules keep that safe, and every app checks them the same
way with these helpers instead of copying the checks:

* **Tk-free public entry:** the app's ``<package>.api`` can be imported without
  loading ``tkinter``, so a hub (or a headless tool) can read the app's data before
  any window exists (:func:`loaded_tk_modules`, :func:`assert_import_loads_no_tk`).
* **One direction:** the hub imports the apps, never the other way round; an app
  that imported its hub could no longer run on its own (:func:`find_imports_of`).
* **Light entries:** an app that loads an expensive library only at first use (and
  warms it up with ``runtime.preload_when_idle``) keeps its ``gui_module`` free of it
  (:func:`loaded_modules`, :func:`assert_import_loads_none`), e.g. Korrektor without
  ``matplotlib``. No time budget: the guard checks *what* is loaded, so it cannot flake.

Usage in a consumer test::

    from bw_gui.testing.hub_guards import assert_import_loads_no_tk, find_imports_of

    def test_api_is_tk_free():
        assert_import_loads_no_tk("korrektor.api", cwd=REPO_ROOT)

    def test_never_imports_the_hub():
        assert find_imports_of(REPO_ROOT / "korrektor", "schulpilot", extra_files=[REPO_ROOT / "korrektor.py"]) == []
"""

from __future__ import annotations

import ast
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

from ._source_index import parse_source, python_files, report_key

__all__ = [
    "TK_MODULES",
    "assert_import_loads_no_tk",
    "assert_import_loads_none",
    "find_imports_of",
    "imported_top_levels",
    "loaded_modules",
    "loaded_tk_modules",
]

TK_MODULES = ("tkinter", "_tkinter")
_PROBE = (
    "import importlib, sys; importlib.import_module(sys.argv[1]); "
    "print('\\n'.join(sorted(m for m in sys.modules if m.split('.')[0] in sys.argv[2:])))"
)


def loaded_modules(
    module: str,
    top_levels: Iterable[str],
    *,
    cwd: Path,
    python: str | None = None,
    timeout: float = 60.0,
) -> list[str]:
    """Import *module* in a fresh interpreter and return the loaded modules below *top_levels*.

    A fresh process is the only reliable probe: inside a test run, other tests have
    usually imported the libraries already.

    Args:
        module: Dotted module name to import, e.g. ``"korrektor.gui_module"``.
        top_levels: Top-level package names to look for, e.g. ``("matplotlib",)``.
        cwd: Working directory of the probe (normally the app's repo root, so the
            package is importable even when it is not installed).
        python: Interpreter to use; defaults to the running one (``sys.executable``).
        timeout: Seconds before the probe is aborted.

    Returns:
        The sorted names of loaded modules whose top level is in *top_levels*;
        empty when the import loads none of them.

    Raises:
        subprocess.CalledProcessError: Importing *module* failed (output attached).
        subprocess.TimeoutExpired: The probe did not finish within *timeout*.
    """
    result = subprocess.run(
        [python or sys.executable, "-c", _PROBE, module, *top_levels],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
        timeout=timeout,
    )
    return [line for line in result.stdout.splitlines() if line.strip()]


def loaded_tk_modules(module: str, *, cwd: Path, python: str | None = None, timeout: float = 60.0) -> list[str]:
    """Import *module* in a fresh interpreter and return the Tk modules that got loaded.

    :func:`loaded_modules` with :data:`TK_MODULES`; arguments and errors as there.

    Returns:
        The sorted names of loaded Tk modules; empty when the import stays Tk-free.
    """
    return loaded_modules(module, TK_MODULES, cwd=cwd, python=python, timeout=timeout)


def assert_import_loads_none(module: str, top_levels: Iterable[str], *, cwd: Path, reason: str) -> None:
    """Assert that importing *module* in a fresh interpreter loads none of *top_levels*.

    Args:
        module: Dotted module name, e.g. ``"korrektor.gui_module"``.
        top_levels: Forbidden top-level packages, e.g. ``("matplotlib",)``.
        cwd: Working directory of the probe (see :func:`loaded_modules`).
        reason: Why they must stay out, shown in the failure (e.g. where they load instead).

    Raises:
        AssertionError: The import loaded one of them (the message names the modules).
    """
    loaded = loaded_modules(module, tuple(top_levels), cwd=cwd)
    assert not loaded, f"{module} lädt {', '.join(sorted({name.split('.')[0] for name in loaded}))}: {reason}"


def assert_import_loads_no_tk(module: str, *, cwd: Path) -> None:
    """Assert that importing *module* in a fresh interpreter loads no Tk module.

    Args:
        module: Dotted module name, e.g. ``"korrektor.api"``.
        cwd: Working directory of the probe (see :func:`loaded_tk_modules`).

    Raises:
        AssertionError: The import loaded ``tkinter`` (the message names the modules).
    """
    loaded = loaded_tk_modules(module, cwd=cwd)
    assert not loaded, f"{module} lädt Tk ({', '.join(loaded)}); öffentliche Eingänge müssen Tk-frei bleiben"


def imported_top_levels(tree: ast.AST) -> set[str]:
    """Top-level package names imported anywhere in *tree* (absolute imports only).

    Relative imports (``from . import x``) stay inside the app and are skipped.

    Args:
        tree: Parsed module (e.g. from ``ast.parse``).

    Returns:
        Names such as ``{"tkinter", "korrektor"}``.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def find_imports_of(package_dir: Path, forbidden: str, *, extra_files: Iterable[Path] = ()) -> list[str]:
    """List the files below *package_dir* (plus *extra_files*) that import *forbidden*.

    Args:
        package_dir: The app's package directory, e.g. ``REPO_ROOT / "korrektor"``.
        forbidden: Top-level package that must not be imported, e.g. ``"schulpilot"``.
        extra_files: Further files to check, typically the start script next to the
            package (``korrektor.py``).

    Returns:
        Offending files as keys relative to the parent of *package_dir*
        (``korrektor/x.py``), sorted; empty when the rule holds.
    """
    package_dir = Path(package_dir)
    files = [*python_files(package_dir), *(Path(path) for path in extra_files)]
    offenders = [
        report_key(path, package_dir).replace("\\", "/")
        for path in files
        if forbidden in imported_top_levels(parse_source(path)[1])
    ]
    return sorted(offenders)
