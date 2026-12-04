"""How long since this computer was last used (keyboard or mouse, in any program). Qt-free, read-only.

Windows: ``GetLastInputInfo``. Linux: the X screen saver extension when there is an X display. ``None`` when the system
cannot say; the caller then falls back to what it saw itself. Only the elapsed time is read, never what was typed.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys


def _windows() -> float:
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        raise OSError("GetLastInputInfo failed")
    ctypes.windll.kernel32.GetTickCount.restype = wintypes.DWORD
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0     # survives the 49-day wrap


def _x11() -> float:
    class Info(ctypes.Structure):
        _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                    ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("event_mask", ctypes.c_ulong)]

    x11 = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
    xss = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Xss") or "libXss.so.1")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x11.XFree.argtypes = [ctypes.c_void_p]
    xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(Info)
    xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Info)]
    display = x11.XOpenDisplay(None)
    if not display:
        raise OSError("no X display")
    try:
        info = xss.XScreenSaverAllocInfo()
        try:
            if not xss.XScreenSaverQueryInfo(display, x11.XDefaultRootWindow(display), info):
                raise OSError("no screen saver extension")
            return info.contents.idle / 1000.0
        finally:
            x11.XFree(info)
    finally:
        x11.XCloseDisplay(display)


def system_idle_seconds() -> float | None:
    try:
        if sys.platform == "win32":
            return _windows()
        # Under Wayland the X extension only sees X programs, so it would call a busy player idle: say nothing instead.
        if os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            return _x11()
    except Exception:                                                    # noqa: BLE001 - an optional signal
        pass
    return None
