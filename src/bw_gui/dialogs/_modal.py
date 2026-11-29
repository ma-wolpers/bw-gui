"""Modal mechanics shared by every dialog service: parent resolution, overlay tracking, Enter/Escape.

One home for what the message, text prompt, form and choice dialogs all need, so the
form dialog (``form_dialog.py``) and the services (``service.py``) use the same code
instead of copies. ``service.py`` re-exports these names for existing imports.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import tkinter as tk


ModalCallback = Callable[[], Any]


def _bind_dialog_keys(dialog: tk.Toplevel, *, on_enter: Callable[[], Any] | None, on_escape: Callable[[], Any]) -> None:
    """Enter/Escape of a ``simpledialog`` dialog through a window binder (keyboard contract).

    Replaces the raw ``<Return>``/``<Escape>`` bindings the stdlib puts on the dialog
    toplevel (removed first: bw-gui owns the keyboard bindings of a toplevel tag). The
    binder consumes the key, so Escape never reaches an application shortcut behind the
    dialog. Like the former Tk bindings, both also work in the entry; Escape tolerates
    additionally held Shift/Ctrl/Alt, Enter tolerates Shift.
    """
    from bw_gui.contracts.events import EventResult
    from bw_gui.contracts.key_spec import Key, KeySpec, Mod
    from bw_gui.runtime.shortcuts import WindowShortcutBinder

    for sequence in ("<Return>", "<Escape>"):
        dialog.unbind(sequence)

    def _consume(action: Callable[[], Any]) -> Callable[[object], EventResult]:
        def _handler(_event: object) -> EventResult:
            action()
            return EventResult.HANDLED

        return _handler

    binder = WindowShortcutBinder(dialog)
    binder.bind(KeySpec(Key.ESCAPE, (), (Mod.CTRL, Mod.ALT, Mod.SHIFT)), _consume(on_escape),
                binding_id="bw_gui.dialog.cancel", intent="bw_gui.dialog.cancel", allow_when_text_input=True)
    if on_enter is not None:
        binder.bind(KeySpec(Key.ENTER, (), (Mod.SHIFT,)), _consume(on_enter),
                    binding_id="bw_gui.dialog.ok", intent="bw_gui.dialog.ok", allow_when_text_input=True)


def _resolve_parent(parent: object | None) -> object | None:
    """Return ``parent``, or Tk's default root when none is given."""
    if parent is not None:
        return parent
    return tk._default_root


def _run_modal(parent: object | None, title: str, callback: ModalCallback) -> Any:
    """Run a blocking native dialog as a modal invocation on the overlay stack.

    Native message/file dialogs have no Tk toplevel, so they are registered as
    ``MODAL_DIALOG`` with ``toplevel=None`` for exactly the duration of the call
    (OVERLAY_STACK_CONTRACT.md); a parent's own ``_run_modal_dialog_call`` tracking
    still runs as before.
    """
    from bw_gui.runtime.overlay_stack import OverlayCategory, register_overlay

    resolved_parent = _resolve_parent(parent)
    anchor = getattr(resolved_parent, "tk_root", resolved_parent)
    invocation = None
    if isinstance(anchor, tk.Misc):
        invocation = register_overlay(anchor, OverlayCategory.MODAL_DIALOG, toplevel=None)
    try:
        if resolved_parent is not None and hasattr(resolved_parent, "_run_modal_dialog_call"):
            return resolved_parent._run_modal_dialog_call(title, callback)
        return callback()
    finally:
        if invocation is not None:
            invocation.remove()
