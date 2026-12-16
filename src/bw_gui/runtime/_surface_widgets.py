"""ttk content widgets that take the background of their surface (primitives of ``widgets``).

``bw_gui.runtime.widgets.Label``, ``Checkbutton``, ``Radiobutton``, ``Frame`` and
``Labelframe``/``LabelFrame`` are these classes: genuine ttk subclasses whose
style Tk uses is chosen by ``bw_gui.theming._surfaces.effective_style`` (contract:
``docs/THEME_CONTRACT.md``, "Surfaces").

Invariants:

* **One meaning per field:** ``cget("style")``, ``widget["style"]``,
  ``configure("style")`` and ``configure()`` report the style the program asked
  for. Only Tk itself (``tk.call(w, "cget", "-style")``) holds the derived one.
  GRENZE(theme-flaeche): code that asks Tk directly sees the derived name.
* **When:** on creation and on every ``configure(style=...)`` / ``widget["style"] = ...``
  (``config`` is a class alias in tkinter and is redefined here too).
* **Passing on:** after a style change the widget's descendants are resolved again,
  iteratively and through Tk directly (``tk.call(..., "configure", "-style", ...)``),
  so no ``configure`` override runs re-entrantly. A descendant that is a frame with
  its own style is a surface of its own: its subtree is not affected and skipped.
* A subclass that must react to a new effective style (e.g. ``ScrollableFrame``
  colouring its canvas) overrides :meth:`_on_surface_changed`.

The theming package is imported lazily (it imports this namespace itself).
"""

from __future__ import annotations

from tkinter import ttk

__all__ = ["Checkbutton", "Frame", "LabelFrame", "Labelframe", "Label", "Radiobutton", "restyle_subtree"]


def _effective(widget, requested: str) -> str:
    """Return the style Tk should use (late import: theming imports the widgets namespace)."""
    from bw_gui.theming._surfaces import effective_style

    return effective_style(widget, requested)


def _apply(widget) -> bool:
    """Give *widget* its effective style through Tk; return whether it changed."""
    wanted = _effective(widget, widget._bw_requested_style)
    current = str(widget.tk.call(widget._w, "cget", "-style"))
    if wanted == current:
        return False
    widget.tk.call(widget._w, "configure", "-style", wanted)
    widget._on_surface_changed()
    return True


def restyle_subtree(widget) -> None:
    """Resolve the effective style of every surface-aware descendant of *widget* again.

    Args:
        widget: The widget whose style (and therefore surface) just changed.
    """
    pending = list(widget.winfo_children())
    while pending:
        child = pending.pop()
        if isinstance(child, _OnSurface):
            if child.winfo_class() == "TFrame" and child._bw_requested_style:
                continue
            _apply(child)
        pending.extend(child.winfo_children())


class _OnSurface:
    """Mixin: remember the requested style, let Tk use the effective one (see module docstring)."""

    _bw_requested_style: str = ""

    def __init__(self, master=None, **kw) -> None:
        """Create the widget, then apply its effective style.

        Args:
            master: Parent widget.
            **kw:   ttk options; ``style`` is the *requested* style.
        """
        self._bw_requested_style = str(kw.pop("style", "") or "")
        super().__init__(master, **kw)
        _apply(self)

    def configure(self, cnf=None, **kw):
        """``ttk`` ``configure`` with the requested style in queries and the effective one in Tk."""
        if isinstance(cnf, str):
            result = super().configure(cnf)
            return (*result[:4], self._bw_requested_style) if cnf == "style" else result
        if cnf is None and not kw:
            result = super().configure()
            if result and "style" in result:
                result["style"] = (*result["style"][:4], self._bw_requested_style)
            return result
        options = {**(cnf or {}), **kw}
        if "style" not in options:
            return super().configure(options)
        self._bw_requested_style = str(options.pop("style") or "")
        result = super().configure(options) if options else None
        if _apply(self):
            restyle_subtree(self)
        return result

    config = configure

    def cget(self, key: str):
        """``cget`` that reports the requested style for ``"style"``."""
        if key == "style":
            return self._bw_requested_style
        return super().cget(key)

    __getitem__ = cget

    def __setitem__(self, key: str, value) -> None:
        """``widget[key] = value`` through :meth:`configure` (so ``style`` is resolved)."""
        self.configure({key: value})

    def _on_surface_changed(self) -> None:
        """Hook after Tk got a new effective style (default: nothing)."""


class Label(_OnSurface, ttk.Label):
    """``ttk.Label`` on its surface's background (transparent label styles only)."""


class Checkbutton(_OnSurface, ttk.Checkbutton):
    """``ttk.Checkbutton`` on its surface's background."""


class Radiobutton(_OnSurface, ttk.Radiobutton):
    """``ttk.Radiobutton`` on its surface's background."""


class Frame(_OnSurface, ttk.Frame):
    """``ttk.Frame``; without a style it is a transparent container on its surface."""


class Labelframe(_OnSurface, ttk.Labelframe):
    """``ttk.Labelframe`` (and its label) on its surface's background."""


LabelFrame = Labelframe
