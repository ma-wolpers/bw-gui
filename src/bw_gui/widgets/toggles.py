"""``Checkbox`` and ``Switch``: bw-gui's only binary controls.

The two controls differ in *meaning*, not just in looks (``docs/TOGGLE_CONTRACT.md``).
In a form with a submit action, effect timing decides:

* **Checkbox** - staged selection. Its business effect happens only on the submit
  action. ``on_select`` may change local presentation state only (convention).
* **Switch** - immediate effect. ``on_change`` is required and applies the effect.

Without a submit action the meaning decides (R8): a **Switch** turns a mode of the
program on or off, a **Checkbox** ticks something in the content and its
``on_select`` applies that tick at once.

Both report the *requested* bool to their callback, fire it only on user interaction
(click, Space - plain Space only, Ctrl/Alt+Space stay free for shortcuts -, ``invoke()``),
never on programmatic ``variable.set`` / ``set_mixed``,
support an optional mixed state, and roll back on callback exceptions.

A ``Checkbox`` that is one member of a group may also show the **Supercheck**
(``set_all_selected``: ticked here and in every changeable box of the group) and
offer a **group action** (``on_select_all``, Ctrl+click) - rule R9,
``widgets/_toggle_group.py``.

Mechanism: the underlying ``ttk.Checkbutton`` is bound to a widget-owned *display*
variable. The consumer ``variable`` is mirrored into it by a write trace that never
fires a callback. When the user clicks, Tk flips only the display variable; the
click handler then derives the requested value from the consumer variable, so
observers of ``variable`` never see a Tk-flipped intermediate value.
"""

from __future__ import annotations

import tkinter as tk

from bw_gui._toggle_flow import ToggleCallback, ToggleFlow
from bw_gui.runtime import widgets
from bw_gui.theming._toggle_styles import STYLE_NAMES

from ._exact_space import install_exact_space_activation
from ._toggle_group import GroupCallback, install_group_click
from .hover_tooltip import HoverTooltip

_RESERVED_OPTIONS = frozenset({"command", "variable", "style", "onvalue", "offvalue"})


class _Toggle(widgets.Checkbutton):
    """Shared contract implementation for ``Checkbox`` and ``Switch`` (private).

    Subclasses only fix the control kind (style) and the callback name.
    """

    _CONTROL = ""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        text: str,
        variable: tk.BooleanVar,
        callback: ToggleCallback | None,
        mixed: bool,
        mixed_click_target: bool,
        show_text: bool,
        **options,
    ) -> None:
        """Create the widget and wire the display mirror.

        Args:
            parent:             Parent widget.
            text:               Mandatory, non-empty label (part of the click target).
            variable:           Consumer ``BooleanVar`` (UI state, not domain state).
            callback:           Receives the requested bool on user interaction.
            mixed:              Initial mixed state.
            mixed_click_target: Value a click resolves to while mixed.
            show_text:          ``False`` only for matrix cells whose row/column headers
                                label them visually: the (still mandatory) *text* is
                                then shown as a hover tooltip instead of next to the
                                indicator.
            **options:          Further ``ttk.Checkbutton`` options (not ``command``,
                                ``variable``, ``style``, ``onvalue``, ``offvalue``).

        Raises:
            TypeError:  Reserved option passed or *variable* is not a ``BooleanVar``.
            ValueError: Empty *text*.
        """
        _reject_reserved(options)
        if not isinstance(variable, tk.BooleanVar):
            raise TypeError(f"{type(self).__name__} needs a tkinter.BooleanVar, got {type(variable).__name__}")
        if not str(text).strip():
            raise ValueError(f"{type(self).__name__} needs a non-empty text label")
        self.label = str(text)
        self._variable = variable
        self._all_selected = False  # Supercheck flag (Checkbox only, R9); rendered as ttk ``user1``
        self._display = tk.BooleanVar(master=parent, value=bool(variable.get()))
        self._flow = ToggleFlow(variable, callback, mixed=mixed, mixed_click_target=mixed_click_target,
                                render=self._render)
        super().__init__(
            parent, text=text if show_text else "", variable=self._display, style=STYLE_NAMES[self._CONTROL],
            command=self._on_invoke, **options,
        )
        if not show_text:
            HoverTooltip(self, self.label)
        self._trace_id: str | None = variable.trace_add("write", self._on_variable_write)
        self.bind("<Destroy>", self._on_destroy, add="+")
        install_exact_space_activation(self, "TCheckbutton")
        self._render()

    # -- public API ------------------------------------------------------------------

    def set_mixed(self, value: bool) -> None:
        """Show or clear the mixed indicator. Never touches ``variable``, never fires the callback."""
        self._flow.set_mixed(value)

    def is_mixed(self) -> bool:
        """Return whether the mixed indicator is currently shown."""
        return self._flow.mixed

    def configure(self, cnf=None, **options):
        """``ttk.Checkbutton.configure`` minus the reserved options (see ``__init__``).

        Tk's compatibility option ``-state`` (``configure(state="normal")``) rewrites
        the widget's state bits and clears ``alternate`` with them - the mixed
        indicator would silently fall back to off/on while ``is_mixed()`` still says
        mixed. Every write of ``state`` therefore re-renders from the Python flags.
        """
        merged = {**(cnf or {}), **options}
        _reject_reserved(merged)
        result = super().configure(cnf, **options)
        if "state" in merged:
            self._render()
        return result

    config = configure

    def __setitem__(self, key: str, value) -> None:
        """``widget[key] = value`` with the same reserved-option check (and ``state`` re-render) as ``configure``."""
        self.configure({key: value})

    # -- internals -------------------------------------------------------------------

    def _render(self) -> None:
        """Re-assert ttk ``selected``/``alternate``/``user1`` from the display value and the flags.

        Needed after every display write: ttk clears ``alternate`` itself whenever its
        variable changes, while the mixed and Supercheck flags live here in Python.
        A no-op once the widget is destroyed - e.g. when a trace on ``variable``
        rebuilt the surrounding form during the click sequence (settings dialog
        ``visible_when``).
        """
        if not self.winfo_exists():
            return
        selected = "selected" if self._display.get() else "!selected"
        self.state([selected, "alternate" if self._flow.mixed else "!alternate",
                    "user1" if self._all_selected else "!user1"])

    def _on_variable_write(self, *_trace_args) -> None:
        """Mirror a write to the consumer variable into the display (never a callback)."""
        self._display.set(bool(self._variable.get()))
        self._render()

    def _on_invoke(self) -> None:
        """Handle a user interaction; Tk has already flipped the *display* variable.

        Delegates the contract sequence to ``ToggleFlow.interact``. On a re-entrant
        invocation the flow does nothing, and only Tk's display flip is undone here.
        """
        if not self._flow.interact():
            self._display.set(bool(self._variable.get()))
            self._render()

    def _on_destroy(self, event: tk.Event) -> None:
        """Remove the mirror trace from the consumer variable when this widget dies."""
        if event.widget is self and self._trace_id is not None:
            self._variable.trace_remove("write", self._trace_id)
            self._trace_id = None


def _reject_reserved(options: dict) -> None:
    """Raise ``TypeError`` if *options* contains an option the toggle owns itself."""
    reserved = _RESERVED_OPTIONS.intersection(options)
    if reserved:
        raise TypeError(
            f"option(s) {sorted(reserved)} are managed by the toggle; use on_change/on_select "
            "and the variable argument instead (see docs/TOGGLE_CONTRACT.md)"
        )


class Checkbox(_Toggle):
    """A tick: staged in a form with a submit action, else a mark on the content (R8).

    In a form with a submit action the business effect happens only on that action.
    Without one (a list of expectations to tick, items to mark done) ``on_select``
    applies the tick at once - a Switch would wrongly read as a mode.

    Example::

        include = ui.BooleanVar(value=True)
        Checkbox(form, text="Include solutions", variable=include)
        # ... read include.get() when the user presses "Export".
    """

    _CONTROL = "checkbox"

    def __init__(
        self,
        parent: tk.Misc,
        *,
        text: str,
        variable: tk.BooleanVar,
        on_select: ToggleCallback | None = None,
        mixed: bool = False,
        mixed_click_target: bool = True,
        show_text: bool = True,
        on_select_all: GroupCallback | None = None,
        **options,
    ) -> None:
        """Create a checkbox.

        Args:
            parent:             Parent widget.
            text:               Non-empty label.
            variable:           ``BooleanVar`` holding the selection (UI state).
            on_select:          Optional; receives the requested bool on user
                                interaction. In a form with a submit action it may
                                change *local presentation state only* (tick other
                                boxes, enable controls, local preview) - never
                                commit, persist or apply (R2/R3). Without a submit
                                action it applies the tick (R8).
            mixed:              Initial mixed state (e.g. a partly selected group).
            mixed_click_target: What a click from mixed selects (default ``True``).
            show_text:          ``False`` for matrix cells only (text becomes a tooltip).
            on_select_all:      Optional group action (R9): Ctrl+click on the enabled
                                box calls it *instead of* ``on_select``, without
                                arguments and without touching ``variable``; the
                                consumer applies the tick to the whole group, deciding
                                the direction from its domain state, and then updates
                                ``variable`` and ``set_all_selected``. Without it,
                                Ctrl+click is a plain click.
            **options:          Further ``ttk.Checkbutton`` layout options.
        """
        super().__init__(parent, text=text, variable=variable, callback=on_select, mixed=mixed,
                         mixed_click_target=mixed_click_target, show_text=show_text, **options)
        if on_select_all is not None:
            install_group_click(self, self._flow, on_select_all)

    def set_all_selected(self, value: bool) -> None:
        """Show or clear the Supercheck: this box *and* every changeable box of its group are ticked (R9).

        Derived by the consumer from domain state (like mixed, R7) and kept in sync
        by it after every change; the widget never changes it. Fires no callback and
        leaves ``variable`` alone. Visible only while the box is ticked (an unticked
        box never shows the Supercheck); mixed takes precedence.
        """
        self._all_selected = bool(value)
        self._render()

    def is_all_selected(self) -> bool:
        """Return whether the Supercheck flag is set (it shows only on a ticked box)."""
        return self._all_selected


class Switch(_Toggle):
    """Immediate effect: toggling applies at once and never needs a submit action.

    Without a submit action, only for a *mode* of the program (R8); a tick on the
    content is a ``Checkbox`` even though it acts at once.

    Example::

        Switch(toolbar, text="Show grid", variable=grid_var,
               on_change=lambda on: canvas_view.set_grid_visible(on))
    """

    _CONTROL = "switch"

    def __init__(
        self,
        parent: tk.Misc,
        *,
        text: str,
        variable: tk.BooleanVar,
        on_change: ToggleCallback,
        mixed: bool = False,
        mixed_click_target: bool = False,
        show_text: bool = True,
        **options,
    ) -> None:
        """Create a switch.

        Args:
            parent:             Parent widget.
            text:               Non-empty label.
            variable:           ``BooleanVar`` mirroring the effective state (UI state).
            on_change:          Required; receives the requested bool and applies the
                                business effect. Raise to reject: the widget rolls back.
            mixed:              Initial mixed state (e.g. "some, not all finished").
            mixed_click_target: What a click from mixed requests (default ``False``).
            show_text:          ``False`` for matrix cells only (text becomes a tooltip).
            **options:          Further ``ttk.Checkbutton`` layout options.

        Raises:
            TypeError: If *on_change* is missing or ``None``.
        """
        if on_change is None:
            raise TypeError("Switch needs an on_change callback (immediate effect)")
        super().__init__(parent, text=text, variable=variable, callback=on_change, mixed=mixed,
                         mixed_click_target=mixed_click_target, show_text=show_text, **options)
