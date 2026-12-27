"""Process-wide "reduce motion" flag (appearance setting ``reduce_motion``).

One flag per process, like the theme intensity: every animated widget of every
program asks :func:`reduce_motion` before it animates and, when it is set, jumps
straight to the end state. Programs never keep an own copy of the flag; the
appearance settings (``bw_gui.dialogs.appearance_settings``) set it through
``BwBaseWindow.apply_appearance_settings`` or ``ModuleHost.apply_appearance_settings``.
"""

from __future__ import annotations

__all__ = ["reduce_motion", "set_reduce_motion"]

_reduce_motion = False


def set_reduce_motion(enabled: bool) -> None:
    """Switch animations off (``True``) or on (``False``) for the whole process.

    Args:
        enabled: ``True`` means "reduce motion": animated widgets show their end
            state at once. Any truthy value counts as ``True``.
    """
    global _reduce_motion
    _reduce_motion = bool(enabled)


def reduce_motion() -> bool:
    """``True`` if animations should be skipped (the user chose "Bewegung reduzieren")."""
    return _reduce_motion
