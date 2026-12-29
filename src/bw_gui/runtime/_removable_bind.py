"""One Tk binding that can be taken away again without touching the others (private to bw-gui).

tkinter's own ``unbind(sequence, funcid)`` removes every script of the sequence on older
Python versions, so a removable binding edits the script itself.
"""

from __future__ import annotations

from typing import Any, Callable

from bw_gui.contracts.subscription import Subscription


def bind_removable(widget: Any, tag: str, sequence: str, func: Callable[[Any], object]) -> Subscription:
    """Add *func* for *sequence* on the bindtag *tag*; removal unbinds exactly this script.

    The Tcl command belongs to *widget*, not to the interpreter root: tkinter's
    public ``bind_class`` registers it on the root, so a destroyed widget's handler
    (and everything its closure references, usually the widget) lived until the
    root was destroyed. ``Misc._bind`` on the widget is the same call as
    ``bind_class`` with the widget as command owner; ``widget.destroy()`` deletes the
    command after Tk delivered ``<Destroy>``. This is the only use of that internal
    (pinned by ``test_pointer.py::test_destroyed_widget_releases_its_handlers``).

    Args:
        widget: Owner of the Tcl command; the binding dies with it.
        tag: The bindtag; ``str(widget)`` is the same as ``widget.bind(..., add="+")``.
        sequence: Tk event sequence.
        func: Called with the raw Tk event; returning ``"break"`` consumes it.
    """
    funcid = widget._bind(("bind", tag), sequence, func, True)

    def _remove() -> None:
        try:
            script = widget.tk.call("bind", tag, sequence)
            lines = [line for line in str(script).split("\n") if line.strip() and funcid not in line]
            widget.tk.call("bind", tag, sequence, "\n".join(lines))
        except Exception:
            pass
        try:
            widget.deletecommand(funcid)  # owned by the widget (see above)
        except Exception:
            pass

    return Subscription(_remove)
