"""A scrolling side panel made of collapsible modules, arranged by the user (``ModulePanel``).

Contract: ``docs/MODULE_PANEL_CONTRACT.md``. In short:

* A module is a ``CollapsibleSection`` (``add_module(key, title)``); the consumer
  builds into ``module.content`` as usual. *Primary* modules are the core of the
  panel (e.g. "Bewerten"), the others are tools.
* Three layouts, switched by the user with ``SegmentedButtons`` in the panel's
  top row: ``stack`` (all modules one below the other), ``columns`` (primary
  modules left, tools right) and ``tabs`` (primary modules always on top, the
  tools share a tab row below them - only the chosen one is shown, expanded).
  The program may offer fewer layouts; without any, the modules are stacked and
  there are no buttons.
* The whole panel scrolls (one ``ScrollableFrame``); modules never scroll on
  their own.
* State = ``ModulePanelState(layout, collapsed, active_tab)``. ``on_change``
  receives it after every *user* action (layout button, arrow/title of a
  module, tab) - never for ``set_state``/``set_module_hidden``. If it raises,
  the previous state is shown again and the exception is re-raised. Persisting
  the state is the consumer's job; bw-gui stores nothing.
* ``set_module_hidden(key, hidden)`` takes a module out of every layout (e.g. a
  tool that only exists in one step of a workflow) without changing the state.

Tk cannot re-parent a widget. All modules (and the tab row) are therefore
children of the scroll content and are placed with ``grid(in_=column)`` into
one of two column frames created *before* them (stacking order: a later sibling
is drawn above an earlier one; ``tkraise`` keeps it so after every move).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from bw_gui.runtime import widgets

from .collapsible_section import CollapsibleSection
from .scrollable_frame import ScrollableFrame
from .segmented_buttons import SegmentedButtons, SegmentOption

__all__ = ["LAYOUT_COLUMNS", "LAYOUT_STACK", "LAYOUT_TABS", "LAYOUTS", "ModulePanel", "ModulePanelState"]

LAYOUT_STACK = "stack"
LAYOUT_COLUMNS = "columns"
LAYOUT_TABS = "tabs"
LAYOUTS = (LAYOUT_STACK, LAYOUT_COLUMNS, LAYOUT_TABS)

DEFAULT_LAYOUT_OPTIONS: tuple[SegmentOption, ...] = (
    SegmentOption(LAYOUT_STACK, "Untereinander", "Module untereinander", "layout_stack"),
    SegmentOption(LAYOUT_COLUMNS, "Nebeneinander", "Module nebeneinander: Hauptbereich links, Werkzeuge rechts",
                  "layout_columns"),
    SegmentOption(LAYOUT_TABS, "Tabs", "Werkzeuge als Tabs unter dem Hauptbereich", "layout_tabs"),
)


@dataclass(frozen=True, slots=True)
class ModulePanelState:
    """What the user arranged: layout, collapsed module keys, chosen tab (``None`` = first)."""

    layout: str = LAYOUT_STACK
    collapsed: frozenset[str] = field(default_factory=frozenset)
    active_tab: str | None = None

    def normalized(self) -> ModulePanelState:
        """Unknown layouts fall back to ``stack`` (stored values from an older or newer version)."""
        layout = self.layout if self.layout in LAYOUTS else LAYOUT_STACK
        return ModulePanelState(layout, frozenset(self.collapsed), self.active_tab)


class ModulePanel(widgets.Frame):
    """Top row with the layout buttons, below it the scrolling modules.

    Example::

        panel = ModulePanel(parent, state=stored, on_change=save, style="Surface.TFrame")
        grade = panel.add_module("grade", "Bewerten", primary=True)
        widgets.Label(grade.content, text="...").pack()
        panel.add_module("marks", "Markierungen")
    """

    def __init__(
        self,
        parent,
        *,
        state: ModulePanelState | None = None,
        on_change: Callable[[ModulePanelState], object] | None = None,
        layout_options: Sequence[SegmentOption] = DEFAULT_LAYOUT_OPTIONS,
        style: str | None = None,
        **frame_kwargs,
    ) -> None:
        """Create an empty panel; modules follow with ``add_module``.

        Args:
            parent:         Parent widget.
            state:          Initial (stored) state; ``None`` = all expanded, ``stack``. A layout that
                            is not offered becomes ``stack``.
            on_change:      Receives the new state after each user action; raise to reject.
            layout_options: The layouts the user may choose, ``(layout, label, tooltip)`` each;
                            ``()`` = always ``stack``, without buttons.
            style:          ttk style of the panel surface (panel, scroll area, columns).
            **frame_kwargs: Further ``ttk.Frame`` options for the outer frame.
        """
        surface = {"style": style} if style else {}
        super().__init__(parent, **surface, **frame_kwargs)
        self._on_change = on_change
        self._offered = frozenset(option[0] for option in layout_options) & frozenset(LAYOUTS)
        self._state = self._offered_state(state or ModulePanelState())
        self._modules: dict[str, CollapsibleSection] = {}
        self._primary: set[str] = set()
        self._hidden: set[str] = set()

        self.top_row = widgets.Frame(self, **surface)
        """Row above the modules; the layout buttons sit on its right, the consumer may add to its left."""
        self.top_row.pack(fill="x")
        self._layout_buttons = SegmentedButtons(
            self.top_row, options=layout_options, selected=self._state.layout, on_select=self.select_layout, button_width=3, **surface
        )
        if self._offered:
            self._layout_buttons.pack(side="right")
        self.scroll = ScrollableFrame(self, **surface)
        self.scroll.pack(fill="both", expand=True, pady=(4, 0))
        content = self.scroll.content
        self._columns = [widgets.Frame(content, **surface) for _ in range(2)]
        for index, column in enumerate(self._columns):
            column.grid(row=0, column=index, sticky="nsew")
            column.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)
        self._tab_bar = SegmentedButtons(content, options=(), on_select=self.select_tab, **surface)

    # -- modules --------------------------------------------------------------------

    def add_module(self, key: str, title: str, *, primary: bool = False) -> CollapsibleSection:
        """Append a module (display order = call order); its collapsed state comes from the panel state."""
        if key in self._modules:
            raise ValueError(f"module {key!r} exists already")
        section = CollapsibleSection(
            self.scroll.content, title, collapsed=key in self._state.collapsed, on_toggle=lambda requested, key=key: self._on_section_toggled(key, requested)
        )
        self._modules[key] = section
        if primary:
            self._primary.add(key)
        self._apply()
        return section

    def module(self, key: str) -> CollapsibleSection:
        """The module ``key`` (build into its ``.content``)."""
        return self._modules[key]

    def set_module_hidden(self, key: str, hidden: bool) -> None:
        """Take a module out of (or back into) every layout; the state stays (no ``on_change``)."""
        if key not in self._modules:
            raise KeyError(key)
        if hidden == (key in self._hidden):
            return
        (self._hidden.add if hidden else self._hidden.discard)(key)
        self._apply()

    # -- state ----------------------------------------------------------------------

    @property
    def state(self) -> ModulePanelState:
        """The current arrangement (read-only; ``set_state`` changes it)."""
        return self._state

    @property
    def layout(self) -> str:
        """Shortcut for ``state.layout``."""
        return self._state.layout

    def set_state(self, state: ModulePanelState) -> None:
        """Show ``state`` - **without** calling ``on_change`` (e.g. stored settings)."""
        self._state = self._offered_state(state)
        if self._offered:
            self._layout_buttons.set_selected(self._state.layout)
        self._apply()

    def select_layout(self, layout: str) -> None:
        """Switch the layout like a click on its button (``on_change``, rollback if it raises)."""
        if layout not in self._offered:
            raise ValueError(f"unknown layout {layout!r}")
        self._change(ModulePanelState(layout, self._state.collapsed, self._state.active_tab))

    def select_tab(self, key: str) -> None:
        """Show tool module ``key`` in the tab layout like a click on its tab (it opens if collapsed)."""
        if key not in self._modules or key in self._primary:
            raise KeyError(key)
        self._change(ModulePanelState(self._state.layout, self._state.collapsed - {key}, key))

    # -- internals ------------------------------------------------------------------

    def _offered_state(self, state: ModulePanelState) -> ModulePanelState:
        """``state`` in a layout the user can also leave again: one that is not offered becomes ``stack``."""
        state = state.normalized()
        return state if state.layout in self._offered else replace(state, layout=LAYOUT_STACK)

    def _on_section_toggled(self, key: str, requested_collapsed: bool) -> None:
        """Arrow/title click of a module: record the new collapsed state (the section already shows it).

        In the tab layout the shown tool always stays open (a collapsed tab would
        show nothing but its title): the click is ignored and the section re-opened.
        """
        if self._state.layout == LAYOUT_TABS and key == self._active_tab(self._tools()):
            self._modules[key].set_collapsed(False)
            return
        collapsed = self._state.collapsed | {key} if requested_collapsed else self._state.collapsed - {key}
        self._change(ModulePanelState(self._state.layout, collapsed, self._state.active_tab))

    def _change(self, new: ModulePanelState) -> None:
        """Apply a user-requested state, report it; restore the previous one if the consumer rejects it."""
        previous = self._state
        if new == previous:
            return
        self.set_state(new)
        if self._on_change is None:
            return
        try:
            self._on_change(new)
        except BaseException:
            self.set_state(previous)
            raise

    def _tools(self) -> list[str]:
        """Visible tool (non-primary) modules in display order."""
        return [key for key in self._modules if key not in self._primary and key not in self._hidden]

    def _active_tab(self, tools: list[str]) -> str | None:
        """The tab to show: the chosen one if visible, otherwise the first tool."""
        return self._state.active_tab if self._state.active_tab in tools else (tools[0] if tools else None)

    def _apply(self) -> None:
        """Place every module for the current layout and sync collapse states and the tab row."""
        layout = self._state.layout
        tools = self._tools()
        primary = [key for key in self._modules if key in self._primary and key not in self._hidden]
        active = self._active_tab(tools)
        for key, section in self._modules.items():
            section.grid_forget()
            section.set_collapsed(key in self._state.collapsed and not (layout == LAYOUT_TABS and key == active))
        self._tab_bar.grid_forget()
        left, right = self._columns
        if layout == LAYOUT_STACK:
            placement = [(left, self._modules[key]) for key in self._modules if key not in self._hidden]
        elif layout == LAYOUT_COLUMNS:
            placement = [(left, self._modules[key]) for key in primary] + [(right, self._modules[key]) for key in tools]
        else:
            # Rebuild the tab buttons only when the tools changed: a tab click runs this
            # from the clicked button's own command, which must not destroy that button.
            if self._tab_bar.keys != tuple(tools):
                self._tab_bar.set_options([(key, self._modules[key].title, None) for key in tools], selected=active)
            else:
                self._tab_bar.set_selected(active)
            placement = [(left, self._modules[key]) for key in primary]
            if active is not None:
                placement += [(left, self._tab_bar), (left, self._modules[active])]
        for row, (column, widget) in enumerate(placement):
            widget.grid(in_=column, row=row, column=0, sticky="ew", pady=(0, 8))
            widget.tkraise()
        two_columns = layout == LAYOUT_COLUMNS and bool(tools) and bool(primary)
        content = self.scroll.content
        left.grid_configure(padx=(0, 6) if two_columns else 0)
        if two_columns:
            right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        else:
            right.grid_remove()
        content.columnconfigure(0, weight=1, uniform="module-column" if two_columns else "")
        content.columnconfigure(1, weight=1 if two_columns else 0, uniform="module-column" if two_columns else "")
