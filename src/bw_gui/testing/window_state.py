"""Window-wide Tk state, for the guard "building a module leaves the window alone".

In a ``ModuleHost`` every module shares one Tk interpreter and one root. Some Tk state
exists once per interpreter, so whatever one module sets there applies to every
module: the ttk theme and the options of every style bw-gui defines,
``tk scaling``, the shared text field font, the root's close handler, its callback
error handler and its icon. ``MODULE_HOST_CONTRACT.md`` (invariants 4 and 5) gives all
of it to the host. Invariant 11 enforces that with this module: each app's
``gui_module`` test takes :func:`window_wide_state` before and after its module is
built and shown and asserts :func:`changed_window_wide_state` is empty.

Standalone, bw-gui owns its styles just the same: :func:`bw_gui_style_overrides` runs an
app's theme function and reports every bw-gui style it changes.

A behavioural snapshot rather than a source scan: apps may set such state standalone
(behind ``BwBaseWindow.is_embedded``), which a scan cannot tell apart.

Usage in a consumer test::

    from bw_gui.testing.window_state import changed_window_wide_state, window_wide_state

    before = window_wide_state(host.tk_root)
    host.add_module("app", "App", build_window)
    host.show("app")
    host.tk_root.update()
    assert changed_window_wide_state(before, window_wide_state(host.tk_root)) == []

GRENZE: the window title and the menu bar are left out; the host sets them on every
``show`` (its own tests cover them). The root geometry is left out as well: packing a
module's content may legitimately change the requested size of a non-maximised root.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import lru_cache
from tkinter import ttk

from bw_gui.theming import _theme_manager
from bw_gui.theming._text_font import TEXT_FONT_NAME, ensure_text_font
from bw_gui.theming._ttk_theme import _configure_styles

from .tk_root import create_tk_root

__all__ = ["bw_gui_style_names", "bw_gui_style_overrides", "changed_window_wide_state", "window_wide_state"]


def _record_style_names(root: tk.Misc, theme_key: str | None) -> tuple[str, ...]:
    """Run bw-gui's own style part on *root* and return every style name it configures or maps.

    Only ``_configure_styles`` runs, not ``configure_ttk_theme``: theme listeners are
    process-wide, so a full switch would also run the apps' listeners and record their
    own names as bw-gui's.

    Args:
        root: Widget of the interpreter to style.
        theme_key: Theme whose values are applied.

    Returns:
        The names in first-use order, without duplicates.
    """
    names: dict[str, None] = {}
    original_configure, original_map = ttk.Style.configure, ttk.Style.map

    def configure(style, name, query_opt=None, **kw):
        names[name] = None
        return original_configure(style, name, query_opt, **kw)

    def map_(style, name, query_opt=None, **kw):
        names[name] = None
        return original_map(style, name, query_opt, **kw)

    ttk.Style.configure, ttk.Style.map = configure, map_
    try:
        _configure_styles(root, theme_key)
    finally:
        ttk.Style.configure, ttk.Style.map = original_configure, original_map
    return tuple(names)


@lru_cache(maxsize=1)
def bw_gui_style_names() -> tuple[str, ...]:
    """Every ttk style name bw-gui's theme defines: base styles, surfaces and named styles.

    Recorded from bw-gui's own code rather than listed by hand (Tk 8.6 cannot list
    styles; ``ttk::style theme styles`` does not exist there), so a style bw-gui adds
    is covered without touching this module. Recorded once per process in a separate,
    hidden interpreter with the current theme: the caller's interpreter, its styles
    and the current theme stay as they are.

    Returns:
        Names such as ``"."``, ``"TButton"``, ``"Panel.TFrame"``, ``"Action.Primary.TButton"``.
    """
    scratch = create_tk_root(tk.Tk)  # retries Windows' Tcl init race like every test root
    scratch.withdraw()
    try:
        return _record_style_names(scratch, _theme_manager._current_theme_key)
    finally:
        scratch.destroy()


def _style_value(root: tk.Misc, name: str) -> str:
    """Options and state maps of style *name* in Tcl's string form (comparable, see below)."""
    return f"{root.tk.eval(f'ttk::style configure {{{name}}}')} | {root.tk.eval(f'ttk::style map {{{name}}}')}"


def bw_gui_style_overrides(
    root: tk.Misc, apply_theme: Callable[[tk.Misc, str | None], object], theme_key: str | None = None
) -> list[str]:
    """Return every bw-gui style an app's theme function changes, standalone or embedded.

    bw-gui owns its styles in every app, standalone too (``THEME_CONTRACT.md``,
    "Style ownership"; ``MODULE_HOST_CONTRACT.md``, invariant 5): an app may add styles
    under its own names, never change one of bw-gui's. Applies bw-gui's style part to *root*, takes
    the value of each style it defines, runs *apply_theme* and compares.

    Usage in a consumer test::

        assert bw_gui_style_overrides(root, configure_app_theme, "mono_night") == []

    Args:
        root: Root of the interpreter to test (a test root, never a live window).
        apply_theme: The app's theme function, called as ``apply_theme(root, theme_key)``;
            it is expected to call ``bw_gui.theming.configure_ttk_theme`` itself.
        theme_key: Theme to test with; ``None`` uses the current one.

    Returns:
        ``"style <name>: <bw-gui value> -> <app value>"`` per changed style; empty when
        the app leaves all of bw-gui's styles alone.
    """
    names = _record_style_names(root, theme_key)
    before = {name: _style_value(root, name) for name in names}
    apply_theme(root, theme_key)
    after = {name: _style_value(root, name) for name in names}
    return [f"style {name}: {before[name]!r} -> {after[name]!r}" for name in names if before[name] != after[name]]


def _callback_handler(root: tk.Tk) -> str:
    """Name of the root's ``report_callback_exception`` (an instance override or Tk's own)."""
    handler = root.__dict__.get("report_callback_exception")
    if handler is None:
        return "tkinter default"
    return str(getattr(handler, "__qualname__", repr(handler)))


def window_wide_state(root: tk.Tk) -> dict[str, str]:
    """Return the window-wide Tk state of *root*'s interpreter as comparable strings.

    Values are Tcl's string form: Python's view of one and the same option may be ``1``
    or ``[1]`` depending on how Tcl last represented it, so a dict of Python objects
    would report differences where there are none.

    Side effect: creates bw-gui's shared text font (``BwTextFont``) with its defaults if
    it does not exist yet, exactly as the first themed text field of any app does;
    otherwise its mere creation by a module would count as a change.

    Args:
        root: The window's root (``ModuleHost.tk_root``).

    Returns:
        ``{key: value}``; keys are ``"ttk theme"``, ``"style <name>"`` for every name of
        :func:`bw_gui_style_names`, ``"tk scaling"``, ``"text font"``,
        ``"close handler"``, ``"callback error handler"`` and ``"icon"``.
    """
    ensure_text_font(root)
    state = {"ttk theme": root.tk.eval("ttk::style theme use")}
    for name in bw_gui_style_names():
        state[f"style {name}"] = _style_value(root, name)
    state["tk scaling"] = root.tk.eval("tk scaling")
    state["text font"] = root.tk.eval(f"font actual {TEXT_FONT_NAME}")
    state["close handler"] = root.tk.eval("wm protocol . WM_DELETE_WINDOW")
    state["callback error handler"] = _callback_handler(root)
    state["icon"] = root.tk.eval("wm iconbitmap .")
    return state


def changed_window_wide_state(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Return a readable line for every key of :func:`window_wide_state` that differs.

    Args:
        before: Snapshot taken before the module was built.
        after: Snapshot taken after it was built and shown.

    Returns:
        ``"<key>: <before> -> <after>"`` per changed key, in key order; empty when the
        window-wide state is unchanged.
    """
    return [f"{key}: {before.get(key)!r} -> {after.get(key)!r}"
            for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]
