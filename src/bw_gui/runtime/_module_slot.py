"""Module slots: what ``BwBaseWindow`` and the shortcut binders know about a ``ModuleHost``.

Internal (``docs/MODULE_HOST_CONTRACT.md``). A :class:`ModuleSlot` is one module of a
host window. While the host builds a module it sets the slot as the ambient "slot
being built" (:func:`building`). ``BwBaseWindow.__init__`` reads it and, instead of a
root, shell and menu bar of its own, adopts the host root, an :class:`EmbeddedShell`
and a :class:`MenuSink`, so app constructors keep their signatures.

The shortcut binders call :func:`module_of` once, when they are created, to learn
which module they belong to: the window's slot, else the slot whose frame contains
the anchor widget, else the slot being built. ``None`` means "host level": always
active, and in conflict with the definitions of every module.

This module never imports ``bw_gui.hosting``: the host talks to it through the small
:class:`ModuleHostLike` protocol, so runtime stays below the widgets layer.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Mapping, Protocol

from ._tk_identity import existing_runtime

SLOT_NEW = "new"
SLOT_BUILT = "built"
SLOT_FAILED = "failed"

SLOTS_PART = "module_slots"
"""Name of the interpreter-runtime part holding every slot of the interpreter's host."""

_BUILDING: ContextVar["ModuleSlot | None"] = ContextVar("bw_gui_module_slot", default=None)


class ModuleHostLike(Protocol):
    """What a slot needs from its host (implemented by ``bw_gui.hosting.ModuleHost``)."""

    tk_root: Any
    active_key: str | None
    theme_key: str
    retention_settings: Callable[[], Mapping[str, object]] | None

    def close(self) -> bool:
        """Close the whole window after asking every built module."""

    def set_theme(self, theme_key: str) -> None:
        """Switch the one theme of the window (root, menu bar, every built module)."""

    def refresh_menu(self, slot: "ModuleSlot") -> None:
        """Show *slot*'s current menu definitions if it is the active module."""


@dataclass(eq=False)
class ModuleSlot:
    """One module of a host window.

    Attributes:
        host: The owning host.
        key: Stable identifier (``"korrektor"``); used by ``ModuleHost.show``.
        label: Visible German name; shown in the module bar and the window title.
        factory: Zero-argument callable that builds the module (normally the app's
            ``BwBaseWindow`` subclass). Its return value is not used: the window
            registers itself in the slot while it is built.
        state: ``SLOT_NEW`` until first shown, then ``SLOT_BUILT`` or ``SLOT_FAILED``.
        frame: The host frame the module builds into (``None`` while new).
        window: The module's ``BwBaseWindow`` once built.
        menu_definitions: The module's merged menu definitions (from ``MenuSink``).
        on_close: The module's close check (``on_close`` of ``BwBaseWindow``).
        binders: Every shortcut binder that belongs to the module, disposed if the
            build fails (contract invariant 2).
        last_focus: Widget that had the focus when the module was hidden.
        files_state: The module's ``bw_gui.files`` app context and export settings
            (``files.context.ContextState``), saved when it is hidden and restored
            when it is shown (contract invariant 4); ``None`` until built.
    """

    host: ModuleHostLike
    key: str
    label: str
    factory: Callable[[], Any]
    state: str = SLOT_NEW
    frame: Any = None
    window: Any = None
    menu_definitions: tuple = ()
    on_close: Callable[[], bool | None] | None = None
    binders: list[Any] = field(default_factory=list)
    last_focus: Any = None
    files_state: Any = None

    def is_active(self) -> bool:
        """True while this module is the one shown in the host window."""
        return self.host.active_key == self.key


def building_slot() -> ModuleSlot | None:
    """The slot the host is building right now, or ``None`` (standalone or outside a build)."""
    return _BUILDING.get()


@contextmanager
def building(slot: ModuleSlot) -> Iterator[None]:
    """Make *slot* the slot being built for the duration of the ``with`` block (nesting-safe)."""
    token = _BUILDING.set(slot)
    try:
        yield
    finally:
        _BUILDING.reset(token)


def _is_inside(path: str, base: str) -> bool:
    """True if Tk path *path* is *base* or one of its descendants."""
    return path == base or path.startswith(base + ".")


def _slot_containing(anchor: Any) -> ModuleSlot | None:
    """The slot whose frame contains the widget *anchor* (Tk path prefix), else ``None``."""
    runtime = existing_runtime(anchor)
    slots = runtime.peek(SLOTS_PART) if runtime is not None else None
    if not slots:
        return None
    try:
        path = str(anchor)
    except Exception:  # noqa: BLE001 - a foreign anchor without a Tk path belongs to no module
        return None
    for slot in slots:
        if slot.frame is not None and _is_inside(path, str(slot.frame)):
            return slot
    return None


def module_of(anchor: Any) -> ModuleSlot | None:
    """The module *anchor* belongs to (window slot, containing frame, slot being built) or ``None``.

    ``getattr`` on a ``TkRootHost`` falls through to the Tk root, which has no
    ``_module_slot``, so the default is reached for plain roots and widgets.
    """
    slot = getattr(anchor, "_module_slot", None)
    if slot is not None:
        return slot
    return _slot_containing(anchor) or _BUILDING.get()


def shares_universe(first: ModuleSlot | None, second: ModuleSlot | None) -> bool:
    """Conflict rule of contract invariant 9: host scopes clash with all, modules with themselves."""
    return first is None or second is None or first is second


class EmbeddedShell:
    """Stands in for ``TkinterAppShell`` of an embedded module.

    Never touches title, geometry, minimum size or the close protocol (they belong
    to the host window); records the module's close check in its slot.
    """

    def __init__(self, slot: ModuleSlot, on_close: Callable[[], bool | None] | None) -> None:
        """Remember *slot* and hand the module's *on_close* check to it."""
        self._slot = slot
        slot.on_close = on_close

    @property
    def current_theme_key(self) -> str:
        """The host's theme: one window, one theme (contract invariant 5)."""
        return self._slot.host.theme_key

    def apply_theme(self, theme_key: str) -> None:
        """No-op: the host themes the root before it calls the modules' ``apply_theme``."""

    def _handle_close(self) -> None:
        """``Beenden`` of a module (``BwBaseWindow.close``) closes the whole window via the host."""
        self._slot.host.close()


class MenuSink:
    """Stands in for ``CustomMenuBar`` of an embedded module.

    Keeps the merged definitions in the slot; the host owns the one real menu bar
    and shows them while the module is active. ``build``/``set_definitions`` (e.g.
    Blattwerk rebuilding its menu after the recent-files list changed) refresh the
    host's bar if the module is active.
    """

    def __init__(self, slot: ModuleSlot, definitions: Iterable[Any]) -> None:
        """Store *definitions* in *slot* (shown by the host on the next switch)."""
        self._slot = slot
        slot.menu_definitions = tuple(definitions)

    @property
    def definitions(self) -> tuple:
        """The module's current menu definitions (same attribute as ``CustomMenuBar``)."""
        return self._slot.menu_definitions

    def set_definitions(self, definitions: Iterable[Any]) -> None:
        """Replace the module's definitions and refresh the host bar if the module is active."""
        self._slot.menu_definitions = tuple(definitions)
        self._slot.host.refresh_menu(self._slot)

    def build(self) -> None:
        """Re-render the host bar from the module's definitions if the module is active."""
        self._slot.host.refresh_menu(self._slot)

    def refresh_theme(self, theme_key: str) -> None:
        """No-op: the host refreshes its real menu bar once per theme switch."""
