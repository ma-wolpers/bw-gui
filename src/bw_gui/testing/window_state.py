"""Window-wide Tk state, for the guard "building a module leaves the window alone".

In a ``ModuleHost`` every module shares one Tk interpreter and one root. Some Tk state
exists once per interpreter, so whatever one module sets there applies to every
module: the ttk theme and the options of the base ttk styles and bw-gui's surfaces,
``tk scaling``, the shared text field font, the root's close handler, its callback
error handler and its icon. ``MODULE_HOST_CONTRACT.md`` (invariants 4 and 5) gives all
of it to the host. Invariant 11 enforces that with this module: each app's
``gui_module`` test takes :func:`window_wide_state` before and after its module is
built and shown and asserts :func:`changed_window_wide_state` is empty.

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

from bw_gui.theming._surfaces import SURFACE_COLOURS
from bw_gui.theming._text_font import TEXT_FONT_NAME, ensure_text_font
from bw_gui.theming._ttk_baseline import CLAM_STYLE_NAMES

__all__ = ["SHARED_STYLE_NAMES", "changed_window_wide_state", "window_wide_state"]

SHARED_STYLE_NAMES: tuple[str, ...] = tuple(dict.fromkeys((*CLAM_STYLE_NAMES, "Treeview.Heading", *SURFACE_COLOURS)))
"""Style names every module of one window shares: the clam styles bw-gui themes, the
tree heading and bw-gui's surfaces (``Panel.TFrame``, ``Toolbar.TFrame`` …)."""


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
        ``{key: value}``; keys are ``"ttk theme"``, ``"style <name>"`` for every name in
        :data:`SHARED_STYLE_NAMES`, ``"tk scaling"``, ``"text font"``,
        ``"close handler"``, ``"callback error handler"`` and ``"icon"``.
    """
    ensure_text_font(root)
    state = {"ttk theme": root.tk.eval("ttk::style theme use")}
    for name in SHARED_STYLE_NAMES:
        options = root.tk.eval(f"ttk::style configure {{{name}}}")
        maps = root.tk.eval(f"ttk::style map {{{name}}}")
        state[f"style {name}"] = f"{options} | {maps}"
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
