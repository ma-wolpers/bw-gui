"""Short retry while another handle holds a file: one rule for writing, moving, deleting and exporting.

Virus scanners, sync clients and the Windows search indexer open fresh files for a
moment; Blattwerk's export retried such locks since 2026-10 (4 × 0.25 s). Since bw-gui
2026-12-22 every replacing write, ``move`` and ``delete_file`` does the same through
:func:`retry_while_locked`, and the export no longer has a loop of its own. Only a
**lock** is retried (``_platform_ops.access_failure`` == ``"locked"``): a missing file,
write protection or missing rights fail at once. A lock that lasts (a PDF open in a
viewer) fails after the last attempt with the normal ``FileLockedError``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from . import _platform_ops

T = TypeVar("T")

LOCK_RETRY_ATTEMPTS = 4
LOCK_RETRY_DELAY_SECONDS = 0.25


def retry_while_locked(action: Callable[[], T], path: Path) -> T:
    """Run *action*; while it fails because *path* is locked, wait and try again.

    Args:
        action: The file operation (raises plain ``OSError``).
        path: The file whose lock is judged (the target of the operation).

    Returns:
        What *action* returns.

    Raises:
        OSError: The last error -- at once if it is no lock, else after
            ``LOCK_RETRY_ATTEMPTS`` attempts.
    """
    for attempt in range(1, LOCK_RETRY_ATTEMPTS + 1):
        try:
            return action()
        except OSError as error:
            if attempt == LOCK_RETRY_ATTEMPTS or _platform_ops.access_failure(error, Path(path)) != "locked":
                raise
        time.sleep(LOCK_RETRY_DELAY_SECONDS)
    raise AssertionError("unreachable")  # pragma: no cover
