"""Writing files atomically: ``atomic_output_path`` and the ``atomic_write_*`` helpers.

One mechanism for every write that replaces or creates a whole file
(``FILE_SERVICE_CONTRACT.md``, "Atomic writing"):

1. The content goes to a hidden sibling ``.{stem}.{token}.tmp{suffix}`` in the target
   folder (same file system, so the final step is a rename, never a copy).
2. The temp is ``fsync``-ed (always; +0.9 ms per file, spike 2026-12-10).
3. It is published: ``REPLACE`` swaps it in atomically (``_platform_share.replace_file``:
   POSIX rename on Windows, so a reader of the old file does not block it); ``REFUSE``
   uses the no-replace rename and raises ``FileAlreadyExistsError`` if the target
   exists -- checked by the rename itself, so there is no gap between "check" and
   "write". A short lock (virus scanner, sync client) is retried (``_lock_retry``).

If anything fails, the target is unchanged and the temp is removed under the cleanup
rule (``_cleanup``). The parent folder is created if missing (kept from
``bw_libs/app_paths.py``). The temp is a fresh file, so the target never inherits
mode bits from it; a write-protected target fails with ``FileReadOnlyError`` and is
never unprotected silently.

``atomic_write_text``/``atomic_write_json`` keep the golden bytes of the old helpers:
UTF-8 without BOM, line endings exactly as given, JSON with ``indent=2``,
``ensure_ascii=False`` and no final newline.

GRENZE: Atomic only on the same local file system; network and cloud folders may show
intermediate states.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from enum import Enum
from pathlib import Path
from typing import Any, TextIO

from . import _cleanup, _platform_ops, _platform_share
from ._lock_retry import retry_while_locked
from .errors import to_file_service_error

__all__ = [
    "OnExisting",
    "atomic_output_path",
    "atomic_write_bytes",
    "atomic_write_json",
    "atomic_write_text",
    "bytes_writer",
    "open_append_stream",
    "temp_name_for",
]


class OnExisting(Enum):
    """What publishing does when the target already exists."""

    REPLACE = "replace"
    REFUSE = "refuse"


def temp_name_for(target: Path, token: str | None = None) -> Path:
    """The hidden temp sibling of *target*: ``.{stem}.{token}.tmp{suffix}``.

    The suffix stays last so libraries that pick the format by extension (Pillow,
    matplotlib, PyMuPDF) write the right format into the temp.
    """
    token = token or secrets.token_hex(4)
    return target.with_name(f".{target.stem}.{token}.tmp{target.suffix}")


def ensure_parent(target: Path) -> None:
    """Create the folder of *target* if missing (package-internal).

    Raises:
        FileServiceError: The folder could not be created.
    """
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise to_file_service_error(error, target.parent) from error


def publish_temp(temp: Path, target: Path, on_existing: OnExisting, *, sync: bool = True) -> None:
    """Publish the finished *temp* as *target* (package-internal; ``ops.copy_file`` uses it).

    Args:
        temp: The written temp sibling of *target*.
        target: The final file.
        on_existing: ``REPLACE`` swaps it in, ``REFUSE`` never overwrites.
        sync: ``fsync`` the temp first (``False`` only if the caller already did).

    A lock on the way (another handle on *target* or *temp*) is retried briefly
    (``_lock_retry``); a lasting one ends in ``FileLockedError``.

    Raises:
        RuntimeError: *temp* does not exist (nothing was written).
        FileServiceError: Publishing failed; *temp* is left for the caller to clean up.
    """
    if not temp.exists():
        raise RuntimeError(f"atomic_output_path: nothing was written to {temp.name}")
    try:
        if sync:
            _platform_ops.fsync_file(temp)
        if on_existing is OnExisting.REFUSE:
            retry_while_locked(lambda: _platform_ops.rename_no_replace(temp, target), target)
        else:
            retry_while_locked(lambda: _platform_share.replace_file(temp, target), target)
    except OSError as error:
        raise to_file_service_error(error, target) from error


@contextmanager
def atomic_output_path(target: Path, *, on_existing: OnExisting = OnExisting.REPLACE) -> Iterator[Path]:
    """Yield a temp path to write to; publish it to *target* when the block succeeds.

    For writers that want a path (``fitz`` ``save``, ``savefig``, ``Image.save``,
    Chrome's PDF output).

    Args:
        target: The file to create or replace.
        on_existing: ``REPLACE`` (default) or ``REFUSE`` (never overwrite).

    Raises:
        FileServiceError: The folder could not be created or the result not published
            (``FileReadOnlyError``, ``FileLockedError``, ``FileAlreadyExistsError`` ...).
        RuntimeError: The block finished without writing the temp file.

    Example:
        >>> with atomic_output_path(Path("blatt.pdf")) as temp:  # doctest: +SKIP
        ...     document.save(temp)
    """
    target = Path(target)
    ensure_parent(target)
    temp = temp_name_for(target)
    try:
        yield temp
        publish_temp(temp, target, on_existing)
    except BaseException as failure:
        _cleanup.remove_file(temp, failure=failure)
        raise


def atomic_write_bytes(target: Path, data: bytes, *, on_existing: OnExisting = OnExisting.REPLACE) -> None:
    """Write *data* to *target* atomically (see module docstring)."""
    with atomic_output_path(target, on_existing=on_existing) as temp:
        try:
            _write_new_file(temp, data)
        except OSError as error:
            raise to_file_service_error(error, target) from error


def bytes_writer(data: bytes) -> Callable[[Path], None]:
    """A writer for ``ExportService`` that puts the finished *data* into the temp it gets.

    For content that is already complete in memory (a ZIP built in ``io.BytesIO``, a
    PNG, an encoded CSV): the app renders without touching the file system, and only
    this writer -- inside the file layer -- writes. The temp path is fresh, so the file
    is created exclusively (``"xb"``).

    An ``OSError`` is left as it is: the export service classifies it (category
    ``io``) and names the target, which the writer does not know.

    Example:
        >>> ExportService().export_file("png", target, bytes_writer(zip_bytes),  # doctest: +SKIP
        ...                             on_existing=OnExisting.REPLACE, container=Container.ZIP)
    """
    payload = bytes(data)

    def write(temp: Path) -> None:
        """Create *temp* with the captured bytes."""
        _write_new_file(temp, payload)

    return write


def _write_new_file(path: Path, data: bytes) -> None:
    """Create *path* exclusively and write *data* (the shared core of both writers above)."""
    with open(path, "xb") as handle:
        handle.write(data)


def atomic_write_text(
    target: Path, text: str, encoding: str = "utf-8", *, on_existing: OnExisting = OnExisting.REPLACE
) -> None:
    """Write *text* atomically; line endings are written exactly as given (no translation).

    Raises:
        TypeError: *text* is not a ``str``.
        FileServiceError: The file could not be written.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be str, not {type(text).__name__}")
    atomic_write_bytes(target, text.encode(encoding), on_existing=on_existing)


def atomic_write_json(
    target: Path,
    payload: Any,
    *,
    ensure_ascii: bool = False,
    indent: int = 2,
    on_existing: OnExisting = OnExisting.REPLACE,
) -> None:
    """Serialize *payload* as JSON (``indent=2``, no final newline) and write it atomically."""
    content = json.dumps(payload, ensure_ascii=ensure_ascii, indent=indent)
    atomic_write_text(target, content, encoding="utf-8", on_existing=on_existing)


@contextmanager
def open_append_stream(target: Path, *, encoding: str = "utf-8") -> Iterator[TextIO]:
    """Open *target* for appending text (log-like files), creating folder and file.

    Not atomic by nature: each write adds to the end. Line endings are written as
    given (``newline=""``).

    Raises:
        FileServiceError: The file could not be opened.
    """
    target = Path(target)
    ensure_parent(target)
    try:
        handle = open(target, "a", encoding=encoding, newline="")
    except OSError as error:
        raise to_file_service_error(error, target) from error
    with handle:
        yield handle
