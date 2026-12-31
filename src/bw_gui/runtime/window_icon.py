"""Program symbol of a window and the process's taskbar identity (Windows).

Why here: every bw-gui program shows its own ``.ico`` in the title bar and the
taskbar. Tk's ``iconbitmap`` alone leaves Windows showing the Python symbol in the
taskbar and at Alt+Tab, so the small and the big icon are also set through the
WinAPI. Before, Blattwerk, Kursplaner and Kartograph each carried a copy of this.

API:

* :func:`configure_process_identity` (``app_user_model_id``) - give the process its
  own AppUserModelID, so the taskbar groups and pins it as this program instead of
  "Python". Only the entry point that owns the process calls it, before the first
  window (``MODULE_HOST_CONTRACT.md`` invariant 4: never a ``gui_module``).
* :func:`apply_window_icon` (``window``, ``icon_path``) - show the ``.ico`` at
  *icon_path* on the window, its later dialogs (``iconbitmap(default=...)``) and the
  taskbar. ``BwBaseWindow(icon=...)`` and ``ModuleHost(icon=...)`` call it; a
  program calls it itself only for a root it creates without them.

Invariants:

* **Windows only:** both functions are no-ops on other platforms.
* **Never fatal:** a missing or unreadable file, a Tcl error or a failing WinAPI call
  leaves the window as it is; a program symbol is not worth a crash.
* **Embedded modules set nothing:** the symbol belongs to the host window
  (``BwBaseWindow.is_embedded``, invariant 5); ``BwBaseWindow`` skips the call there.
* **Changing the AppUserModelID** detaches pinned taskbar symbols from the running
  window; programs note such a change in their CHANGELOG.
"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path

from bw_gui.files import query as file_query

__all__ = ["apply_window_icon", "configure_process_identity"]

_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x0010
_LR_DEFAULTSIZE = 0x0040
_WM_SETICON = 0x0080
_ICON_SMALL = 0
_ICON_BIG = 1
_GCLP_HICON = -14
_GCLP_HICONSM = -34
_GA_ROOT = 2


def _is_windows() -> bool:
    """Whether the process runs on Windows (the only platform these calls act on)."""
    return sys.platform.startswith("win")


def configure_process_identity(app_user_model_id: str) -> None:
    """Give the process its own taskbar identity (AppUserModelID).

    Call it once at the very start of the program's own entry point, before the first
    window is created; Windows groups the taskbar button by this id from then on.

    Args:
        app_user_model_id: A neutral, stable id such as ``"Blattwerk.Desktop"`` (no
            personal folder or cloud names). Changing it later detaches pinned symbols.
    """
    if not _is_windows():
        return
    try:
        import ctypes

        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        shell32.SetCurrentProcessExplicitAppUserModelID(app_user_model_id)
    except Exception:  # noqa: BLE001 - optional cosmetics, see "Never fatal"
        return


def apply_window_icon(window: tk.Misc, icon_path: Path | None) -> None:
    """Show the program symbol on *window*, its dialogs and the taskbar.

    Tk's ``iconbitmap(default=...)`` covers the title bar of this window and of every
    later toplevel; the WinAPI step then sets the small (16 px) and big (system size)
    icon of the top-level native window, which the taskbar and Alt+Tab show.

    Args:
        window:    The Tk root (or toplevel) of the program.
        icon_path: The program's ``.ico`` (e.g. ``AssetRoot.path_for_library("app.ico")``);
            ``None`` or a missing file changes nothing.
    """
    if not _is_windows() or icon_path is None or not file_query.is_file(icon_path):
        return
    try:
        window.iconbitmap(default=str(icon_path))
    except tk.TclError:
        return
    _apply_native_icon(window, Path(icon_path))


def _apply_native_icon(window: tk.Misc, icon_path: Path) -> None:
    """Set the small and big icon of the window's top-level native window via WinAPI.

    Tk may hand out a child HWND; ``GetAncestor(GA_ROOT)`` finds the frame window the
    taskbar knows. Both the per-window icon (``WM_SETICON``) and the class icon
    (``SetClassLongPtrW``) are set, since Windows reads either depending on the place.
    """
    try:
        import ctypes

        window.update_idletasks()
        user32 = ctypes.windll.user32
        user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        user32.SendMessageW.restype = ctypes.c_void_p
        user32.SetClassLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        user32.SetClassLongPtrW.restype = ctypes.c_void_p
        user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.GetAncestor.restype = ctypes.c_void_p

        hwnd = user32.GetAncestor(ctypes.c_void_p(window.winfo_id()), _GA_ROOT) or window.winfo_id()
        hwnd = ctypes.c_void_p(hwnd)
        small = user32.LoadImageW(None, str(icon_path), _IMAGE_ICON, 16, 16, _LR_LOADFROMFILE)
        big = user32.LoadImageW(None, str(icon_path), _IMAGE_ICON, 0, 0, _LR_LOADFROMFILE | _LR_DEFAULTSIZE)
        if small:
            user32.SendMessageW(hwnd, _WM_SETICON, ctypes.c_void_p(_ICON_SMALL), small)
            user32.SetClassLongPtrW(hwnd, _GCLP_HICONSM, small)
        if big:
            user32.SendMessageW(hwnd, _WM_SETICON, ctypes.c_void_p(_ICON_BIG), big)
            user32.SetClassLongPtrW(hwnd, _GCLP_HICON, big)
    except Exception:  # noqa: BLE001 - optional cosmetics, see "Never fatal"
        return
