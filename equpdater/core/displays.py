"""The monitors Windows has and the resolutions each one offers (read only). Qt-free.

Why this exists: the game builds its video-settings list from what Direct3D 9 reports for ONE display adapter, and with
several monitors each monitor is its own adapter. A DXVK build that reports a different list per monitor (DXVK 3.2 does,
like native Direct3D) shows only that monitor's resolutions. On a 3440x1440 + 1920x1080 desk, if the game asks about the
1080p one, nothing wider than 1920x1080 is offered. This module finds that situation (``single_adapter_helps``) and
describes the displays for the support report. It never changes anything and never invents a resolution: every number is
what ``EnumDisplaySettings`` returned for that monitor.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from .. import platforms


class _DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", wintypes.WORD), ("dmDriverVersion", wintypes.WORD),
                ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
                ("dmPositionX", ctypes.c_long), ("dmPositionY", ctypes.c_long), ("dmDisplayOrientation", wintypes.DWORD),
                ("dmDisplayFixedOutput", wintypes.DWORD), ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
                ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short),
                ("dmFormName", ctypes.c_wchar * 32), ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD), ("dmDisplayFlags", wintypes.DWORD),
                ("dmDisplayFrequency", wintypes.DWORD), ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD),
                ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD), ("dmReserved1", wintypes.DWORD),
                ("dmReserved2", wintypes.DWORD), ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("DeviceName", ctypes.c_wchar * 32), ("DeviceString", ctypes.c_wchar * 128),
                ("StateFlags", wintypes.DWORD), ("DeviceID", ctypes.c_wchar * 128), ("DeviceKey", ctypes.c_wchar * 128)]


ATTACHED, PRIMARY = 0x1, 0x4
ENUM_CURRENT = -1
LIMIT = 4000                                              # a sanity bound on one monitor's mode list


def query() -> list:
    """Every attached display: {"name", "primary", "width", "height", "modes", "resolutions", "widest", "widest_resolution"}.
    ``modes`` counts 32-bit colour entries the way a Direct3D 9 caller sees them (one per resolution and refresh rate).
    [] when not on Windows or when Windows cannot be asked."""
    if not platforms.WINDOWS:
        return []
    out = []
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_DISPLAY_DEVICEW), wintypes.DWORD]
        user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_DEVMODEW)]
        i = 0
        while i < 64:
            dev = _DISPLAY_DEVICEW()
            dev.cb = ctypes.sizeof(dev)
            if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
                break
            i += 1
            if not dev.StateFlags & ATTACHED:
                continue
            cur = _DEVMODEW()
            cur.dmSize = ctypes.sizeof(cur)
            have = user32.EnumDisplaySettingsW(dev.DeviceName, ENUM_CURRENT & 0xFFFFFFFF, ctypes.byref(cur))
            modes, res, j = 0, {}, 0
            m = _DEVMODEW()
            m.dmSize = ctypes.sizeof(m)
            while j < LIMIT and user32.EnumDisplaySettingsW(dev.DeviceName, j, ctypes.byref(m)):
                j += 1
                if m.dmBitsPerPel == 32:
                    modes += 1
                    res.setdefault((int(m.dmPelsWidth), int(m.dmPelsHeight)), set()).add(int(m.dmDisplayFrequency))
            widest = max(res, key=lambda r: (r[0], r[1])) if res else (0, 0)
            out.append({"name": dev.DeviceName, "primary": bool(dev.StateFlags & PRIMARY),
                        "width": int(cur.dmPelsWidth) if have else widest[0], "height": int(cur.dmPelsHeight) if have else widest[1],
                        "modes": modes, "resolutions": len(res), "widest": widest[0], "widest_resolution": "%dx%d" % widest,
                        "refresh_rates": sorted({hz for v in res.values() for hz in v})})
    except Exception:                                                     # noqa: BLE001 - a report must never fail the launcher
        return out
    return out


def aspect_name(width: int, height: int) -> str:
    """16:9 / 21:9 / 32:9 / 16:10 / 4:3 ..., by the nearest common ratio (a label for people, never used to choose anything)."""
    if not width or not height:
        return "?"
    r = width / height
    for name, want in (("4:3", 4 / 3), ("16:10", 1.6), ("16:9", 16 / 9), ("21:9", 21 / 9), ("32:9", 32 / 9), ("9:16", 9 / 16)):
        if abs(r - want) < 0.08:
            return name
    return "%.2f:1" % r


def single_adapter_helps(displays: list) -> bool:
    """True when the monitors do not all offer the same widest resolution and the PRIMARY one offers the most.

    That is the case where a game that asks Direct3D about a secondary monitor sees a shorter list than the player's main
    display can run (a 3440x1440 primary beside a 1920x1080). Exposing the primary display's modes through one adapter
    (DXVK's ``d3d9.enumerateByDisplays = False``) gives the game the main display's complete list, which is what a single
    monitor or an older DXVK gave. With one monitor, or monitors of the same size, nothing would change, so it is not
    needed and not asked for."""
    shown = [d for d in displays if d.get("widest")]
    if len(shown) < 2:
        return False
    primary = next((d for d in shown if d.get("primary")), None)
    if primary is None:
        return False
    others = [d for d in shown if d is not primary]
    return primary["widest"] > max(d["widest"] for d in others)
