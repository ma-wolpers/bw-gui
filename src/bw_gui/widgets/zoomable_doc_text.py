"""Read-only, themed document view with Ctrl+wheel zoom (``ZoomableDocText``).

Shows ``DocEvent`` lists (``doc_text_events``) in a word-wrapping ``Text``
with a vertical scrollbar. The plain mouse wheel scrolls natively (the
``Text`` class binding), Ctrl+wheel changes the body point size within
``[min_size, max_size]``. Zooming only re-configures the doc tags through
``configure_doc_text_theme`` -- the content is not rendered again -- and a
theme listener re-colours the view after every theme switch.

``fit_content=True`` is the variant for a view *inside* a scrolling panel
(``ScrollableFrame``): no scrollbar and no own wheel handling - the view is
always exactly as tall as its content (``fit_height``), so it never scrolls
itself and the wheel passes to the enclosing frame (``SCROLLABILITY_CONTRACT.md``:
a ``Text`` that cannot scroll is not responsible). The height is measured in
pixels (``Text.count(..., "update", "ypixels")``), so widgets embedded with
``window_create`` and wrapped lines count with their real height. It is
re-measured after every width change and after ``render``; a consumer that
writes into ``.text`` itself (``insert_runs``) calls ``fit_height()`` afterwards.

Pictures in the lines (``ImageRun``) follow font size, theme and width by themselves.

GRENZE: no Ctrl+wheel zoom in the ``fit_content`` variant (a wheel subscription would keep the
wheel from the panel); ``set_base_size`` still works and re-measures.
"""

from __future__ import annotations

from collections.abc import Callable

from bw_gui.contracts.events import EventResult
from bw_gui.contracts.key_modifiers import KeyModifiers
from bw_gui.contracts.pointer import WheelEvent
from bw_gui.contracts.widget_events import ResizeEvent
from bw_gui.runtime import TkTextClipboard, ui, widgets
from bw_gui.runtime.pointer import bind_wheel
from bw_gui.runtime.widget_events import on_resize
from bw_gui.theming._theme_listeners import ThemeChange, register_theme_listener
from bw_gui.theming._widget_utils import theme_text

from .doc_inline_images import refresh_inline_images
from .doc_text_events import DocEvent
from .doc_text_view import DEFAULT_DOC_BASE_SIZE, configure_doc_text_theme, render_events_into_text

__all__ = ["ZoomableDocText"]


class ZoomableDocText(widgets.Frame):
    """A ``ttk.Frame`` holding a read-only doc ``Text`` plus scrollbar.

    Args:
        parent: Container widget.
        base_size: Initial body point size (clamped into the zoom range).
        min_size: Smallest body point size reachable by zooming.
        max_size: Largest body point size reachable by zooming.
        on_zoom_changed: Called with the new size after every zoom step
            (e.g. to persist it); not called for ``set_base_size`` no-ops.
        on_copy: Receives a code block's raw text when its "Kopieren"
            button is pressed (default: the system clipboard via ``TkTextClipboard``).
        fit_content: No scrollbar, no wheel handling, height = content height
            (see the module docstring); for views inside a scrolling panel.
    """

    def __init__(
        self,
        parent: ui.Misc,
        *,
        base_size: int = DEFAULT_DOC_BASE_SIZE,
        min_size: int = 7,
        max_size: int = 24,
        on_zoom_changed: Callable[[int], object] | None = None,
        on_copy: Callable[[str], object] | None = None,
        fit_content: bool = False,
    ) -> None:
        super().__init__(parent)
        self._min_size = min_size
        self._max_size = max_size
        self._base_size = self._clamp(base_size)
        self._on_zoom_changed = on_zoom_changed
        self._on_copy = on_copy or TkTextClipboard(self).set_text
        self._fit_content = fit_content
        self.text = ui.Text(self, wrap="word", relief="flat", borderwidth=0, padx=10, pady=8, takefocus=0)
        self.text.configure(state="disabled")
        self.text.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        if fit_content:
            self.text.configure(height=1)
            self.grid_propagate(False)  # the frame's pixel height (fit_height) decides, not the Text's line count
        else:
            self._scrollbar = widgets.Scrollbar(self, orient="vertical", command=self.text.yview)
            self.text.configure(yscrollcommand=self._scrollbar.set)
            self._scrollbar.grid(row=0, column=1, sticky="ns")
            bind_wheel(self.text, self._on_wheel)
        self._laid_out_width = 0
        on_resize(self.text, self._on_resize)
        register_theme_listener(self._on_theme_changed, owner=self)
        self._apply_style()

    def fit_height(self) -> None:
        """``fit_content`` only: make the view exactly as tall as its content (pixels, embedded widgets included).

        Called after every width change and ``render``; call it after writing
        into ``.text`` directly. Changes the frame height only when it differs,
        so the ``<Configure>`` it causes does not loop (the width stays).
        No-op for a scrolling view.
        """
        if not self._fit_content:
            return
        # "1.0" -> "end": to the top of the line *after* the last one, i.e. the last
        # line included ("end-1c" would stop at the top of the last line).
        counted = self.text.count("1.0", "end", "update", "ypixels")
        content = counted[0] if isinstance(counted, tuple) else int(counted or 0)
        frame = int(self.text.cget("pady")) + int(self.text.cget("borderwidth")) + int(self.text.cget("highlightthickness"))
        padding = 2 * frame
        wanted = max(1, content) + padding
        if int(self.cget("height") or 0) != wanted:
            self.configure(height=wanted)

    @property
    def base_size(self) -> int:
        """Current body point size."""
        return self._base_size

    def render(self, events: list[DocEvent]) -> None:
        """Replaces the content with ``events`` and scrolls back to the top."""
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        render_events_into_text(self.text, events, on_copy=self._on_copy)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0.0)
        self.fit_height()

    def set_base_size(self, size: int) -> None:
        """Sets the body point size (clamped); re-styles and reports a real change."""
        clamped = self._clamp(size)
        if clamped == self._base_size:
            return
        self._base_size = clamped
        self._apply_style()
        if self._on_zoom_changed is not None:
            self._on_zoom_changed(clamped)

    def _clamp(self, size: int) -> int:
        return max(self._min_size, min(self._max_size, int(size)))

    def _on_wheel(self, event: WheelEvent) -> EventResult | None:
        """Ctrl+wheel zooms (wheel up = larger); the plain wheel stays native scrolling."""
        if not (isinstance(event.modifiers, KeyModifiers) and event.modifiers.control):
            return None
        if event.whole_steps:
            self.set_base_size(self._base_size - int(event.whole_steps))
        return EventResult.HANDLED

    def _on_resize(self, event: ResizeEvent) -> None:
        """New width: fit pictures into the lines again; ``fit_content`` also re-measures the height."""
        if event.width != self._laid_out_width:
            self._laid_out_width = event.width
            refresh_inline_images(self.text)
        self.fit_height()

    def _apply_style(self) -> None:
        theme_text(self.text)
        configure_doc_text_theme(self.text, base_size=self._base_size)
        self.fit_height()  # a new font size changes the content height

    def _on_theme_changed(self, _change: ThemeChange) -> None:
        self._apply_style()
