"""Finds this app's own top-level window. The title alone is not enough: a File Explorer window for a folder called
"Caezen" has the same title, so a window only counts when it belongs to this process, is visible and matches the title.
`windows` is injectable for tests: a callable returning (hwnd, pid, visible, title) for every top-level window.
"""
import ctypes
import os
import sys
from ctypes import wintypes


def _enum_windows() -> list:
    """(hwnd, pid, visible, title) for every top-level window; empty off Windows."""
    if sys.platform != "win32":
        return []
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        found.append((hwnd, pid.value, bool(user32.IsWindowVisible(hwnd)), buf.value))
        return True

    user32.EnumWindows(proc(visit), 0)
    return found


def find_own_window(title: str, pid: int = None, windows=None):
    """The handle of this process's visible top-level window titled `title`, or None when there is none (yet)."""
    pid = os.getpid() if pid is None else pid
    try:
        listing = (windows or _enum_windows)()
    except Exception:
        return None
    for hwnd, owner, visible, text in listing:
        if owner == pid and visible and text == title and hwnd:
            return hwnd
    return None
