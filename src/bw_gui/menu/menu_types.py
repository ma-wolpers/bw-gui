from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable


@dataclass(frozen=True)
class MenuItem:
    """One item in a menu popup — action, separator, radio, or submenu.

    ``description``: optional explanatory text shown, on hover over this item, as a
    non-interactive, submenu-positioned flyout. It is not a generic tooltip: it has
    no open delay, replaces any previously shown sibling description immediately
    (never two visible at once), stays open for as long as the surrounding popup
    context stays open (leaving the anchor row alone does not close it), accepts no
    mouse interaction of its own, and is torn down only by the existing popup
    lifecycle (replacement by another described row, or the popup context closing via
    outside click, focus loss, deactivation, or an ancestor popup closing). Optional
    and `None` by default — an item without a description is a normal, valid state.

    Binary items follow ``docs/TOGGLE_CONTRACT.md``: a click in a menu acts at once, so
    ``type="switch"`` for a mode (the normal case), ``type="checkbox"`` when the value
    feeds a later submit action or ticks something in the content (R8). ``checked``/``mixed`` come from the
    items provider (domain state); a click calls ``on_toggle(requested)`` with the
    requested bool: ``mixed_click_target`` while mixed (default ``False`` for switch,
    ``True`` for checkbox), else ``not checked``. A ``checkbox`` item without
    ``on_toggle`` still calls its argument-less ``command`` (legacy form).

    ``mnemonic``: optional single letter that runs this item from the keyboard. While
    a popup is open, pressing the letter (case-insensitive, Alt may be held) runs the
    matching item of that popup **or of any of its nested submenus**, exactly like a
    click, and closes the menu. The letter is shown right-aligned in the item's row.
    Letters are unique within the whole item tree of one strip section
    (case-insensitive); a duplicate, a letter on a ``submenu``/``separator``/
    ``disabled`` item or more than one character raises ``ValueError`` when the popup
    opens (``_menu_mnemonics.collect_mnemonics``). ``None`` by default.
    """

    type: str  # "command", "separator", "disabled", "radio", "checkbox", "switch", "submenu"
    label: str = ""
    command: Callable[[], None] | None = None
    checked: bool = False
    items: tuple[MenuItem, ...] = ()
    description: str | None = None
    mixed: bool = False
    on_toggle: Callable[[bool], None] | None = None
    mixed_click_target: bool | None = None
    mnemonic: str | None = None


@dataclass(frozen=True)
class MenuDefinition:
    """One section in the menu bar strip."""

    key: str
    label: str
    alt: str
    items_provider: Callable[[], Iterable[MenuItem]]
