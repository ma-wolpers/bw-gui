"""Where an app keeps its own data: ``AppPaths`` (moved from ``bw_libs/app_paths.py``).

The five byte-identical copies in Blattwerk, Korrektor, Kursplaner, Namenfit and
Kartograph are replaced app by app (bw-gui plan 4.2); their behaviour is kept
(Kursplaner ``tests/test_atomic_write_text.py``, plan 4.0 commit 0a):

* A portable marker (default ``.portable``) found in the start folder or any parent
  makes ``<root>/.appdata/<name>`` the data folder.
* Otherwise Windows uses ``%APPDATA%/<name>``; without ``APPDATA`` (and on other
  systems) ``~/.<name in lower case>``.
* ``discover`` creates the folder by default (``ensure=True``), exactly as before.
  ``ensure=False`` is only for callers that must not create anything yet (the
  Blattwerk config migration, aiza's settings loader).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .errors import to_file_service_error

__all__ = ["AppPaths"]


@dataclass(frozen=True)
class AppPaths:
    """Resolved data folder of one application.

    Attributes:
        app_name: Name of the application, also the data folder's name.
        data_dir: The folder the app keeps its settings and state in.
        portable_root: The folder holding the portable marker, or ``None``.
    """

    app_name: str
    data_dir: Path
    portable_root: Path | None = None

    @classmethod
    def discover(
        cls,
        app_name: str,
        portable_markers: tuple[str, ...] = (".portable",),
        start_dir: Path | None = None,
        *,
        ensure: bool = True,
    ) -> AppPaths:
        """Find the data folder by portable marker or the platform default.

        Args:
            app_name: Name of the application; used as the data folder name.
            portable_markers: Marker file names that make a folder the portable root.
            start_dir: Folder to start the marker search from; defaults to the cwd.
            ensure: Create the data folder (default, as before). ``False`` only resolves.

        Raises:
            ValueError: *app_name* is empty.
            FileServiceError: The data folder could not be created.

        Example:
            >>> AppPaths.discover("Kursplaner").data_dir  # doctest: +SKIP
            WindowsPath('C:/Users/<user>/AppData/Roaming/Kursplaner')
        """
        if not app_name or not app_name.strip():
            raise ValueError("app_name must be a non-empty string")
        portable_root = _find_portable_root((start_dir or Path.cwd()).resolve(), portable_markers)
        data_dir = portable_root / ".appdata" / app_name if portable_root else _default_data_dir(app_name)
        if ensure:
            try:
                data_dir.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                raise to_file_service_error(error, data_dir) from error
        return cls(app_name=app_name, data_dir=data_dir, portable_root=portable_root)


def _find_portable_root(start: Path, markers: tuple[str, ...]) -> Path | None:
    current = start
    while True:
        if any(marker and (current / marker).exists() for marker in markers):
            return current
        if current.parent == current:
            return None
        current = current.parent


def _default_data_dir(app_name: str) -> Path:
    normalized_name = app_name.strip()
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / normalized_name
    return Path.home() / f".{normalized_name.lower()}"
