"""Reading files: bytes, text, JSON, and the explicit "or default" variants.

Replaces Kursplaner ``bw_libs/safe_read.py``. The difference that matters: the old
``read_or_default`` swallowed **every** exception, including programming errors. Here a
default is returned only for the failure categories the caller names in ``tolerate``
(``FILE_SERVICE_CONTRACT.md``, "Reading"):

* ``"missing"``  -- the file does not exist (``FileMissingError``);
* ``"unreadable"`` -- it exists but cannot be read (access, lock, I/O: every other
  ``FileServiceError`` except a parse error);
* ``"invalid"``  -- it was read but its content is not valid (``FileParseError``:
  undecodable text, invalid JSON, or an exception listed in ``parse_errors``).

``tolerate`` has no default, so every call site states what it accepts. Anything else
-- above all ``TypeError``/``AttributeError`` from a buggy ``parse`` -- propagates.
Text is decoded as ``Path.read_text`` does (universal newlines: ``\\r\\n`` becomes
``\\n``).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Literal, TypeVar

from . import _platform_share
from .errors import FileMissingError, FileParseError, FileServiceError, to_file_service_error

__all__ = [
    "Tolerated",
    "read_bytes",
    "read_json",
    "read_json_or_default",
    "read_or_default",
    "read_parsed",
    "read_text",
    "read_text_or_default",
]

T = TypeVar("T")
Tolerated = Literal["missing", "unreadable", "invalid"]
_CATEGORIES = frozenset({"missing", "unreadable", "invalid"})


def read_bytes(path: Path) -> bytes:
    """Return the content of *path*; others may replace, rename or delete it meanwhile.

    On Windows the file is opened with delete sharing (``_platform_share``): reading
    never makes an atomic write, ``move`` or ``delete_file`` of the same file fail -
    in this app or another one (e.g. a background preload next to the writer).

    Raises:
        FileServiceError: ``FileMissingError``, ``FileAccessError``/``FileLockedError`` ...
    """
    try:
        return _platform_share.read_file(Path(path))
    except OSError as error:
        raise to_file_service_error(error, path) from error


def read_text(path: Path, *, encoding: str = "utf-8") -> str:
    """Return the text of *path* (universal newlines).

    Raises:
        FileServiceError: The file could not be read.
        FileParseError: The bytes are not valid *encoding*.
    """
    data = read_bytes(path)
    try:
        return data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as error:
        raise FileParseError(f"Die Datei „{Path(path).name}“ ist keine gültige Textdatei.", path=path) from error


def read_parsed(
    path: Path,
    parse: Callable[[str], T],
    *,
    parse_errors: tuple[type[Exception], ...],
    encoding: str = "utf-8",
) -> T:
    """Read *path* as text and return ``parse(text)``.

    Args:
        path: The file to read.
        parse: Turns the text into the result (YAML head, CSV rows, ...).
        parse_errors: Exceptions of *parse* that mean "content invalid"; they become
            ``FileParseError``. Every other exception of *parse* propagates unchanged.
        encoding: Text encoding.

    Raises:
        FileServiceError: The file could not be read.
        FileParseError: The text is undecodable or *parse* raised one of *parse_errors*.
    """
    text = read_text(path, encoding=encoding)
    try:
        return parse(text)
    except parse_errors as error:
        raise FileParseError(f"Der Inhalt von „{Path(path).name}“ ist ungültig: {error}", path=path) from error


def read_json(path: Path, *, encoding: str = "utf-8") -> object:
    """Read and parse a JSON file.

    Raises:
        FileServiceError: The file could not be read.
        FileParseError: The content is not valid JSON.
    """
    return read_parsed(path, json.loads, parse_errors=(ValueError,), encoding=encoding)


def _category(error: FileServiceError) -> Tolerated:
    if isinstance(error, FileMissingError):
        return "missing"
    if isinstance(error, FileParseError):
        return "invalid"
    return "unreadable"


def read_or_default(
    path: Path,
    default: T,
    *,
    tolerate: Collection[Tolerated],
    parse: Callable[[str], T] | None = None,
    parse_errors: tuple[type[Exception], ...] = (),
    encoding: str = "utf-8",
) -> T:
    """Read (and parse) *path*; return *default* only for the tolerated failures.

    Args:
        path: The file to read.
        default: Returned when reading fails in one of the *tolerate* categories.
        tolerate: Any of ``"missing"``, ``"unreadable"``, ``"invalid"`` (no default).
        parse: Optional parser of the text, as in :func:`read_parsed`; without it the
            text itself is returned.
        parse_errors: Exceptions of *parse* that count as ``"invalid"``.
        encoding: Text encoding.

    Raises:
        ValueError: *tolerate* names an unknown category.
        FileServiceError: A failure outside *tolerate*.

    Example:
        >>> read_or_default(Path("fehlt.txt"), "", tolerate={"missing"})
        ''
    """
    unknown = set(tolerate) - _CATEGORIES
    if unknown:
        raise ValueError(f"unknown tolerate categories: {sorted(unknown)}")
    try:
        if parse is None:
            return read_text(path, encoding=encoding)  # type: ignore[return-value]
        return read_parsed(path, parse, parse_errors=parse_errors, encoding=encoding)
    except FileServiceError as error:
        if _category(error) in tolerate:
            return default
        raise


def read_text_or_default(path: Path, default: str | None, *, tolerate: Collection[Tolerated], encoding: str = "utf-8"):
    """:func:`read_text`, but *default* for the tolerated failures."""
    return read_or_default(path, default, tolerate=tolerate, encoding=encoding)


def read_json_or_default(path: Path, default: T, *, tolerate: Collection[Tolerated], encoding: str = "utf-8") -> T:
    """:func:`read_json`, but *default* for the tolerated failures."""
    return read_or_default(path, default, tolerate=tolerate, parse=json.loads, parse_errors=(ValueError,), encoding=encoding)
