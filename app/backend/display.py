"""Restore the PC's primary display mode after a streaming session.

The upstream launcher switches a monitor larger than 1920x1080 down to 1920x1080
while streaming (``--match-display=auto``) and is meant to switch it back on
exit.  That restore does not run when the launcher is closed or killed uncleanly
(e.g. the window is closed, or it is force-stopped), which leaves the monitor
stuck at 1920x1080.

This module reverts the primary display to the user's *saved* (registry) mode.
The streaming switch is a dynamic change (it does not update the registry), so
``ChangeDisplaySettings(NULL, 0)`` returns the display to the normal desktop
mode — undoing the switch no matter how the launcher ended.  It is idempotent:
when the display is already at its default it does nothing.

Windows-only; a no-op (returns True) on other platforms.  Never raises.
"""

from __future__ import annotations

import os

# ChangeDisplaySettings return codes we care about.
_DISP_CHANGE_SUCCESSFUL = 0


def restore_default_display() -> bool:
    """Revert the primary display to its registry-default resolution/refresh.

    Returns ``True`` on success or when there is nothing to do (non-Windows, or
    the display is already at its default); ``False`` only if the Windows call
    reported a failure.  Never raises.
    """
    if os.name != "nt":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.ChangeDisplaySettingsW.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        user32.ChangeDisplaySettingsW.restype = ctypes.c_long
        # NULL devmode + 0 flags = return to the mode stored in the registry
        # (the user's normal desktop mode), undoing a temporary dynamic switch.
        return user32.ChangeDisplaySettingsW(None, 0) == _DISP_CHANGE_SUCCESSFUL
    except Exception:  # noqa: BLE001 - best effort; must never crash a caller.
        return False
