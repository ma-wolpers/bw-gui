"""Hosting: several bw-gui apps in one window (``docs/MODULE_HOST_CONTRACT.md``).

The top layer of bw-gui: it builds on ``runtime``, ``menu`` and ``widgets``, and
nothing in bw-gui imports it. ``BwBaseWindow`` and the shortcut binders only know the
small slot protocol in ``bw_gui.runtime._module_slot``.
"""

from .module_host import SWITCH_KEY_COUNT, ModuleHost

__all__ = ["ModuleHost", "SWITCH_KEY_COUNT"]
