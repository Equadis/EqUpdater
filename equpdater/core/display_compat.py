"""Display compatibility: the game offers the resolutions of the right monitor, without the player installing or configuring
anything. Qt-free, never raises, runs before every launch.

How the WoW 1.12 client picks the resolutions it offers: it asks Windows for display device number 0 (``EnumDisplayDevices``)
and lists that one monitor's modes. With several monitors that device is whichever Windows numbers first, not the main one, so
a 3440x1440 main monitor beside a 1920x1080 numbered first gets nothing above 1920x1080. It is independent of DXVK (see
docs/v3/ULTRAWIDE.md). The fix is a hook on that one call: VanillaMultiMonitorFix (Mates1500, MIT, bundled unchanged in
``equpdater/data/displaycompat`` with its licence) answers it with the device whose number is in
``VMMFix_preferred_monitor.txt``.

What EqUpdater adds, so that nobody has to install a mod, find a number or run a detection tool:

* **A persistent identity for the monitor.** The number is how Windows counts displays today and changes when a monitor is
  plugged in, a dock reconnects or a driver updates, so a number that was right becomes the wrong monitor while staying
  valid. EqUpdater therefore keeps the monitor's own hardware id (``MONITOR\\GSM5B7A``, with a count for two identical
  models), finds it in the current numbering before every launch, and rewrites the file when the numbering moved.
* **The main display by default.** No choice is stored unless the player makes one (Settings > Game monitor). An existing
  hand-set number that names a secondary monitor is kept once, as that choice.
* **The component is managed, not a mod.** It is copied into the game folder and registered in ``dlls.txt`` only when it is
  needed (several monitors and the chosen one is not the one Windows numbers first); an installation the player or the
  OctoLauncher already made is recognised and kept; a different build of the same DLL is never overwritten.
* **A disconnected monitor** falls back to the main display for that launch without forgetting the choice; the choice is used
  again when the monitor returns.
* **Launch methods.** The hook is loaded by VanillaFixes (it reads ``dlls.txt``). A launch that starts WoW.exe directly cannot
  load it; the log says so. Linux/Wine runners are not handled.

Single monitor: nothing is read into a decision and nothing is written. Several graphics cards: ``EnumDisplayDevices``
numbers every card's outputs in one list, so the same rule applies. Repeated launches change nothing once everything is right
(files are written only when their content would differ).
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
from ctypes import wintypes

from .. import branding, gamepaths, platforms
from . import displays, fileops

MOD_DLL = "VanillaMultiMonitorFix.dll"
PREFERRED_FILE = "VMMFix_preferred_monitor.txt"
ATTACHED, PRIMARY = 0x1, 0x4

#: SHA-256 of builds of the DLL that are the upstream release (so the bundled one may replace them). The bundled one is 0.2.
KNOWN_HASHES = frozenset({"7fa033e744c4b8794a4c97a45d563a8870264244bfa1e478a1c0f85e0c6e3371"})


def component_path() -> str:
    return os.path.join(branding.resource_dir(), "equpdater", "data", "displaycompat", MOD_DLL)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def _known() -> frozenset:
    """The bundled DLL's own digest is always a known build."""
    try:
        return KNOWN_HASHES | {_sha256(component_path())}
    except OSError:
        return KNOWN_HASHES


# ── the monitors ────────────────────────────────────────────────────────────────────────────

def _edid_serial(device_id: str) -> str:
    r"""The monitor's own serial number from its EDID (the ASCII serial descriptor, else the 32-bit one), or "".
    ``device_id`` is the child monitor's DeviceID, ``MONITOR\GSM5B7A\{class guid}\0004``; Windows keeps the EDID under
    Enum\DISPLAY\<model>\<instance>\Device Parameters, for the instance whose "Driver" value is ``{class guid}\0004``."""
    try:
        import winreg
        parts = device_id.split("\\")
        model, driver = parts[1], "\\".join(parts[2:]).lower()
        base = "SYSTEM\\CurrentControlSet\\Enum\\DISPLAY\\" + model
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                inst = winreg.EnumKey(k, i)
                with winreg.OpenKey(k, inst) as ik:
                    try:
                        if str(winreg.QueryValueEx(ik, "Driver")[0]).lower() != driver:
                            continue
                    except OSError:
                        continue
                    with winreg.OpenKey(ik, "Device Parameters") as pk:
                        edid = bytes(winreg.QueryValueEx(pk, "EDID")[0])
                    return _serial_from_edid(edid)
    except Exception:                                                     # noqa: BLE001 - a missing serial is only a weaker key
        pass
    return ""


def _serial_from_edid(edid: bytes) -> str:
    if len(edid) < 128:
        return ""
    for off in (54, 72, 90, 108):                                         # the four descriptors; tag 0xFF = serial number text
        blk = edid[off:off + 18]
        if blk[:3] == b"\x00\x00\x00" and blk[3] == 0xFF:
            txt = blk[5:18].split(b"\n")[0].decode("ascii", "replace").strip(chr(0) + " ")
            if txt:
                return txt
    num = int.from_bytes(edid[12:16], "little")
    return "%08X" % num if num else ""


#: Each monitor's widest mode, by (adapter entry, adapter, monitor): listing every mode took most of PLAY's own time, and
#: the list only changes with what is plugged in, which these name.
_widest: dict = {}


def devices() -> list:
    """Display devices in EnumDisplayDevices order (the numbering the game and the hook use), attached or not:
    {"index", "name", "gpu", "attached", "primary", "width", "height", "widest", "hw", "label"}. [] off Windows."""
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
                   "primary": bool(dev.StateFlags & PRIMARY), "width": 0, "height": 0, "widest": 0, "hw": "", "label": "", "serial": ""}
            if row["attached"]:
                mon = displays._DISPLAY_DEVICEW()
                mon.cb = ctypes.sizeof(mon)
                if user32.EnumDisplayDevicesW(dev.DeviceName, 0, ctypes.byref(mon), 0):
                    parts = mon.DeviceID.split("\\")
                    row["hw"] = parts[1] if len(parts) > 1 else mon.DeviceID          # e.g. GSM5B7A: the monitor's own PnP id
                    row["label"] = mon.DeviceString
                    row["serial"] = _edid_serial(mon.DeviceID)
                cur = displays._DEVMODEW()
                cur.dmSize = ctypes.sizeof(cur)
                if user32.EnumDisplaySettingsW(dev.DeviceName, 0xFFFFFFFF, ctypes.byref(cur)):
                    row["width"], row["height"] = int(cur.dmPelsWidth), int(cur.dmPelsHeight)
                key = (dev.DeviceName, dev.DeviceString, row["hw"], row["serial"])
                if key not in _widest:
                    m = displays._DEVMODEW()
                    m.dmSize = ctypes.sizeof(m)
                    j = widest = 0
                    while j < displays.LIMIT and user32.EnumDisplaySettingsW(dev.DeviceName, j, ctypes.byref(m)):
                        j += 1
                        widest = max(widest, int(m.dmPelsWidth))
                    _widest[key] = widest
                row["widest"] = _widest[key]
            out.append(row)
            i += 1
    except Exception:                                                     # noqa: BLE001 - never stops a launch
        return out
    return out


def keys(devs: list) -> dict:
    """{device index: persistent key} for the attached monitors. A model that is connected once is its hardware id
    (``GSM5B7A``). Two or more of one model are told apart by each one's own EDID serial number (``GSM5B7A~<serial>``), which
    does not depend on Windows' numbering, the port or the order; only when a serial is missing or repeated is the order used
    (``GSM5B7A#2``), the best that can be done then."""
    attached = [d for d in devs if d["attached"]]
    base = {d["index"]: (d.get("hw") or "DEVICE" + str(d["index"])) for d in attached}
    out, seen = {}, {}
    for d in attached:
        b = base[d["index"]]
        same = [x for x in attached if base[x["index"]] == b]
        serials = [x.get("serial") or "" for x in same]
        if len(same) == 1:
            out[d["index"]] = b
        elif all(serials) and len(set(serials)) == len(serials):
            out[d["index"]] = "%s~%s" % (b, d["serial"])
        else:
            n = seen[b] = seen.get(b, 0) + 1
            out[d["index"]] = b if n == 1 else "%s#%d" % (b, n)
    return out


def _legacy_keys(devs: list) -> dict:
    """Keys as first written (hardware id, ``#n`` by order): a choice stored that way still finds its monitor."""
    seen, out = {}, {}
    for d in devs:
        if d["attached"]:
            b = d.get("hw") or "DEVICE" + str(d["index"])
            n = seen[b] = seen.get(b, 0) + 1
            out[d["index"]] = b if n == 1 else "%s#%d" % (b, n)
    return out


def describe(d: dict) -> str:
    return "%s %dx%d%s" % (d.get("label") or d["name"], d["width"], d["height"], " (main)" if d["primary"] else "")


def options(devs: list | None = None) -> list:
    """The choices for Settings: [{"id": "", "label": "Main display (automatic)"}, {"id": key, "label": "<monitor> WxH"} ...]."""
    devs = devices() if devs is None else devs
    k = keys(devs)
    return [{"id": "", "label": "Main display (automatic)"}] + [
        {"id": k[d["index"]], "label": describe(d)} for d in devs if d["attached"]]


def resolve(devs: list, pref: str):
    """(the device the game should list, whether the stored choice is missing right now). The stored key is looked up in the
    current numbering; a monitor that is not connected gives the main display for now."""
    attached = [d for d in devs if d["attached"]]
    if not attached:
        return None, False
    k = keys(devs)
    if pref:
        for d in attached:
            if k[d["index"]] == pref:
                return d, False
        legacy = _legacy_keys(devs)
        for d in attached:                                                # a choice stored before serial numbers were read
            if legacy[d["index"]] == pref:
                return d, False
        for d in attached:                                                # a choice stored before serial numbers were read
            if _legacy_keys(devs)[d["index"]] == pref:
                return d, False
    main = next((d for d in attached if d["primary"]), attached[0])
    return main, bool(pref)


# ── the component and its setting file ─────────────────────────────────────────────────────

def _dlls_listed(client_dir: str) -> bool:
    try:
        with open(gamepaths.game_path(client_dir, "dlls.txt"), encoding="utf-8", errors="replace") as f:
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


def install_component(client_dir: str) -> list:
    """Make sure the hook DLL is in the game folder and loaded by VanillaFixes. Returns log lines. A build of the DLL that is
    not a known upstream release is the player's own and is never overwritten."""
    notes = []
    src, dest = component_path(), os.path.join(client_dir, MOD_DLL)
    if not os.path.isfile(src):
        return ["The display compatibility component is missing from this installation."]
    want = _sha256(src)
    have = _sha256(dest) if os.path.isfile(dest) else None
    if have is None or (have != want and have in _known()):
        tmp = dest + ".equpdater-new"
        shutil.copyfile(src, tmp)
        fileops.replace(tmp, dest)
        notes.append("Display compatibility component %s in the game folder." % ("installed" if have is None else "updated"))
        lic_src = os.path.join(os.path.dirname(src), "LICENSE-VanillaMultiMonitorFix.txt")          # MIT: the notice travels with the copy
        lic_dest = os.path.join(client_dir, "VanillaMultiMonitorFix-LICENSE.txt")
        if os.path.isfile(lic_src) and not os.path.exists(lic_dest):
            shutil.copyfile(lic_src, lic_dest)
    from . import mods
    if mods.ensure_dll(client_dir, MOD_DLL):
        notes.append("Display compatibility component registered in dlls.txt.")
    return notes


def analyse(client_dir: str, devs: list | None = None, pref: str = "") -> dict:
    """What the game will be offered and why; no changes."""
    devs = devices() if devs is None else devs
    attached = [d for d in devs if d["attached"]]
    target, missing = resolve(devs, pref)
    mod_file = os.path.isfile(os.path.join(client_dir, MOD_DLL)) if client_dir else False
    mod = mod_file and _dlls_listed(client_dir)
    raw, idx = read_preferred(client_dir) if client_dir else (None, None)
    first = attached[0] if attached else None
    needs_hook = bool(len(attached) >= 2 and target is not None and first is not None and target is not first)
    asked = None
    if mod and idx is not None and 0 <= idx < len(devs) and devs[idx]["attached"]:
        asked = devs[idx]
    elif not mod:
        asked = first
    out = {"monitors": len(attached), "mod_installed": mod, "preferred_text": raw, "preferred_index": idx,
           "target": target["name"] if target else "", "target_index": target["index"] if target else None,
           "target_widest": target["widest"] if target else 0, "choice_missing": missing, "needs_hook": needs_hook,
           "game_asks": asked["name"] if asked else "", "game_gets_widest": asked["widest"] if asked else 0}
    if len(attached) < 2:
        out["verdict"] = "single"
    elif not needs_hook and not mod:
        out["verdict"] = "ok"
    elif mod and target is not None and asked is target:
        out["verdict"] = "ok"
    elif mod:
        out["verdict"] = "wrong_monitor"
    else:
        out["verdict"] = "needs_component"
    return out


def ensure(client_dir: str, settings=None, devs: list | None = None, loader: bool = True) -> list:
    """Run before the game starts. Returns lines for the log. ``loader`` is False when the game will be started without
    VanillaFixes (then the hook cannot be loaded). At most: copy the bundled component, register it in dlls.txt, rewrite
    ``VMMFix_preferred_monitor.txt`` (only when its content would change)."""
    notes = []
    try:
        get = (lambda k, d=None: settings.get(k, d)) if settings is not None else (lambda k, d=None: d)
        put = (lambda k, v: settings.set(k, v)) if settings is not None else (lambda k, v: None)
        if not get("display_compat", True):
            return notes                                                     # the player turned it off: leave everything
        devs = devices() if devs is None else devs
        attached = [d for d in devs if d["attached"]]
        if len(attached) < 2:
            return notes
        k = keys(devs)
        pref = get("game_monitor", "") or ""
        # An existing hand-set number that names a secondary monitor is the player's choice: keep it, once, as that choice.
        if not pref and not get("game_monitor_adopted", False):
            put("game_monitor_adopted", True)
            raw, idx = read_preferred(client_dir)
            if idx is not None and 0 <= idx < len(devs) and devs[idx]["attached"] and not devs[idx]["primary"] \
                    and os.path.isfile(os.path.join(client_dir, MOD_DLL)):
                pref = k[idx]
                put("game_monitor", pref)
                notes.append("Kept your choice of %s as the game's monitor (change it in Settings > Game monitor)." % describe(devs[idx]))
        a = analyse(client_dir, devs, pref)
        target = next(d for d in attached if d["index"] == a["target_index"])
        if a["choice_missing"]:
            notes.append("The monitor chosen for the game is not connected; the main display is used until it returns.")
        if not a["needs_hook"] and not a["mod_installed"]:
            return notes                                                     # the game's own first question already gets the right monitor
        if not loader:
            notes.append("This launch method starts WoW.exe without VanillaFixes, which cannot load the display fix: the game will "
                         "list %s. Start the game through VanillaFixes to get %s's resolutions." % (
                             attached[0]["label"] or attached[0]["name"], target["label"] or target["name"]))
            return notes
        notes += install_component(client_dir)
        text = str(target["index"])
        raw, _ = read_preferred(client_dir)
        if raw != text:
            with open(os.path.join(client_dir, PREFERRED_FILE), "w", encoding="ascii", newline="") as f:
                f.write(text)
            notes.append("The game will list the resolutions of %s (display %d)." % (describe(target), target["index"]))
    except Exception as e:                                                # noqa: BLE001
        notes.append("Display check skipped: %s" % type(e).__name__)
    return notes
