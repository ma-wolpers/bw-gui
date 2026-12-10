"""One file walker and one read rule for the AST guards in ``bw_gui.testing``.

Every guard (``tk_usage_guard``, ``tk_state_guard``, ``checkbutton_guard``,
``scrollbar_guard``, ``filesystem_guard``) scans the same consumer files the same way:

* **Walker:** all ``*.py`` below the app root, sorted, without ``__pycache__``
  (:func:`python_files`).
* **Read rule:** UTF-8 with an optional BOM (``utf-8-sig``) -- some consumer files start
  with one, and ``ast.parse`` rejects a BOM in a ``str`` (:func:`read_source`).
* **Result keys:** the path relative to the app root's *parent*, e.g.
  ``app/core/x.py`` (:func:`report_key`).
* **Parse once:** a consumer suite runs several guards over the same files; the parsed
  tree is cached by file *content* (:func:`parse_text`), so each distinct source is
  parsed once per process. Keying on the content instead of ``mtime`` stays correct when
  a test rewrites a file faster than the file system's time stamp resolution.

The cached trees are shared between guards and therefore **read-only**: a guard may
walk them and build new nodes, but never mutate a node it got from here.
"""

from __future__ import annotations

import ast
from functools import lru_cache
from pathlib import Path

__all__ = ["parse_source", "parse_text", "python_files", "read_source", "report_key"]

_PARSE_CACHE_SIZE = 4096


def python_files(app_root: Path) -> list[Path]:
    """All ``*.py`` files below *app_root*, sorted, ``__pycache__`` excluded.

    Args:
        app_root: Package directory a guard scans (e.g. ``REPO_ROOT / "app"``).

    Returns:
        The file paths in a stable order, so guard results are reproducible.
    """
    return [path for path in sorted(Path(app_root).rglob("*.py")) if "__pycache__" not in path.parts]


def report_key(path: Path, app_root: Path) -> str:
    """Key of *path* in a guard result: relative to the parent of *app_root*.

    Example:
        >>> report_key(Path("/r/app/core/x.py"), Path("/r/app")).replace("\\\\", "/")
        'app/core/x.py'
    """
    return str(Path(path).relative_to(Path(app_root).parent))


def read_source(path: Path) -> str:
    """Source text of *path*, decoded as UTF-8 with an optional BOM stripped."""
    return Path(path).read_text(encoding="utf-8-sig")


def parse_text(source: str, filename: str = "<source>") -> ast.Module:
    """Parsed tree of *source*; identical sources are parsed only once per process.

    Args:
        source: Python source (already BOM-free, see :func:`read_source`).
        filename: Shown in a ``SyntaxError``; part of the cache key.

    Returns:
        A shared, read-only ``ast.Module``.

    Raises:
        SyntaxError: *source* is not valid Python (not cached, raised again next time).
    """
    return _parse_cached(source, filename)


def parse_source(path: Path) -> tuple[str, ast.Module]:
    """Read *path* with the common read rule and return ``(source, shared tree)``."""
    source = read_source(path)
    return source, parse_text(source, str(path))


@lru_cache(maxsize=_PARSE_CACHE_SIZE)
def _parse_cached(source: str, filename: str) -> ast.Module:
    return ast.parse(source, filename=filename)
