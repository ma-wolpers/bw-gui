"""``bw_gui.runtime.widgets``: the ttk namespace with bw-gui primitives in place of ttk ones.

Every public name of ``tkinter.ttk`` stays available under the same name (a coverage
test enforces it). bw-gui primitives replace these ttk classes:

* ``Scrollbar`` -- the native themed scrollbar ``bw_gui.runtime.scrollbar.Scrollbar``
  (resolved lazily on first access because it imports the theming package, which
  itself imports this namespace);
* ``Label``, ``Checkbutton``, ``Radiobutton``, ``Frame``, ``Labelframe``/``LabelFrame``
  -- the surface-aware classes of ``_surface_widgets``: they take the background of
  the frame they sit on (``docs/THEME_CONTRACT.md``, "Surfaces").
"""

from __future__ import annotations

from tkinter import ttk as _ttk

from . import _surface_widgets

_PRIMITIVES = {name: getattr(_surface_widgets, name)
               for name in ("Label", "Checkbutton", "Radiobutton", "Frame", "Labelframe", "LabelFrame")}

# Re-export the public ttk namespace explicitly (no star import: the facade only provides
# names, it creates no widgets). ``Scrollbar`` is left out and resolved to the primitive.
globals().update({name: getattr(_ttk, name) for name in _ttk.__all__ if name != "Scrollbar"})
globals().update(_PRIMITIVES)
__all__ = list(_ttk.__all__)


def __getattr__(name: str):
    """Resolve ``Scrollbar`` to the bw-gui primitive and any other name to ``tkinter.ttk``."""
    if name == "Scrollbar":
        from .scrollbar import Scrollbar

        globals()["Scrollbar"] = Scrollbar
        return Scrollbar
    return getattr(_ttk, name)
