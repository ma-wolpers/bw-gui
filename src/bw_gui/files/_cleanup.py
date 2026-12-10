"""The one cleanup rule of ``bw_gui.files`` (``FILE_SERVICE_CONTRACT.md``, "Cleanup").

* After **success**, a failing cleanup never fails the operation; it is logged. A
  viewer, virus scanner or Chrome's crash handler may hold a temp file for a moment
  (Blattwerk ``b1c4fee``); the user's result is already in place.
* After a **failure**, the original exception stays primary; the cleanup error is
  attached to it with ``add_note`` so it is not lost.

Only ``OSError`` counts as a cleanup failure; anything else is a programming error and
propagates.
"""

from __future__ import annotations

import logging
import os
import shutil
from collections.abc import Callable
from pathlib import Path

from . import _platform_ops

LOGGER = logging.getLogger("bw_gui.files")


def run_cleanup(action: Callable[[], object], *, what: str, failure: BaseException | None) -> None:
    """Run *action* under the cleanup rule.

    Args:
        action: The cleanup step (delete a temp file or folder).
        what: Short description for log and note, e.g. ``"Hilfsdatei .x.tmp"``.
        failure: The exception the operation is failing with, or ``None`` after success.
    """
    try:
        action()
    except OSError as error:
        message = f"Aufräumen fehlgeschlagen ({what}): {error}"
        if failure is None:
            LOGGER.warning(message)
        else:
            failure.add_note(message)


def remove_file(path: Path, *, failure: BaseException | None, clear_readonly: bool = False) -> None:
    """Delete *path* if it exists, under the cleanup rule.

    Args:
        path: The file to delete -- always a temp file ``files`` created itself.
        failure: The exception the operation is failing with, or ``None``.
        clear_readonly: Lift the write protection first. Only for the operation's own
            temp (``copy_file`` gives it the source's mode before publishing); a user's
            file is never unprotected.
    """

    def _remove() -> None:
        try:
            if clear_readonly and _platform_ops.readonly_state(path):
                _platform_ops.set_readonly(path, False)
            os.remove(path)
        except FileNotFoundError:
            pass

    run_cleanup(_remove, what=f"Hilfsdatei {path.name}", failure=failure)


def remove_tree(path: Path, *, failure: BaseException | None) -> None:
    """Delete the folder *path* with its content, under the cleanup rule."""

    def _remove() -> None:
        if os.path.lexists(path):
            shutil.rmtree(path)

    run_cleanup(_remove, what=f"Hilfsordner {path.name}", failure=failure)
