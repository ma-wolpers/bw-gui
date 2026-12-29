"""The tile of a tool bar: a picture, and small beside it the key or the mark of a drawer.

Bar, drawer and toolbox show the same tile. Every tile has the same size, whatever it
shows: the picture is centred on an area of fixed size and the text beside it has room for
one character. So nothing moves when a slot shows another tool.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from bw_gui.runtime import widgets
from bw_gui.theming._icons import icon_images, image_spec

__all__ = ["DRAWER_MARK", "Tile", "TileFace"]

STYLE = "Tile.TButton"
MARKED_STYLE = "SelectedTile.TButton"
DRAWER_MARK = "›"
"""Stands in place of the key where a drawer opens."""
_MARK_CHARS = 2  # in widths of "0": room for the widest letter, W


@dataclass(frozen=True)
class TileFace:
    """What a tile shows: exactly one of a picture, a drawn icon or a short text.

    Attributes:
        image: A picture of the program in its own colours, no larger than the face. The tile
            copies it; draw a new one instead of changing it, or the tile keeps the old.
        icon: One of ``bw_gui.theming.ICON_NAMES``; it takes the colour of the text.
        text: A few characters, e.g. ``"A+"``; a longer text makes the tile wider.

    Raises:
        ValueError: None or several of them are given.
    """

    image: tk.PhotoImage | None = None
    icon: str | None = None
    text: str | None = None

    def __post_init__(self) -> None:
        """Refuse a face that says nothing or two things."""
        if sum(part is not None for part in (self.image, self.icon, self.text)) != 1:
            raise ValueError("a TileFace needs exactly one of image, icon and text")


class Tile(widgets.Button):
    """One tile; :meth:`show` sets everything it shows."""

    def __init__(self, parent: Any, *, face_size: tuple[int, int], command: Callable[[], object]) -> None:
        """An empty tile.

        Args:
            parent: Parent widget.
            face_size: Width and height of the area for the picture, in pixels.
            command: Called by a click.
        """
        super().__init__(parent, style=STYLE, command=command, takefocus=False)
        self._face_size = face_size
        self._shown: tuple | None = None
        self._images: list[tk.PhotoImage] = []

    def show(self, face: TileFace, mark: str = "", *, marked: bool = False, enabled: bool = True) -> None:
        """Show this; does nothing if the tile already shows it.

        Args:
            face: The picture.
            mark: One character beside it: the key, or :data:`DRAWER_MARK`.
            marked: Highlight the tile: chosen or ticked.
            enabled: ``False``: visible, but a click does nothing.

        Raises:
            KeyError: ``face.icon`` is no drawn icon.
            ValueError: ``face.image`` is larger than the face.
        """
        shown = (face, mark, marked, enabled)
        if shown == self._shown:
            return
        self.configure(style=MARKED_STYLE if marked else STYLE)
        if face.text is not None:
            self._show_text(face.text, mark)
        else:
            pictures = icon_images(self, face.icon) if face.icon is not None else [("", face.image)]
            self._put(pictures, self._face_size)
            self.configure(text=mark, width=_MARK_CHARS, compound="left")
        self.state(["!disabled" if enabled else "disabled"])
        self._shown = shown

    def repaint(self) -> None:
        """Let the next :meth:`show` draw again, e.g. in the colours of another theme."""
        self._shown = None

    def _show_text(self, text: str, mark: str) -> None:
        """Text over an empty picture as wide as picture and mark of the other tiles, so all are equally large."""
        width, height = self._face_size
        self._put([("", None)], (width, height))
        self.configure(text="", width=_MARK_CHARS, compound="left")
        with_mark = self.winfo_reqwidth()
        self.configure(compound="image")
        self._put([("", None)], (width + with_mark - self.winfo_reqwidth(), height))
        self.configure(text=f"{text} {mark}".rstrip(), width=0, compound="center")  # 0: not the least width of a plain button

    def _put(self, pictures: list[tuple[str, tk.PhotoImage | None]], size: tuple[int, int]) -> None:
        """Centre each picture (one per ttk state) on an empty one of this size and show them."""
        width, height = size
        centred = []
        for state, picture in pictures:
            area = tk.PhotoImage(master=self, width=width, height=height)
            if picture is not None:
                left, top = (width - picture.width()) // 2, (height - picture.height()) // 2
                if left < 0 or top < 0:
                    raise ValueError(f"picture of {picture.width()}x{picture.height()} px on a face of {width}x{height} px")
                area.tk.call(area, "copy", picture, "-to", left, top)
            centred.append((state, area))
        self.configure(image=image_spec(centred))
        self._images = [area for _state, area in centred]  # Tk keeps none alive
