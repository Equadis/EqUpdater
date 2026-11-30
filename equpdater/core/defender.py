"""Windows Defender exclusions: applying one, and finding out whether it is really there. Qt-free.

What 2.x and the first 3.0 beta did: ask Windows to run ``Add-MpPreference`` elevated and treat "the elevated program
started" as "the folder is excluded". That proves only that the player pressed Yes on the Windows prompt. The command can
still fail (another antivirus owns protection, Tamper Protection, a policy), and nobody would know. Now:

* ``apply`` runs a small script elevated (the standard UAC prompt, nothing else), which adds the folders, reads the list
  back and writes the answer to a file; EqUpdater waits for it and reports what the script found. "Added" is said only
  when the folder is in Defender's own list afterwards.
* ``state`` answers "is this folder excluded right now?" without administrator rights, from Defender's own configuration
  log (event 5007 records each exclusion added or removed), so it can be asked at any time, after a restart of EqUpdater or
  of Windows. (Defender's list itself is readable only by an administrator.)
* Only the game folder is excluded, and every file EqUpdater writes while installing (downloads, unpacked archives, backups)
  lives inside it, so one narrow exclusion covers every write. Nothing broader, nothing silent, nothing disabled.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time

from .. import platforms

CREATE_NO_WINDOW = 0x08000000
PRESENT, REMOVED, UNKNOWN, NEVER = "present", "removed", "unknown", "never"


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p)).rstrip("\\/")


def _covers(excluded: str, path: str) -> bool:
    e, p = _norm(excluded), _norm(path)
    return p == e or p.startswith(e + os.sep)


def parse_events(messages: list, path: str) -> str:
    """The state of ``path`` from Defender's configuration events, newest first. An exclusion of the folder itself or of
    a parent folder counts. Pure: the caller supplies the event texts (``Message`` of event 5007)."""
    for text in messages:
        flat = re.sub(r"\s+", " ", text or "")
        parts = re.split(r"(Old value:|New value:)", flat)               # [prefix, "Old value:", old, "New value:", new]
        for marker, body in zip(parts[1::2], parts[2::2]):
            hit = re.search(r"Exclusions\\Paths\\(.+?) = 0x", body)
            if not hit or not _covers(hit.group(1), path):
                continue
            return PRESENT if marker == "New value:" else REMOVED         # a value only in "New" was added; only in "Old", removed
    return NEVER


def _events() -> list | None:
    """Newest-first texts of Defender's configuration events that mention an exclusion, or None when the log cannot be read."""
    if not platforms.WINDOWS:
        return None
    script = ("Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational'; Id=5007} -MaxEvents 4000 "
              "-ErrorAction Stop | Where-Object { $_.Message -match 'Exclusions' } | ForEach-Object { ($_.Message -replace '\\s+',' ') + [char]30 }")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                           text=True, timeout=60, creationflags=CREATE_NO_WINDOW)
    except Exception:                                                     # noqa: BLE001
        return None
    if r.returncode != 0:
        return None
    return [x for x in (r.stdout or "").split("\x1e") if x.strip()]


def state(path: str, events=_events) -> str:
    """present | removed | never | unknown, for this folder, without administrator rights."""
    if not platforms.WINDOWS:
        return UNKNOWN
    got = events()
    return UNKNOWN if got is None else parse_events(got, path)


# ── applying ────────────────────────────────────────────────────────────────────────────────

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$out = @{ ok = $false; present = @(); error = '' }
try {
  $paths = Get-Content -LiteralPath $args[0] -Encoding UTF8
  foreach ($p in $paths) { Add-MpPreference -ExclusionPath $p }
  $now = @((Get-MpPreference).ExclusionPath)
  $out.present = @($paths | Where-Object { $now -contains $_ })
  $out.ok = ($out.present.Count -eq @($paths).Count)
} catch { $out.error = $_.Exception.Message }
$out | ConvertTo-Json -Compress | Set-Content -LiteralPath $args[1] -Encoding UTF8
"""


def _run_elevated(file: str, params: str, wait_s: float = 120.0):
    """Run a program elevated (the standard Windows prompt) and wait for it. Returns its exit code, or None when the
    player declined the prompt or Windows refused."""
    import ctypes
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40                                                     # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb, info.lpFile, info.lpParameters, info.nShow = "runas", file, params, 0
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    if not shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        return None
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.WaitForSingleObject(info.hProcess, int(wait_s * 1000))
    code = wintypes.DWORD()
    k.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    k.CloseHandle(info.hProcess)
    return int(code.value)


def apply(paths: list, run=_run_elevated, wait_s: float = 120.0) -> dict:
    """Exclude these folders. {"ok": bool, "cancelled": bool, "present": [...], "error": str}. ``ok`` only when Defender's
    own list contained every folder after the command, as read back by the elevated script itself."""
    result = {"ok": False, "cancelled": False, "present": [], "error": ""}
    if not platforms.WINDOWS:
        result["error"] = "not Windows"
        return result
    work = tempfile.mkdtemp(prefix="equ-av-")
    plist, script, out = (os.path.join(work, n) for n in ("paths.txt", "apply.ps1", "result.json"))
    with open(plist, "w", encoding="utf-8") as f:
        f.write("\n".join(os.path.normpath(p) for p in paths))
    with open(script, "w", encoding="utf-8") as f:
        f.write(SCRIPT)
    code = run("powershell.exe", '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s" "%s" "%s"' % (script, plist, out), wait_s)
    if code is None:
        result["cancelled"] = True
        return result
    try:
        with open(out, encoding="utf-8-sig") as f:
            got = json.load(f)
        result.update(ok=bool(got.get("ok")), present=[str(p) for p in (got.get("present") or [])], error=str(got.get("error") or ""))
    except (OSError, ValueError):
        result["error"] = "the elevated command did not report back (exit code %s)" % code
    finally:
        try:
            for n in os.listdir(work):
                os.remove(os.path.join(work, n))
            os.rmdir(work)
        except OSError:
            pass
    return result
