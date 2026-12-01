"""Display compatibility, checked before the game starts. Qt-free, read-mostly, never raises, never changes a setting the
player chose.

How the WoW 1.12 client picks the resolutions it offers (VanillaMultiMonitorFix's own README, and measured here): it asks
Windows for display device number 0 (``EnumDisplayDevices``) and lists that one monitor's modes. With several monitors that
device is whichever Windows numbers first, not the main one. On a 3440x1440 main monitor beside a 1920x1080 numbered first,
the game offers nothing above 1920x1080. The mod ``VanillaMultiMonitorFix`` hooks that call and answers with the monitor named
in ``VMMFix_preferred_monitor.txt`` (its number as ``EnumDisplayDevices`` counts, attached or not). It is independent of
DXVK: DXVK changes what Direct3D 9 reports, not this list (see docs/v3/ULTRAWIDE.md).

The number in that file goes stale: Windows renumbers displays when a monitor is plugged in, a driver updates, or a
dock reconnects. So before every launch this module

* finds out whether the player is affected (several monitors, and the one the game would ask first is not the main one);
* if VanillaMultiMonitorFix is installed and its setting is missing, unreadable or names a display that is not attached,
  points it at the main display (the only case it writes);
* if the setting is valid but names a smaller monitor than the main one, leaves it (that can be the player's choice) and
  says so in the log;
* if the mod is not installed and the player is affected, says so in the log (it does not install anything unasked).

Single monitor: nothing to do, nothing written. Several graphics cards: the device list covers every card, so the same rule
applies. Repeated launches change nothing once the file is right (idempotent: the file is written only when its content
differs).
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from .. import platforms
from . import displays

MOD_DLL = "VanillaMultiMonitorFix.dll"
PREFERRED_FILE = "VMMFix_preferred_monitor.txt"
ATTACHED, PRIMARY = 0x1, 0x4


def devices() -> list:
    """Display devices in EnumDisplayDevices order (the numbering the mod and the game use), attached or not:
    {"index", "name", "gpu", "attached", "primary", "width", "height", "widest"}. [] off Windows."""
    if not platforms.WINDOWS:
        return []
    out = []
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(displays._DISPLAY_DEVICEW), wintypes.DWORD]
        user32.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(displays._DEVMODEW)]
        i = 0
        while i < 64:
            dev = displays._DISPLAY_DEVICEW()
            dev.cb = ctypes.sizeof(dev)
            if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
                break
            row = {"index": i, "name": dev.DeviceName, "gpu": dev.DeviceString, "attached": bool(dev.StateFlags & ATTACHED),
                   "primary": bool(dev.StateFlags & PRIMARY), "width": 0, "height": 0, "widest": 0}
            if row["attached"]:
                cur = displays._DEVMODEW()
                cur.dmSize = ctypes.sizeof(cur)
                if user32.EnumDisplaySettingsW(dev.DeviceName, 0xFFFFFFFF, ctypes.byref(cur)):
                    row["width"], row["height"] = int(cur.dmPelsWidth), int(cur.dmPelsHeight)
                m = displays._DEVMODEW()
                m.dmSize = ctypes.sizeof(m)
                j = 0
                while j < displays.LIMIT and user32.EnumDisplaySettingsW(dev.DeviceName, j, ctypes.byref(m)):
                    j += 1
                    row["widest"] = max(row["widest"], int(m.dmPelsWidth))
            out.append(row)
            i += 1
    except Exception:                                                     # noqa: BLE001 - never stops a launch
        return out
    return out


def _dlls_listed(client_dir: str) -> bool:
    try:
        with open(os.path.join(client_dir, "dlls.txt"), encoding="utf-8", errors="replace") as f:
            return any(line.strip().lower().split("/")[-1] == MOD_DLL.lower() for line in f if not line.strip().startswith("#"))
    except OSError:
        return False


def read_preferred(client_dir: str):
    """(raw text or None, the index it holds or None)."""
    try:
        with open(os.path.join(client_dir, PREFERRED_FILE), encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError:
        return None, None
    try:
        return raw, int(raw.strip())
    except ValueError:
        return raw, None


def analyse(client_dir: str, devs: list | None = None) -> dict:
    """What the game will be offered and why; no changes. Keys: monitors, affected, mod, preferred, game_asks, verdict."""
    devs = devices() if devs is None else devs
    attached = [d for d in devs if d["attached"]]
    primary = next((d for d in attached if d["primary"]), None)
    mod = os.path.isfile(os.path.join(client_dir, MOD_DLL)) and _dlls_listed(client_dir)
    raw, idx = read_preferred(client_dir)
    valid = idx is not None and 0 <= idx < len(devs) and devs[idx]["attached"]
    first = attached[0] if attached else None
    asked = (devs[idx] if (mod and valid) else first)                         # whose modes the game will list
    affected = bool(len(attached) >= 2 and primary and first is not primary and primary["widest"] > (first["widest"] if first else 0))
    out = {"monitors": len(attached), "mod_installed": mod, "preferred_text": raw, "preferred_index": idx, "preferred_valid": valid,
           "game_asks": asked["name"] if asked else "", "game_gets_widest": asked["widest"] if asked else 0,
           "main_monitor": primary["name"] if primary else "", "main_widest": primary["widest"] if primary else 0, "affected": affected}
    if len(attached) < 2 or primary is None:
        out["verdict"] = "single"
    elif mod and valid and devs[idx]["widest"] >= primary["widest"]:
        out["verdict"] = "ok"
    elif mod and valid:
        out["verdict"] = "smaller_monitor_chosen"
    elif mod:
        out["verdict"] = "stale_setting"
    elif affected:
        out["verdict"] = "needs_mod"
    else:
        out["verdict"] = "ok"
    return out


def ensure(client_dir: str, devs: list | None = None) -> list:
    """Run before the game starts. Returns lines for the log. Writes at most one small file, only to repair a missing,
    unreadable or stale mod setting, and only when its content would change."""
    notes = []
    try:
        devs = devices() if devs is None else devs
        a = analyse(client_dir, devs)
        v = a["verdict"]
        if v == "stale_setting":
            primary = next(d for d in devs if d["attached"] and d["primary"])
            text = str(primary["index"])
            path = os.path.join(client_dir, PREFERRED_FILE)
            if a["preferred_text"] != text:
                with open(path, "w", encoding="ascii", newline="") as f:
                    f.write(text)
                notes.append("Several monitors: %s did not name an attached display, so it now names your main display "
                             "(%s, %dx%d), and the game will list that monitor's resolutions." % (
                                 PREFERRED_FILE, primary["name"], primary["width"], primary["height"]))
        elif v == "smaller_monitor_chosen":
            d = devs[a["preferred_index"]]
            notes.append("%s selects %s (%dx%d, widest %d), a smaller monitor than your main display (%s, widest %d). "
                         "The game lists only that monitor's resolutions; change the number in the file if that is not what you want."
                         % (PREFERRED_FILE, d["name"], d["width"], d["height"], d["widest"], a["main_monitor"], a["main_widest"]))
        elif v == "needs_mod":
            notes.append("Several monitors: without VanillaMultiMonitorFix the game lists the resolutions of %s, not of your main "
                         "display (%s, widest %d). Install VanillaMultiMonitorFix on the Mods page to get the main display's list."
                         % (a["game_asks"], a["main_monitor"], a["main_widest"]))
    except Exception as e:                                                # noqa: BLE001
        notes.append("Display check skipped: %s" % type(e).__name__)
    return notes
