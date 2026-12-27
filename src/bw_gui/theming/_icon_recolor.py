"""Recolor monochrome icons quickly: one mask per source image, shared copies for icon buttons.

Private module; ``_widget_utils`` (``icon_button``, ``recolor_photo*``) is the only user.

How it works:

* **Opaque runs, once per source image.** The source's alpha mask is read once
  (``transparency_get`` per pixel, the slow Tcl part) and kept as horizontal runs
  of opaque pixels, ``(x0, y, x1, y + 1)``. A new ``PhotoImage`` starts fully
  transparent, so a recolored copy is just one ``put(color, to=run)`` per run,
  about 40 Tcl calls for a 20x20 icon instead of 800 (spike 2026-12-27:
  1.06 ms -> 0.23 ms, same pixels).
* **Shared copies for icon buttons.** ``icon_button`` shows the same source in
  the same color on many buttons (and builds a disabled copy for each); those
  copies are cached per ``(source, color)`` and shared. ttk only keeps the Tcl
  image name, so sharing is safe as long as nobody draws into the copy, which
  only bw-gui could, because the button's images are never handed out.
  ``recolor_photo``/``recolor_photo_token``/``recolor_photo_domain`` give the
  consumer its own new image (it may change it) and use only the mask cache.

Both caches are keyed weakly by the source image: when the source is gone,
its mask and copies go with it. The size is stored with the mask, so a source
resized in place is read again.

GRENZE: A source image whose pixels change in place at the same size (``put``
or ``read`` on it after it was first recolored) keeps the old mask and copies.
Icons are loaded once and never drawn into; an app that changes an icon
creates a new ``PhotoImage``.
"""

from __future__ import annotations

import tkinter as tk
import weakref

Run = tuple[int, int, int, int]

_masks: weakref.WeakKeyDictionary[tk.PhotoImage, tuple[int, int, tuple[Run, ...]]] = weakref.WeakKeyDictionary()
_shared: weakref.WeakKeyDictionary[tk.PhotoImage, dict[str, tk.PhotoImage]] = weakref.WeakKeyDictionary()


def _is_transparent(base: tk.PhotoImage, x: int, y: int) -> bool:
    """Whether pixel ``(x, y)`` of *base* is fully transparent; a Tcl error counts as opaque."""
    try:
        return bool(base.transparency_get(x, y))
    except tk.TclError:
        return False


def _read_runs(base: tk.PhotoImage, width: int, height: int) -> tuple[Run, ...]:
    """Read the alpha mask of *base* as horizontal runs of opaque pixels.

    Without ``transparency_get`` (very old Tk) the whole image counts as one
    opaque area per row, as the old per-pixel code did.
    """
    if not hasattr(base, "transparency_get"):
        return tuple((0, y, width, y + 1) for y in range(height))
    runs: list[Run] = []
    for y in range(height):
        x = 0
        while x < width:
            if _is_transparent(base, x, y):
                x += 1
                continue
            start = x
            while x < width and not _is_transparent(base, x, y):
                x += 1
            runs.append((start, y, x, y + 1))
    return tuple(runs)


def opaque_runs(base: tk.PhotoImage) -> tuple[int, int, tuple[Run, ...]]:
    """Return ``(width, height, runs)`` of *base*, read once and cached.

    Args:
        base: Source image (typically a monochrome toolbar icon).

    Returns:
        The image size and its opaque pixels as runs ``(x0, y, x1, y + 1)``,
        ready for ``PhotoImage.put(color, to=run)``.
    """
    width, height = int(base.width()), int(base.height())
    cached = _masks.get(base)
    if cached is not None and cached[:2] == (width, height):
        return cached
    entry = (width, height, _read_runs(base, width, height))
    _masks[base] = entry
    _shared.pop(base, None)  # copies of the old size are stale
    return entry


def recolored_copy(base: tk.PhotoImage, fg_hex: str) -> tk.PhotoImage:
    """Return a new image like *base* with every opaque pixel set to *fg_hex*.

    The copy belongs to the caller (it may draw into it). It is created in the
    interpreter of *base*.

    Args:
        base:   Source image.
        fg_hex: ``"#RRGGBB"`` color for all non-transparent pixels.

    Returns:
        New ``tk.PhotoImage`` with the size and alpha mask of *base*.
    """
    width, height, runs = opaque_runs(base)
    recolored = tk.PhotoImage(master=base.tk, width=width, height=height)
    for run in runs:
        recolored.put(fg_hex, to=run)
    return recolored


def shared_recolored(base: tk.PhotoImage, fg_hex: str) -> tk.PhotoImage:
    """Return the cached recolored copy of *base* in *fg_hex*, built on first use.

    Only for images bw-gui shows itself and never draws into (icon buttons):
    every caller with the same source and color gets the same image.

    Args:
        base:   Source image.
        fg_hex: ``"#RRGGBB"`` color for all non-transparent pixels.

    Returns:
        The shared ``tk.PhotoImage``; do not change it.
    """
    opaque_runs(base)  # validates the size first, may drop stale copies
    copies = _shared.setdefault(base, {})
    image = copies.get(fg_hex)
    if image is None:
        image = recolored_copy(base, fg_hex)
        copies[fg_hex] = image
    return image
