"""Overlay stack with semantic categories (``docs/OVERLAY_STACK_CONTRACT.md``).

One stack per interpreter (on the root, decision 31) replaces
``ScrollablePopupWindow._open_popups`` and the consumer-side toplevel scans. Overlays
register themselves at construction and unregister via their ``Subscription``
(automatically on ``<Destroy>``).

Categories keep today's semantics:

* ``MODAL_DIALOG`` -- grabbing popups (``ScrollablePopupWindow``), the settings dialog,
  native message/file dialogs run through ``_run_modal``. Native dialogs have no Tk
  toplevel: their entry is a *modal invocation* with ``toplevel=None``, which is only
  allowed for this category and registered for the duration of the blocking call.
* ``NON_MODAL_POPUP`` -- non-grabbing tool windows.
* ``MENU`` -- ``CustomMenuBar`` popups and description flyouts.
* ``TRANSIENT`` -- tooltips, drag ghost; never part of gating.

Gating never uses one vague "anything open" flag: :func:`overlay_state` reports the
categories and consumers pick an explicit preset (:func:`blocking`).

Closing belongs to the owner: whoever registers an overlay may say how it closes
(``close=``), and :func:`close_topmost` asks for exactly that instead of destroying a
window whose owner would never learn about it.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from bw_gui.contracts.popup import POPUP_KIND_MODAL, PopupPolicy
from bw_gui.contracts.subscription import Subscription

from ._removable_bind import bind_removable
from ._tk_identity import runtime_for

__all__ = [
    "OverlayCategory",
    "OverlayEntry",
    "OverlayState",
    "blocking",
    "close_topmost",
    "modal_affecting_mode",
    "overlay_state",
    "register_overlay",
    "topmost_window",
    "unregistered_visible_toplevels",
]


class OverlayCategory(str, Enum):
    """Semantic overlay categories."""

    MODAL_DIALOG = "modal_dialog"
    NON_MODAL_POPUP = "non_modal_popup"
    MENU = "menu"
    TRANSIENT = "transient"


@dataclass(frozen=True)
class OverlayEntry:
    """One open overlay; ``toplevel`` is ``None`` only for a native modal invocation.

    ``close`` is the owner's way to close it; ``None`` means destroying the toplevel is enough.
    """

    overlay_id: int
    category: OverlayCategory
    toplevel: Any
    policy: PopupPolicy | None = None
    close: Callable[[], object] | None = None


@dataclass(frozen=True)
class OverlayState:
    """Category view of the open overlays."""

    modal_dialog: bool
    menu_open: bool
    non_modal_popups: int
    modal_affecting_mode: bool
    entries: tuple[OverlayEntry, ...] = field(default=())


class _OverlayStack:
    def __init__(self) -> None:
        self.entries: list[OverlayEntry] = []
        self._ids = itertools.count(1)

    def push(
        self,
        category: OverlayCategory,
        toplevel: Any,
        policy: PopupPolicy | None,
        close: Callable[[], object] | None,
    ) -> tuple[OverlayEntry, Subscription]:
        entry = OverlayEntry(next(self._ids), category, toplevel, policy, close)
        self.entries.append(entry)

        def _remove() -> None:
            if entry in self.entries:
                self.entries.remove(entry)

        return entry, Subscription(_remove)


def _stack(widget: Any) -> _OverlayStack:
    return runtime_for(widget).part("overlays", lambda _rt: _OverlayStack())


def register_overlay(
    anchor: Any,
    category: OverlayCategory,
    *,
    toplevel: Any = None,
    policy: PopupPolicy | None = None,
    close: Callable[[], object] | None = None,
) -> Subscription:
    """Register an open overlay; the subscription ends it (also on the toplevel's ``<Destroy>``).

    Args:
        anchor: Any widget of the interpreter (the overlay's toplevel or its parent).
        toplevel: The overlay's Tk toplevel; ``None`` is only allowed for a native modal
            invocation (``MODAL_DIALOG``).
        close: How the owner closes the overlay, for :func:`close_topmost`. Needed as soon as
            closing is more than destroying the toplevel (the owner keeps state about it,
            hides instead of destroying, or asks first). It may end the registration itself.

    Raises:
        ValueError: ``toplevel=None`` with a category other than ``MODAL_DIALOG``.
    """
    category = OverlayCategory(category)
    if toplevel is None and category is not OverlayCategory.MODAL_DIALOG:
        raise ValueError("toplevel=None is only allowed for native modal invocations (MODAL_DIALOG)")
    _entry, registration = _stack(anchor).push(category, toplevel, policy, close)
    if toplevel is None:
        return registration

    def _on_destroy(event: Any) -> None:
        if event.widget is toplevel:
            registration.remove()
            subscription._invalidate()

    def _remove() -> None:
        """End the registration; a window that lives on (shown and hidden again) keeps no handler of it."""
        registration.remove()
        watch.remove()

    watch = bind_removable(toplevel, str(toplevel), "<Destroy>", _on_destroy)
    subscription = Subscription(_remove)
    return subscription


def overlay_state(widget: Any) -> OverlayState:
    """Return the category view of *widget*'s interpreter (entries in opening order)."""
    entries = tuple(_stack(widget).entries)

    def _affects(entry: OverlayEntry) -> bool:
        if entry.category is not OverlayCategory.MODAL_DIALOG:
            return False
        policy = entry.policy
        return policy is None or (policy.kind == POPUP_KIND_MODAL and policy.affects_mode)

    return OverlayState(
        modal_dialog=any(e.category is OverlayCategory.MODAL_DIALOG for e in entries),
        menu_open=any(e.category is OverlayCategory.MENU for e in entries),
        non_modal_popups=sum(e.category is OverlayCategory.NON_MODAL_POPUP for e in entries),
        modal_affecting_mode=any(_affects(e) for e in entries),
        entries=entries,
    )


def blocking(widget: Any, *, include_menus: bool = False, include_non_modal: bool = False) -> Callable[[], bool]:
    """Preset for a binder's ``dialog_open``: modal dialogs, optionally menus/non-modal popups.

    Presets reproducing today's app semantics: Blattwerk, aiza, Kursplaner and Korrektor
    count menu popups as dialogs (``include_menus=True``). ``include_non_modal`` has no
    consumer today (Korrektor's characterization showed its non-blocking tool window
    must not count). Transient overlays never count.
    """

    def _is_open() -> bool:
        state = overlay_state(widget)
        return (
            state.modal_dialog
            or (include_menus and state.menu_open)
            or (include_non_modal and state.non_modal_popups > 0)
        )

    return _is_open


def modal_affecting_mode(widget: Any) -> Callable[[], bool]:
    """Preset: a modal dialog whose policy ``affects_mode`` is open (``PopupPolicyRegistry.has_mode_blocking_popup``).

    Currently no consumer: Kursplaner's characterization showed that its former scan also
    counted menu popups, so it uses ``blocking(include_menus=True)``.
    """
    return lambda: overlay_state(widget).modal_affecting_mode


def _topmost_entry(widget: Any) -> OverlayEntry | None:
    """The most recently opened overlay that Escape may close, or ``None``.

    Candidates are entries with a toplevel whose category is not ``TRANSIENT`` (tooltips
    and drag ghosts are never Escape targets) and whose policy allows
    ``close_on_escape`` (no policy = allowed). Native modal invocations
    (``toplevel=None``) are skipped -- while they run, the application gets no keys.
    This is the stack order the former consumer popup registries used for "Escape from
    the main window closes the latest popup" (Korrektor, Blattwerk).
    """
    for entry in reversed(_stack(widget).entries):
        if entry.toplevel is None or entry.category is OverlayCategory.TRANSIENT:
            continue
        if entry.policy is not None and not entry.policy.close_on_escape:
            continue
        return entry
    return None


def topmost_window(widget: Any) -> Any | None:
    """Return the toplevel Escape may close from the main window, or ``None`` (a pure query).

    To close it, call :func:`close_topmost`; destroying the returned window bypasses its owner.
    """
    entry = _topmost_entry(widget)
    return None if entry is None else entry.toplevel


def close_topmost(widget: Any) -> bool:
    """Close the overlay :func:`topmost_window` names, the way its owner closes it.

    Calls the entry's ``close``; without one the toplevel is destroyed. Exactly one overlay
    is asked per call. An exception from ``close`` is not swallowed.

    Returns:
        ``True`` if there was an overlay to close. Its owner may still refuse, e.g. when the
        user answers a question about unsaved changes with "no"; the key press is used up
        either way. ``False`` if nothing Escape may close is open.
    """
    entry = _topmost_entry(widget)
    if entry is None:
        return False
    if entry.close is not None:
        entry.close()
    else:
        entry.toplevel.destroy()  # also ends the registration (<Destroy>)
    return True


def unregistered_visible_toplevels(widget: Any) -> list[Any]:
    """Diagnostics for tests: visible toplevels of the interpreter that are not registered.

    Lets consumer tests notice a popup that was added later without being registered.
    """
    root = runtime_for(widget).root
    registered = {str(e.toplevel) for e in _stack(widget).entries if e.toplevel is not None}
    found: list[Any] = []
    stack = list(root.winfo_children())
    while stack:
        child = stack.pop()
        stack.extend(child.winfo_children())
        if child.winfo_class() == "Toplevel" or child.winfo_toplevel() is child:
            try:
                visible = bool(child.winfo_viewable())
            except Exception:
                visible = False
            if visible and str(child) not in registered:
                found.append(child)
    return found
