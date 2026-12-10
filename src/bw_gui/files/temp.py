"""Temporary folders and files that clean up after themselves.

Both are context managers (contract F1): the temp exists exactly as long as the
``with`` block. Cleanup follows the one rule in ``_cleanup``: after success a failing
removal is only logged (Chrome's crash handler may hold profile files for a moment,
Blattwerk ``b1c4fee``); after a failure it is attached to the original exception.

``scratch_file`` yields a **path**, not an open handle, inside its own fresh folder:
external programs (Chrome, PDF libraries) can open it on Windows, and removing the
folder removes whatever they wrote next to it.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import _cleanup
from .errors import to_file_service_error

__all__ = ["scratch_dir", "scratch_file"]


@contextmanager
def scratch_dir(prefix: str = "bw-") -> Iterator[Path]:
    """Yield a fresh, empty temp folder; remove it with its content afterwards.

    Args:
        prefix: Start of the folder name (helps to recognise leftovers).

    Raises:
        FileServiceError: The folder could not be created.
    """
    try:
        folder = Path(tempfile.mkdtemp(prefix=prefix))
    except OSError as error:
        raise to_file_service_error(error, Path(tempfile.gettempdir())) from error
    try:
        yield folder
    except BaseException as failure:
        _cleanup.remove_tree(folder, failure=failure)
        raise
    _cleanup.remove_tree(folder, failure=None)


@contextmanager
def scratch_file(name: str = "datei", *, suffix: str = "", prefix: str = "bw-") -> Iterator[Path]:
    """Yield the path of a not-yet-existing temp file ``<name><suffix>`` in its own folder.

    Args:
        name: File name without suffix.
        suffix: File suffix including the dot, e.g. ``".pdf"``.
        prefix: Start of the folder name.

    Example:
        >>> with scratch_file("druck", suffix=".pdf") as pdf:  # doctest: +SKIP
        ...     chrome.print_to_pdf(pdf)
        ...     data = read_bytes(pdf)
    """
    with scratch_dir(prefix) as folder:
        yield folder / f"{name}{suffix}"
