"""How long the user has not touched keyboard or mouse - for work that should wait for a quiet moment.

Wraps Tk's ``tk inactive``: milliseconds since the last user input on the
display, **system-wide** (Windows: ``GetLastInputInfo``; X11: the screensaver
extension). Mouse movement counts as input, and so does input in another
program. Apps use it instead of binding every key and button themselves
(which the event contracts forbid, and which would miss events a binding in
front stops with ``"break"``).

Contract:

* A query, not a subscription: nothing is bound, nothing to clean up, no
  callbacks, no re-entrancy.
* Never raises. ``None`` where Tk cannot tell (``-1``, a Tcl error, a
  destroyed widget) - callers decide for themselves what that means (e.g.
  rely on their own debounce only).
* Never calls ``tk inactive reset``: that would reset the system's
  screensaver timer, a side effect outside the app.
"""

from __future__ import annotations

import tkinter as tk


def user_idle_ms(widget: tk.Misc) -> int | None:
    """Milliseconds since the user's last keyboard or mouse input (system-wide), or ``None`` if unknown.

    Args:
        widget: Any widget of the app (only its Tcl interpreter is used).

    Returns:
        A non-negative number of milliseconds, or ``None`` when the platform
        or Tk build cannot report it or the query fails.
    """
    try:
        value = int(widget.tk.call("tk", "inactive"))
    except (tk.TclError, ValueError, TypeError, AttributeError, RuntimeError):
        return None
    return value if value >= 0 else None
