"""Bundled, read-only app files (icons, fonts, JSON resources, MathJax): ``AssetRoot``.

Exception class 4 of Prinzip F (``FILE_SERVICE_CONTRACT.md``): an app may locate its
own bundled files from ``__file__``, but only by handing ``__file__`` to ``AssetRoot``.
Everything else goes through the root:

* ``read_bytes``/``read_text`` with a process-wide byte cache (speed check S6). Assets
  do not change while the program runs, so each file is read once.
* ``path_for_library`` for libraries that insist on a path (Tk ``PhotoImage(file=)``,
  ``reportlab`` ``registerFont``, Chrome/MathJax). The file must exist.

Nothing here writes. A name may not leave the root (``..`` or an absolute path raise
``ValueError``), so an asset lookup can never reach user data.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .errors import FileMissingError
from .read import read_bytes as _read_file_bytes

__all__ = ["AssetRoot"]


@lru_cache(maxsize=256)
def _cached_bytes(path: Path) -> bytes:
    return _read_file_bytes(path)


class AssetRoot:
    """A folder of bundled files next to a module.

    Example:
        >>> ICONS = AssetRoot(__file__, "icons")  # doctest: +SKIP
        >>> png = ICONS.read_bytes("save.png")  # doctest: +SKIP
    """

    def __init__(self, anchor: str | Path, relative: str | Path = ".") -> None:
        """Resolve the root as ``<folder of anchor>/<relative>``.

        Args:
            anchor: The calling module's ``__file__``.
            relative: Sub-folder of the module's folder (``".."`` allowed here, once).
        """
        self.root = (Path(anchor).resolve().parent / relative).resolve()

    def _path(self, name: str | Path) -> Path:
        candidate = (self.root / name).resolve()
        if Path(name).is_absolute() or not candidate.is_relative_to(self.root):
            raise ValueError(f"asset name leaves its root: {name}")
        return candidate

    def read_bytes(self, name: str | Path) -> bytes:
        """The content of the asset *name* (cached for the process).

        Raises:
            ValueError: *name* leaves the root.
            FileServiceError: The asset is missing or unreadable.
        """
        return _cached_bytes(self._path(name))

    def read_text(self, name: str | Path, *, encoding: str = "utf-8") -> str:
        """The asset *name* decoded as text (universal newlines)."""
        text = self.read_bytes(name).decode(encoding)
        return text.replace("\r\n", "\n").replace("\r", "\n")

    def path_for_library(self, name: str | Path) -> Path:
        """The path of the existing asset *name*, for libraries that need a path.

        Raises:
            ValueError: *name* leaves the root.
            FileMissingError: The asset does not exist.
        """
        path = self._path(name)
        if not path.exists():
            raise FileMissingError(f"Die Programmdatei „{path.name}“ fehlt.", path=path)
        return path
