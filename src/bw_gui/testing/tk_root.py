"""Create a real Tk root for a test, skipping only for environmental reasons (consumer test helper).

Tests with a real Tk interpreter hit two failures that say nothing about the code
under test:

* **No display** (headless CI runners, SSH sessions): Tk raises ``TclError``
  "no display name and no $DISPLAY environment variable" or "couldn't connect to
  display". The test cannot run, so it is skipped.
* **Tcl init race** (Windows): creating several interpreters in one process
  intermittently fails with "Can't find a usable init.tcl" / "invalid command
  name tcl_findLibrary" (also ``tk.tcl``/``auto.tcl``). That is retried; if it persists,
  the test is skipped. This is the one list of race markers for bw-gui and every app.

Every other ``TclError`` is a real failure and propagates unchanged -- a
blanket ``except TclError: skip`` would hide a broken widget setup as "skipped".

:func:`default_root` makes one root Tk's *default root* for a block: code that creates
images, fonts or variables without ``master`` uses the default root, which is the
first root of the process. A test that builds an app into a second root (e.g. a
``ModuleHost`` while a session window exists) needs it, and must never leave a
destroyed root behind as the default.
"""

from __future__ import annotations

import tkinter
from contextlib import contextmanager
from typing import Any, Callable, Iterator, TypeVar

__all__ = ["create_tk_root", "default_root", "is_missing_display", "is_tcl_init_race"]

T = TypeVar("T")

_DISPLAY_MARKERS = ("no display name", "couldn't connect to display")
_INIT_RACE_MARKERS = ("usable", "tcl_findLibrary", "init.tcl", "tk.tcl", "auto.tcl")


def is_missing_display(error: BaseException) -> bool:
    """Return whether *error* means that Tk found no display to connect to.

    Args:
        error: The exception raised while creating the interpreter.
    """
    return isinstance(error, tkinter.TclError) and any(m in str(error) for m in _DISPLAY_MARKERS)


def is_tcl_init_race(error: BaseException) -> bool:
    """Return whether *error* is the known, retryable Tcl init race on Windows.

    Args:
        error: The exception raised while creating the interpreter.
    """
    return isinstance(error, tkinter.TclError) and any(m in str(error) for m in _INIT_RACE_MARKERS)


def create_tk_root(factory: Callable[[], T] = tkinter.Tk, *, attempts: int = 3) -> T:
    """Call *factory* to create a Tk root; retry the init race, skip without a display.

    Args:
        factory: Creates the root, e.g. ``tkinter.Tk``, ``bw_gui.runtime.create_root``
            or a whole app class whose constructor creates its own root.
        attempts: How often the known init race is retried before the test is skipped.

    Returns:
        Whatever *factory* returned.

    Raises:
        pytest.skip.Exception: No display is available, or the init race persisted.
        tkinter.TclError: Any other Tk error (a real failure of the code under test).
    """
    import pytest  # only needed inside a test run; keeps the module importable without pytest

    for attempt in range(attempts):
        try:
            return factory()
        except tkinter.TclError as error:
            if is_missing_display(error):
                pytest.skip(f"no Tk display available: {error}")
            if not is_tcl_init_race(error):
                raise
            if attempt == attempts - 1:
                pytest.skip(f"Tcl init race persisted after {attempts} attempts: {error}")
    raise AssertionError("attempts must be at least 1")


def _alive(root: Any) -> bool:
    """True while *root* still exists in Tk (a destroyed root raises ``TclError``)."""
    try:
        return bool(root.winfo_exists())
    except tkinter.TclError:
        return False


@contextmanager
def default_root(root: Any) -> Iterator[Any]:
    """Make *root* Tk's default root inside the ``with`` block (images, fonts, variables without ``master``).

    Afterwards the previous default root comes back only if it is still alive, else
    there is none (``None``), so the next ``Tk()`` becomes the default again. That is
    the trap of a plain ``monkeypatch.setattr(tkinter, "_default_root", root)``:
    ``Tk()`` already made *root* the default if it was the first root, so the
    "previous" value restored after the test is *root* itself, destroyed by then,
    and every later ``nametofont()`` fails with "application has been destroyed".

    Args:
        root: A ``tkinter.Tk`` (or ``TkRootHost.tk_root``); destroying it inside the block is fine.
    """
    previous = tkinter._default_root
    tkinter._default_root = root
    try:
        yield root
    finally:
        tkinter._default_root = previous if previous is not None and _alive(previous) else None
