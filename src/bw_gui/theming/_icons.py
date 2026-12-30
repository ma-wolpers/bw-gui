"""Drawn icons on ttk buttons, coloured like the button's text (``docs/ICON_CONTRACT.md``).

Why: glyphs such as ☰ ◫ ⊟ ↺ ↻ ↔ ↕ ▾ ▸ are missing from Segoe UI and Tk shows them
in a tiny substitute font. bw-gui draws these symbols instead: coverage masks built by
``tools/build_icon_assets.py`` (committed under ``bw_gui/assets/icons``), coloured here
at run time.

API:

* :func:`set_button_icon` (``button``, ``name``, ``text_beside=False``) - show the
  icon *name* on a ttk button. By default the icon replaces the text
  (``compound="image"``; the text stays the button's name for tests and code, a
  tooltip should name it for the user); ``text_beside=True`` shows the text right
  of the icon (``compound="left"``, e.g. "90°" next to a rotate icon).
* :func:`refresh_button_icon` (``button``) - colour it again; call it after changing
  the button's style (e.g. ``SegmentedButtons`` switching to the active style).
* :func:`button_icon` (``button``) - the icon name shown, or ``None``.

Invariants:

* **Colour** = ``foreground`` of the button's style, looked up per state: one image
  for the normal state and one each for ``disabled``, ``pressed`` and ``active``
  (ttk image state spec, first match). The icon therefore always has the contrast
  of the button's text.
* **Theme switch:** every icon button has one theme listener (owner: the button,
  held weakly, ``register_theme_listener``); it ends with the button.
* **Images:** one ``PhotoImage`` per (icon, density, colour) and Tk interpreter,
  shared by every button and kept alive by the interpreter's root; the density is
  chosen like the toggle indicators' (``density_for_scaling``).
* **Errors:** an unknown icon name raises ``KeyError`` at the call, no fallback.
"""

from __future__ import annotations

import base64
import tkinter as tk
import weakref
from functools import lru_cache
from tkinter import ttk

from bw_gui.files.assets import AssetRoot

from ._png_codec import decode_rgba, encode_rgba
from ._theme_listeners import register_theme_listener
from ._toggle_assets import density_for_scaling

__all__ = ["ICON_NAMES", "button_icon", "refresh_button_icon", "set_button_icon"]

ICON_ASSETS = AssetRoot(__file__, "../assets/icons")
ICON_NAMES: tuple[str, ...] = (
    "layout_stack", "layout_columns", "layout_tabs", "rotate_left", "rotate_right", "flip_horizontal",
    "flip_vertical", "chevron_down", "chevron_right", "chevron_left", "view_preview", "view_editor", "undo", "redo", "pin", "pointer",
    "layers", "unlink",
)
"""Every drawn icon (the names ``tools/build_icon_assets.py`` renders)."""

_STATES: tuple[str, ...] = ("disabled", "pressed", "active")
_ICON_ATTR = "_bw_icon"
_COMPOUND_ATTR = "_bw_icon_compound"
_IMAGES_ATTR = "_bw_icon_images"


@lru_cache(maxsize=None)
def _mask(name: str, density: float) -> tuple[int, int, bytes]:
    """The decoded coverage mask of one icon at one density (cached for the process)."""
    width, height, pixels = decode_rgba(ICON_ASSETS.read_bytes(f"{name}_{round(density * 100)}.png"))
    return width, height, bytes(pixels)


@lru_cache(maxsize=None)
def _encoded(name: str, density: float, colour: tuple[int, int, int]) -> str:
    """Base64 PNG data of the icon in *colour* (alpha = mask coverage)."""
    width, height, mask = _mask(name, density)
    pixels = bytearray(len(mask))
    for i in range(0, len(mask), 4):
        pixels[i:i + 4] = bytes((*colour, mask[i + 3]))
    return base64.b64encode(encode_rgba(width, height, pixels)).decode("ascii")


def icon_image(widget: tk.Misc, name: str, colour: str) -> tk.PhotoImage:
    """Return the icon *name* in *colour* for *widget*'s interpreter (bw-gui's own widgets; programs use buttons).

    The image is shared and kept alive by the interpreter's root, so callers need no reference.

    Args:
        widget: Any widget of the interpreter.
        name: One of :data:`ICON_NAMES`.
        colour: Any Tk colour.
    """
    rgb = _rgb(widget, colour)
    root = widget._root()
    density = density_for_widget(widget)
    images: dict = root.__dict__.setdefault(_IMAGES_ATTR, {})
    key = (name, density, rgb)
    if key not in images:
        images[key] = tk.PhotoImage(master=root, format="png", data=_encoded(name, density, rgb))
    return images[key]


def image_spec(images: list[tuple[str, tk.PhotoImage]]) -> tuple:
    """What ttk's ``-image`` takes for pictures per state (the first entry is the normal one)."""
    (_normal, first), *per_state = images
    return (first, *(part for entry in per_state for part in entry))


def _rgb(widget: tk.Misc, colour: str) -> tuple[int, int, int]:
    """Any Tk colour (hex, name, system colour) as an 8-bit RGB triple."""
    red, green, blue = widget.winfo_rgb(colour)
    return red >> 8, green >> 8, blue >> 8


def button_icon(button: ttk.Button) -> str | None:
    """Return the icon name *button* shows (``None`` = no icon)."""
    return getattr(button, _ICON_ATTR, None)


def density_for_widget(widget: tk.Misc) -> float:
    """Density of the icons on *widget*'s screen (1.0 at 96 DPI)."""
    return density_for_scaling(float(widget.tk.call("tk", "scaling")))


def icon_images(button: ttk.Button, name: str) -> list[tuple[str, tk.PhotoImage]]:
    """The icon in the text colour of *button*'s style: ``("", normal)``, then one entry per ttk state.

    For bw-gui's own widgets that put the icon into a picture of theirs (the tiles of a tool
    bar); a plain button uses :func:`set_button_icon`.
    """
    style_name = str(button.cget("style")) or button.winfo_class()
    style = ttk.Style(button)

    def image(state: tuple[str, ...]) -> tk.PhotoImage:
        """The icon in the colour the text has in this state."""
        colour = str(style.lookup(style_name, "foreground", state) or style.lookup(".", "foreground"))
        return icon_image(button, name, colour)

    return [("", image(()))] + [(state, image((state,))) for state in _STATES]


def refresh_button_icon(button: ttk.Button) -> None:
    """Colour *button*'s icon from its style's foreground again (no-op without icon).

    Call after the button's style changed; theme switches are handled already.
    """
    name = button_icon(button)
    if name is None or not button.winfo_exists():
        return
    button.configure(image=image_spec(icon_images(button, name)), compound=getattr(button, _COMPOUND_ATTR, "image"))


def set_button_icon(button: ttk.Button, name: str, *, text_beside: bool = False) -> None:
    """Show the drawn icon *name* on *button*, coloured like its text in every state and theme.

    Args:
        button:      A ttk button (any style).
        name:        One of :data:`ICON_NAMES`.
        text_beside: ``True`` shows the button's text right of the icon; ``False``
                     (default) shows the icon alone.

    Raises:
        KeyError: *name* is not a drawn icon.
    """
    if name not in ICON_NAMES:
        raise KeyError(name)
    first = button_icon(button) is None
    setattr(button, _ICON_ATTR, name)
    setattr(button, _COMPOUND_ATTR, "left" if text_beside else "image")
    refresh_button_icon(button)
    if first:
        ref = weakref.ref(button)

        def _on_theme(_change: object) -> None:
            current = ref()
            if current is not None:
                refresh_button_icon(current)

        register_theme_listener(_on_theme, owner=button)
