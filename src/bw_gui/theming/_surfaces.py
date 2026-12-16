"""Surfaces: content widgets take the background of the frame they sit on (private).

ttk widgets cannot be transparent. A label, checkbox, switch, radio button or
label frame styled for the window background (``bg_main``) therefore sits as a
dark box on a lighter ``Surface.TFrame``. bw-gui solves this once, without any
work in the apps (``docs/THEME_CONTRACT.md``, "Surfaces"):

* A **surface** is a frame style: ``TFrame`` (the window), ``Surface.TFrame``,
  ``Panel.TFrame`` ... (:data:`SURFACE_COLOURS`), or a program's own ``*.TFrame``.
* A **transparent content style** is declared here (:data:`TRANSPARENT_STYLES`),
  where bw-gui defines it, never guessed from colours. Badges and tinted labels
  are not in it and keep their own background.
* The widget primitives of ``bw_gui.runtime.widgets`` (``Label``, ``Checkbutton``,
  ``Radiobutton``, ``Frame``, ``Labelframe``) ask :func:`effective_style` which
  style Tk should use. On a surface other than ``TFrame``, a transparent content
  style becomes the derived style ``<surface prefix>.<content style>`` (e.g.
  ``Surface.Muted.TLabel``). Font, foreground, layout and images fall back to the
  content style (ttk style chain); only ``background`` and its state map are set to
  the surface colour. A frame without a style is a transparent container and uses
  the style of its surface.

Invariants (spike 2026-12-17, ``docs/THEME_CONTRACT.md``):

* The surface is found along the ``master`` chain (:func:`surface_of`): a frame
  without style and a label frame are passed through, a ``Canvas`` (the viewport of
  a ``ScrollableFrame``) is skipped; a frame with a style is the surface; any other
  widget (notebook, paned window, classic frame, toplevel) means ``TFrame``.
  GRENZE(theme-flaeche): the geometry master (``grid(in_=...)``) does not count.
* Derived styles are registered per Tk interpreter and derived again on every
  theme switch (:func:`refresh_derived`, called at the end of the style phase and
  once more when Tk is idle, so a program's own frame style set after
  ``configure_ttk_theme`` is picked up as well).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import ttk

from ._color_math import _mix

__all__ = [
    "SURFACE_COLOURS",
    "TRANSPARENT_STYLES",
    "configure_surfaces",
    "effective_style",
    "refresh_derived",
    "strip_colour",
    "surface_colours",
    "surface_of",
]


def strip_colour(theme: Mapping[str, str]) -> str:
    """Return the background of the accent-tinted control strip (``ControlStrip.TFrame``)."""
    return _mix(theme["bg_surface"], theme["accent_soft"], 0.22)


def _panel(theme: Mapping[str, str]) -> str:
    """Return the strong panel colour (``panel_strong``, else ``bg_panel``)."""
    return theme.get("panel_strong", theme["bg_panel"])


SURFACE_COLOURS: dict[str, Callable[[Mapping[str, str]], str]] = {
    "TFrame": lambda theme: theme["bg_main"],
    "Surface.TFrame": lambda theme: theme["bg_surface"],
    "Panel.TFrame": _panel,
    "Toolbar.TFrame": _panel,
    "ControlStrip.TFrame": strip_colour,
    "Settings.Panel.TFrame": lambda theme: theme["bg_surface"],
    "Settings.Sidebar.TFrame": _panel,
}
"""bw-gui's surfaces and their colours: the one source for the frame styles, the
contrast guard of the toggle images and the audit."""

TRANSPARENT_STYLES: dict[str, tuple[str, ...]] = {
    "TLabel": (), "Muted.TLabel": (), "Error.TLabel": (), "SectionTitle.TLabel": (), "SettingsHint.TLabel": (),
    "Title.TLabel": (), "Status.TLabel": (),
    "TCheckbutton": (), "Checkbox.TCheckbutton": (), "Switch.TCheckbutton": (), "TRadiobutton": (),
    "TLabelframe": (".Label",),
    "CountBox.TLabel": (), "CountBoxCaption.TLabel": (),
}
"""Content styles that show the surface below them -> sub-styles derived with them."""

_PASS_THROUGH = ("TFrame", "TLabelframe")
_FRAME_SUFFIX = ".TFrame"
_REGISTRY_ATTR = "_bw_surface_styles"


def surface_colours(theme: Mapping[str, str]) -> dict[str, str]:
    """Return ``{surface style: colour}`` of bw-gui's surfaces for *theme*."""
    return {name: colour(theme) for name, colour in SURFACE_COLOURS.items()}


def configure_surfaces(style: ttk.Style, theme: Mapping[str, str]) -> None:
    """Configure the background of every bw-gui surface style (part of the style phase)."""
    for name, colour in surface_colours(theme).items():
        style.configure(name, background=colour)


def requested_style(widget: tk.Misc) -> str:
    """Return the style a program asked for (the primitive remembers it; raw ttk: Tk's value)."""
    requested = getattr(widget, "_bw_requested_style", None)
    if requested is not None:
        return requested
    return str(widget.tk.call(widget._w, "cget", "-style"))


def surface_of(widget: tk.Misc) -> str:
    """Return the surface style *widget* sits on (see the module docstring for the walk).

    Args:
        widget: Any widget; its own style does not matter, only its masters.
    """
    node = widget.master
    while node is not None:
        if isinstance(node, ttk.Widget):
            cls = node.winfo_class()
            requested = requested_style(node)
            if cls == "TFrame" and requested:
                return requested
            if cls not in _PASS_THROUGH:
                return "TFrame"
        elif not isinstance(node, tk.Canvas):
            return "TFrame"
        node = node.master
    return "TFrame"


def _derive(style: ttk.Style, surface: str, content: str) -> str:
    """Configure ``<surface prefix>.<content>`` (and its sub-styles) on *surface*'s colour."""
    name = f"{surface[:-len(_FRAME_SUFFIX)]}.{content}"
    colour = style.lookup(surface, "background")
    for suffix in ("", *TRANSPARENT_STYLES[content]):
        style.configure(name + suffix, background=colour)
        base_map = style.map(content + suffix, "background")
        style.map(name + suffix, background=[(*entry[:-1], colour) for entry in base_map])
    return name


def effective_style(widget: tk.Misc, requested: str) -> str:
    """Return the style Tk should use for *widget* when the program asked for *requested*.

    Args:
        widget:    A ttk ``Label``, ``Checkbutton``, ``Radiobutton``, ``Frame`` or
                   ``Labelframe`` (already created, so its class is known).
        requested: The style the program passed (``""`` = the class default).

    Returns:
        *requested* itself, the surface style (frame without style) or a derived
        content style; registers the derived style for :func:`refresh_derived`.
    """
    cls = widget.winfo_class()
    if cls == "TFrame":
        if requested:
            return requested
        surface = surface_of(widget)
        return "" if surface == "TFrame" else surface
    content = requested or cls
    if content not in TRANSPARENT_STYLES:
        return requested
    surface = surface_of(widget)
    if surface == "TFrame" or not surface.endswith(_FRAME_SUFFIX):
        return requested
    root = widget._root()
    registry: set[tuple[str, str]] = root.__dict__.setdefault(_REGISTRY_ATTR, set())
    if (surface, content) in registry:
        return f"{surface[:-len(_FRAME_SUFFIX)]}.{content}"
    registry.add((surface, content))
    return _derive(ttk.Style(widget), surface, content)


def refresh_derived(widget: tk.Misc) -> None:
    """Derive every registered surface style of *widget*'s interpreter again (theme switch)."""
    root = widget._root()
    style = ttk.Style(root)
    for surface, content in sorted(root.__dict__.get(_REGISTRY_ATTR, ())):
        _derive(style, surface, content)
