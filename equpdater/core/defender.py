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
* Three outcomes, never mixed up: **confirmed** (Defender's list has the folder, read back by the elevated script, or,
  when its answer file cannot be read, by Defender's own event log), **failed** (the script ran and said why not) and
  **unconfirmed** (the prompt was accepted but no answer could be retrieved and the log does not show the folder: we do
  not know, and we say exactly that). A zero exit code alone proves nothing and is never reported as success.
* The answer file lives in a plain per-user folder (inherited permissions). ``tempfile.mkdtemp`` (Python 3.12) gives a folder
  whose access list names only SYSTEM, Administrators and OWNER RIGHTS, and a filtered or different administrator token
  could not always write into it: the elevated command then finished with exit code 0 and left no answer.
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
    return str(p).replace("\\", "/").rstrip("/").lower()


def _covers(excluded: str, path: str) -> bool:
    e, p = _norm(excluded), _norm(path)
    return p == e or p.startswith(e + "/")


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
try { Set-Content -LiteralPath ($args[1] + '.started') -Value 'started' -Encoding ASCII } catch { }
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
    waited = k.WaitForSingleObject(info.hProcess, int(wait_s * 1000))
    code = wintypes.DWORD()
    k.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    k.CloseHandle(info.hProcess)
    return "timeout" if waited == 0x102 else int(code.value)             # WAIT_TIMEOUT: still running, not an exit code


def _work_dir() -> str:
    """A fresh per-user folder with ordinary inherited permissions (see the module note on mkdtemp)."""
    base = os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "EqUpdater", "av")
    os.makedirs(base, exist_ok=True)
    for old in os.listdir(base):                                          # leftovers of a crash: nothing in them matters
        d = os.path.join(base, old)
        try:
            if os.path.isdir(d) and time.time() - os.path.getmtime(d) > 86400:
                for n in os.listdir(d):
                    os.remove(os.path.join(d, n))
                os.rmdir(d)
        except OSError:
            pass
    work = os.path.join(base, "run-%d-%s" % (os.getpid(), os.urandom(4).hex()))
    os.makedirs(work)
    return work


def _read_answer(path: str):
    """The elevated script's answer, or None when it is missing or unreadable (the caller then asks Defender's own log)."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            got = json.load(f)
        return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


def apply(paths: list, run=_run_elevated, wait_s: float = 120.0, verify=state, settle_s: float = 6.0) -> dict:
    """Exclude these folders. {"ok", "cancelled", "unconfirmed", "present", "error", "detail"}. ``ok`` only when Defender itself
    says so: the elevated script's read-back, or (when its answer cannot be read) Defender's event log. ``error`` is one short
    sentence for the player, ``detail`` the facts for the log."""
    result = {"ok": False, "cancelled": False, "unconfirmed": False, "present": [], "error": "", "detail": ""}
    if not platforms.WINDOWS:
        result["error"] = "not Windows"
        return result
    work = _work_dir()
    plist, script, out = (os.path.join(work, n) for n in ("paths.txt", "apply.ps1", "result.json"))
    with open(plist, "w", encoding="utf-8") as f:
        f.write("\n".join(os.path.normpath(p) for p in paths))
    with open(script, "w", encoding="utf-8") as f:
        f.write(SCRIPT)
    try:
        code = run("powershell.exe", '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s" "%s" "%s"' % (script, plist, out), wait_s)
        if code is None:
            result["cancelled"] = True
            return result
        got = _read_answer(out)
        started = os.path.exists(out + ".started")
        facts = "exit code %s, script started=%s, answer file=%s" % (code, started, "read" if got is not None else "missing or unreadable")
        if got is not None:
            result.update(ok=bool(got.get("ok")), present=[str(p) for p in (got.get("present") or [])], error=str(got.get("error") or ""),
                          detail=facts)
            if not result["ok"] and not result["error"]:
                result["error"] = "Defender did not list the folder afterwards."
            return result
        # No answer. The exit code says nothing about the exclusion; ask Defender's own log instead (it can lag a moment).
        deadline = time.time() + settle_s
        seen = UNKNOWN
        while True:
            try:
                seen = verify(paths[0]) if len(paths) == 1 else UNKNOWN
            except Exception:                                             # noqa: BLE001
                seen = UNKNOWN
            if seen == PRESENT or time.time() >= deadline:
                break
            time.sleep(1.0)
        result["detail"] = facts + "; Defender event log says: %s" % seen
        if seen == PRESENT:
            result.update(ok=True, present=[os.path.normpath(p) for p in paths])
        else:
            result["unconfirmed"] = True
            result["error"] = ("Windows ran the command but did not report back." if started
                               else "Windows did not run the command.")
        return result
    finally:
        try:
            for n in os.listdir(work):
                os.remove(os.path.join(work, n))
            os.rmdir(work)
        except OSError:
            pass
