"""Pictures inside the text lines of a doc view, e.g. set formulas (``ImageRun``).

An app that can draw something as part of a sentence (Korrektor: formulas via
matplotlib) puts an ``ImageRun`` between the ``TextRun``s of ``insert_runs``.
bw-gui does not know what is drawn; it asks the run's ``render(em_px, color_hex)``
for a picture and takes care of everything a text line needs:

* **Baseline:** Tk can only centre a picture in its line. The picture is therefore
  put on a transparent canvas whose centre is the centre of the surrounding font,
  which makes the two baselines meet (``_aligned``).
* **Theme and font size:** ``configure_doc_text_tags`` calls
  ``refresh_inline_images``, so pictures follow a theme switch and a zoom like text.
* **Width:** a picture wider than the view is drawn again in a smaller size, because
  Tk would cut it off (``ZoomableDocText`` refreshes after a width change).
* **No picture:** if ``render`` returns ``None`` at insertion, ``alt`` is written as text.

GRENZE: selected and copied text does not contain the pictures (Tk copies characters only).
"""

from __future__ import annotations

import base64
import tkinter as tk
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import font as tkfont

__all__ = ["ImageRun", "InlineImage", "insert_inline_image", "refresh_inline_images"]

_FIT_RESERVE_PX = 4
"""Spare width of a shrunk picture: its margins do not shrink with the font size."""


@dataclass(frozen=True)
class InlineImage:
    """A drawn picture: PNG with transparency, its size, and how far it reaches below the baseline.

    ``depth_px`` is negative when the picture ends above the baseline (a centred dot).
    """

    png: bytes
    width_px: int
    height_px: int
    depth_px: int = 0


@dataclass(frozen=True)
class ImageRun:
    """One picture between ``TextRun``s.

    Attributes:
        alt: Text shown when there is no picture.
        render: ``render(em_px, color_hex)`` draws it for a font size in screen
            pixels and the text colour, or returns ``None``. Called again after
            every theme, size or width change, so it should cache.
    """

    alt: str
    render: Callable[[float, str], InlineImage | None]


@dataclass
class _Embedded:
    """One picture in a ``Text``: what draws it, its block tag, and the Tk image (Tk needs the reference)."""

    run: ImageRun
    block_tag: str
    photo: tk.PhotoImage


_embedded: weakref.WeakKeyDictionary[tk.Text, dict[str, _Embedded]] = weakref.WeakKeyDictionary()
"""Per ``Text`` the pictures it shows, by their name in the ``Text``."""


def insert_inline_image(text: tk.Text, run: ImageRun, tags: tuple[str, ...]) -> bool:
    """Put ``run`` at the end of ``text``.

    Args:
        text: The doc view; its tags must be configured (``configure_doc_text_theme``).
        run: The picture.
        tags: Tags of the picture; the first one is the block tag that decides font and colour.

    Returns:
        ``False`` if there is no picture; the caller then writes ``run.alt``.
    """
    image = _drawn(text, run, tags[0])
    if image is None:
        return False
    photo = tk.PhotoImage(master=text)
    _aligned(photo, image, _block_font(text, tags[0]))
    name = text.image_create("end", image=photo, align="center")
    for tag in tags:
        text.tag_add(tag, name)
    _shown(text)[name] = _Embedded(run, tags[0], photo)
    return True


def refresh_inline_images(text: tk.Text) -> None:
    """Draw every picture of ``text`` again for the current font size, colour and width."""
    for picture in _shown(text).values():
        image = _drawn(text, picture.run, picture.block_tag)
        if image is not None:
            _aligned(picture.photo, image, _block_font(text, picture.block_tag))


def _shown(text: tk.Text) -> dict[str, _Embedded]:
    """The pictures still in ``text``; those deleted with their text are forgotten here."""
    pictures = _embedded.setdefault(text, {})
    if pictures:
        present = set(text.tk.splitlist(text.image_names()))  # Tk gives "" for none
        for name in [name for name in pictures if name not in present]:
            del pictures[name]
    return pictures


def _block_font(text: tk.Text, block_tag: str) -> tkfont.Font:
    """The font of a block tag (``"body"``, ``"list_item"``, a heading)."""
    return tkfont.Font(root=text, font=text.tag_cget(block_tag, "font"))


def _em_px(text: tk.Text, font: tkfont.Font) -> float:
    """Font size in screen pixels (Tk: positive sizes are points, negative ones pixels)."""
    size = int(font.cget("size"))
    return float(-size) if size < 0 else float(text.winfo_fpixels(f"{size}p"))


def _available_width(text: tk.Text, block_tag: str) -> int | None:
    """Widest picture that fits into a wrapped line, or ``None`` while the view has no size yet."""
    if text.winfo_width() <= 1:
        return None
    frame = sum(int(text.winfo_fpixels(text.cget(option))) for option in ("padx", "borderwidth", "highlightthickness"))
    indents = (text.tag_cget(block_tag, option) for option in ("lmargin1", "lmargin2"))
    indent = max(int(text.winfo_fpixels(value)) if value else 0 for value in indents)
    return max(1, text.winfo_width() - 2 * frame - indent)


def _drawn(text: tk.Text, run: ImageRun, block_tag: str) -> InlineImage | None:
    """Ask ``run`` for its picture; a second time in a smaller size if it is too wide for the view."""
    em_px = _em_px(text, _block_font(text, block_tag))
    color = str(text.tag_cget(block_tag, "foreground"))
    image = run.render(em_px, color)
    available = _available_width(text, block_tag)
    if image is None or available is None or image.width_px <= available:
        return image
    return run.render(em_px * max(1, available - _FIT_RESERVE_PX) / image.width_px, color) or image


def _aligned(photo: tk.PhotoImage, image: InlineImage, font: tkfont.Font) -> None:
    """Draw ``image`` into ``photo``, padded so that a centred ``photo`` puts it on the text's baseline.

    The centre of a text line lies ``(ascent - descent) / 2`` above its baseline.
    With ``above`` and ``below`` as the canvas's parts on both sides of the
    baseline, ``above - below`` must equal ``ascent - descent``; the smallest
    such canvas that still holds the picture is used.
    """
    offset = font.metrics("ascent") - font.metrics("descent")
    ascent = image.height_px - image.depth_px
    above = max(ascent, image.depth_px + offset)
    below = above - offset
    source = tk.PhotoImage(master=photo.tk, format="png", data=base64.b64encode(image.png))
    photo.blank()
    photo.configure(width=image.width_px, height=max(1, above + below))
    photo.tk.call(photo, "copy", source, "-to", 0, above - ascent)
