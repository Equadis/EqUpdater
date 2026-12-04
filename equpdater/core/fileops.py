"""The one way Addons, Mods and MPQ change a file in the game folder, and the one place that says why it failed.

Before this module a failed write was labelled "Blocked by antivirus" whenever Windows answered error 2, 13 or 22:
a missing path, a read-only file, a DLL held open by a running WoW.exe and a folder that needs administrator rights
all looked the same. The real causes differ, and so does the fix:

==============  =====================================================  ==============================================
cause           what it looks like                                     what helps
==============  =====================================================  ==============================================
``locked``      WinError 32/33: another program has the file open      close the game (mods are DLLs it loads)
``read_only``   the file has the read-only attribute                   tried automatically, then: clear the flag
``needs_admin`` access denied and the folder is not writable by us     restart EqUpdater as administrator (UAC)
``protected``   access denied in a writable folder, Windows' Controlled  allow EqUpdater, or move the game folder
                Folder Access is on
``permissions`` access denied on one file in a writable folder          fix the file's permissions
``in_use``      access denied, but a probe shows another program     close the game (a loaded DLL cannot be replaced)
                has the file open (Windows error 32)
``antivirus``   a file we just wrote is gone AND Defender recorded a      add a Defender exclusion (Settings)
                detection for it (the only confirmed block)
``vanished``    a file we just wrote is gone and nothing says why       retry; the cause is NOT assumed to be antivirus
``missing``     the folder or file is not there                        check the game folder in Settings
``too_long``    WinError 206                                           move the game folder closer to the drive root
``no_space``    the disk is full                                       free some space
==============  =====================================================  ==============================================

``replace``, ``remove``, ``copy_file`` and ``rmtree`` are the operations every tab uses. Each tries once, clears a
read-only flag and waits briefly for a transient lock (an on-access scanner) before it gives up, and then raises a
``FileOpError`` (an ``OSError`` with the same errno, so existing handlers keep working) that carries the cause.
Nothing here elevates by itself: ``relaunch_elevated`` is only called when the user says yes.
"""

from __future__ import annotations

import errno
import os
import shutil
import stat
import sys
import time

from .. import platforms
from ..i18n import N_, tr

LOCKED, READ_ONLY, NEEDS_ADMIN, PROTECTED, PERMISSIONS = "locked", "read_only", "needs_admin", "protected", "permissions"
ANTIVIRUS, MISSING, TOO_LONG, NO_SPACE, OTHER = "antivirus", "missing", "too_long", "no_space", "other"
VANISHED = "vanished"
_CAUSES = frozenset((LOCKED, READ_ONLY, NEEDS_ADMIN, PROTECTED, PERMISSIONS, ANTIVIRUS, MISSING, TOO_LONG, NO_SPACE, OTHER, VANISHED))

#: attribution to antivirus is only honest for a file we wrote a moment ago that is now gone
JUST_WRITTEN_SUFFIXES = (".equpdater-new", ".part")

_RETRIES = 4
_WAIT = 0.35                                    # seconds between tries on a lock

MESSAGES = {
    LOCKED: N_("{name} is in use by another program. If the game is running, close it and try again."),
    READ_ONLY: N_("{name} is read-only and could not be changed. Clear the read-only flag in its Properties and try again."),
    NEEDS_ADMIN: N_("Windows does not let EqUpdater change files in this folder without administrator rights. "
                    "Restart EqUpdater as administrator, or move the game to a folder you own."),
    PROTECTED: N_("Windows (Controlled Folder Access) blocked the change to {name}. Allow EqUpdater in Windows Security, "
                  "or move the game to a folder it does not protect."),
    PERMISSIONS: N_("EqUpdater does not have permission to change {name}. Check the file's permissions."),
    ANTIVIRUS: N_("Windows Defender recorded a detection for {name} and removed it. Add the game folder to your "
                  "Defender exclusions (Settings), then retry."),
    VANISHED: N_("{name} disappeared right after it was written, and the cause is not known. Retry; if it keeps happening, "
                 "security software or another program may be removing it."),
    MISSING: N_("{name} or its folder was not found. Check the game folder in Settings."),
    TOO_LONG: N_("The path to {name} is too long for Windows. Move the game folder closer to the drive root."),
    NO_SPACE: N_("There is not enough disk space to write {name}."),
}


class FileOpError(OSError):
    """An OSError that knows why. ``cause`` is one of the constants above, ``path`` what was being changed."""

    def __init__(self, cause: str, path: str, original: BaseException):
        super().__init__(getattr(original, "errno", None), str(original))
        self.winerror = getattr(original, "winerror", None)
        self.cause = cause
        self.path = path
        self.original = original
        self.__cause__ = original

    def __str__(self):
        return describe_cause(self.cause, self.path, self.original)

    def details(self) -> dict:
        """Everything a support report needs, without the player's name: the cause, the numbers Windows gave, and the
        probes that decided it."""
        return {"cause": self.cause, "file": os.path.basename(self.path or ""), "folder": os.path.dirname(self.path or ""),
                "errno": self.errno, "winerror": self.winerror, "exception": type(self.original).__name__,
                "elevated": is_elevated(), **getattr(self, "probes", {})}


class FilePermissionError(FileOpError, PermissionError):
    """A FileOpError that is also a PermissionError, so a handler written for either keeps working."""


class FileMissingError(FileOpError, FileNotFoundError):
    """A FileOpError that is also a FileNotFoundError."""


def _wrap(cause: str, path: str, original: BaseException) -> FileOpError:
    cls = (FilePermissionError if isinstance(original, PermissionError)
           else FileMissingError if isinstance(original, FileNotFoundError) else FileOpError)
    return cls(cause, path, original)


def is_fileop_error(e) -> bool:
    """A FileOpError, recognised by what it carries (it survives a module reload, which makes a second class of the same name)."""
    return isinstance(e, FileOpError) or (isinstance(e, OSError) and getattr(e, "cause", None) in _CAUSES and hasattr(e, "path"))


def is_elevated() -> bool:
    """Is this process running with administrator rights? Always False off Windows."""
    if not platforms.WINDOWS:
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:                                                     # noqa: BLE001
        return False


def _winerror(e) -> int:
    return int(getattr(e, "winerror", 0) or 0)


def _under_program_files(path: str) -> bool:
    p = os.path.normcase(os.path.abspath(path))
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "SystemRoot"):
        root = os.environ.get(var)
        if root and p.startswith(os.path.normcase(os.path.abspath(root)) + os.sep):
            return True
    return False


def _folder_writable(folder: str) -> bool:
    """Can this process create a file in the folder? (Asked by trying, which is the only honest answer on Windows.
    One attempt: ``tempfile.mkstemp`` retries a refusal thousands of times on Windows, taking minutes.)"""
    probe = os.path.join(folder, ".equ-probe-%d-%d" % (os.getpid(), int(time.time() * 1000) % 100000))
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        return False
    try:
        os.close(fd)
        os.remove(probe)
    except OSError:
        pass
    return True


def in_use_error(path: str) -> int:
    """Windows' own answer to "could I open this file for writing and deleting, sharing it with everyone?": 0 for yes,
    32 (ERROR_SHARING_VIOLATION) when another program has it open or loaded (a DLL the game started with), 5 (access
    denied) for permissions and the read-only flag. A file that is not there, and every non-Windows system, give 0.
    This is what tells "the game is using this DLL" apart from "you are not allowed", which Python reports alike."""
    if not platforms.WINDOWS or not path or not os.path.isfile(path):
        return 0
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                  wintypes.DWORD, wintypes.HANDLE]
        handle = k.CreateFileW(path, 0x40000000 | 0x00010000, 7, None, 3, 0x80, None)   # GENERIC_WRITE|DELETE, share all, OPEN_EXISTING
        if handle == wintypes.HANDLE(-1).value:
            return int(ctypes.get_last_error())
        k.CloseHandle(handle)
    except Exception:                                                     # noqa: BLE001
        return 0
    return 0


def _default_defender_evidence(path: str, window_s: int = 900) -> bool | None:
    """Did Windows Defender record a detection naming this file in the last 15 minutes? True / False, or None when it
    cannot be asked (not Windows, Defender not in use, PowerShell blocked). Read-only: ``Get-MpThreatDetection``."""
    if not platforms.WINDOWS:
        return None
    script = ("$since=(Get-Date).AddSeconds(-%d); $p=$env:EQU_PROBE_PATH; $hit=$false; "
              "foreach($d in @(Get-MpThreatDetection -ErrorAction Stop)){ if($d.InitialDetectionTime -ge $since -and "
              "(@($d.Resources) | Where-Object { $_ -like ('*'+[IO.Path]::GetFileName($p)+'*') })){ $hit=$true } }; "
              "if($hit){'yes'}else{'no'}") % window_s
    try:
        import subprocess
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                           text=True, timeout=20, env={**os.environ, "EQU_PROBE_PATH": path},
                           creationflags=0x08000000)
    except Exception:                                                     # noqa: BLE001
        return None
    out = (r.stdout or "").strip().lower()
    return True if out == "yes" else False if out == "no" else None


#: Replaceable in tests. Returns True (Defender recorded a detection), False (it did not) or None (cannot tell).
defender_evidence = _default_defender_evidence

#: The last few failures with every number that decided them: written to the session log, kept for the support ZIP.
RECENT_FAILURES: list = []


def remember(err: "FileOpError") -> None:
    RECENT_FAILURES.append({"at": time.strftime("%Y-%m-%d %H:%M:%S"), **err.details()})
    del RECENT_FAILURES[:-25]
    try:
        from .logsink import log
        d = RECENT_FAILURES[-1]
        log("    file operation failed: %s (%s) on %s, errno %s, winerror %s, %s%s" % (
            d["cause"], d["exception"], d["file"] or "?", d["errno"], d["winerror"],
            "elevated" if d["elevated"] else "not elevated", ", in-use probe %s" % d["in_use_probe"] if d.get("in_use_probe") else ""), "dim")
    except Exception:                                                     # noqa: BLE001
        pass


def controlled_folder_access_on() -> bool:
    """Is Windows' Controlled Folder Access switched on? (A registry read; False when it cannot be read.)"""
    if not platforms.WINDOWS:
        return False
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows Defender\Windows Defender "
                             r"Exploit Guard\Controlled Folder Access")
        value, _ = winreg.QueryValueEx(key, "EnableControlledFolderAccess")
        return int(value) in (1, 3)                                       # 1 = block, 3 = block disk sectors only
    except Exception:                                                     # noqa: BLE001
        return False


def classify(e: BaseException, path: str = "") -> str:
    """The cause of a failed file operation. Asks the file system (read-only flag, folder writable, Controlled
    Folder Access) only when the error alone is not enough."""
    if is_fileop_error(e):
        return e.cause
    code, win = getattr(e, "errno", None), _winerror(e)
    if code == errno.ENOSPC or win == 112:
        return NO_SPACE
    if win == 206:
        return TOO_LONG
    if win in (32, 33):                                                   # sharing / lock violation
        return LOCKED
    if win == 225:                                                        # ERROR_VIRUS_INFECTED: Windows says so itself
        return ANTIVIRUS
    if code == errno.EINVAL and platforms.WINDOWS and defender_evidence(path) is True:
        return ANTIVIRUS                      # how Python reports a quarantined file; blamed only with Defender's record
    if win == 3 or (code == errno.ENOENT and path and not os.path.isdir(os.path.dirname(path) or ".")):
        return MISSING
    if code == errno.ENOENT or win == 2:
        if not path.endswith(JUST_WRITTEN_SUFFIXES):
            return MISSING
        return ANTIVIRUS if defender_evidence(path) is True else VANISHED      # confirmed only with evidence
    if code in (errno.EACCES, errno.EPERM, errno.EROFS) or win == 5:
        try:
            if path and os.path.exists(path) and not os.access(path, os.W_OK):
                return READ_ONLY
        except OSError:
            pass
        if in_use_error(path) == 32:                                      # opened or loaded by another program: the game
            return LOCKED
        folder = os.path.dirname(os.path.abspath(path)) if path else ""
        if folder and os.path.isdir(folder):
            if not _folder_writable(folder):
                return NEEDS_ADMIN if not is_elevated() else PERMISSIONS
            if controlled_folder_access_on():
                return PROTECTED
        return NEEDS_ADMIN if (path and _under_program_files(path) and not is_elevated()) else PERMISSIONS
    return OTHER


def describe_cause(cause: str, path: str = "", original: BaseException | None = None) -> str:
    name = os.path.basename(path) if path else tr("The file")
    template = MESSAGES.get(cause)
    if template is None:
        return str(original) if original is not None else tr("The file could not be changed.")
    return tr(template, name=name)


def describe(e: BaseException, path: str = "") -> str:
    """A sentence naming the actual cause of a failed file operation (the original text when it is not a file
    problem)."""
    if not isinstance(e, OSError):
        return str(e)
    if is_fileop_error(e):
        return str(e)
    cause = classify(e, path or getattr(e, "path", "") or getattr(e, "filename", "") or "")
    return describe_cause(cause, path or getattr(e, "filename", "") or "", e)


def needs_elevation(e: BaseException) -> bool:
    """True when running EqUpdater as administrator is what would fix this failure."""
    return is_fileop_error(e) and e.cause == NEEDS_ADMIN


def clear_readonly(path: str) -> bool:
    """Remove the read-only attribute from a file; True when it had one."""
    try:
        mode = os.stat(path).st_mode
        if not mode & stat.S_IWRITE:
            os.chmod(path, mode | stat.S_IWRITE)
            return True
    except OSError:
        pass
    return False


def _run(fn, path: str, *, sleep=time.sleep):
    """``fn()``, with the two recoveries that cost nothing: a read-only flag is cleared, and a lock that is not the
    game's own gets a few short waits. A failure that remains is raised as a ``FileOpError``."""
    last = None
    for attempt in range(_RETRIES):
        try:
            return fn()
        except FileOpError:
            raise
        except OSError as e:
            last = e
            win, code = _winerror(e), getattr(e, "errno", None)
            if code in (errno.EACCES, errno.EPERM) and win != 32 and win != 33 and path and clear_readonly(path):
                continue                                                  # flag cleared: try again at once
            if win in (32, 33) and attempt < _RETRIES - 1:
                sleep(_WAIT)                                              # a scanner often lets go within a second
                continue
            break
    cause = classify(last, path)
    err = _wrap(cause, path, last)
    err.probes = {"in_use_probe": in_use_error(path) if cause in (LOCKED, PERMISSIONS, READ_ONLY) else 0}
    remember(err)
    raise err


def replace(src: str, dst: str, *, sleep=time.sleep) -> None:
    """Move ``src`` over ``dst`` (``os.replace``) with the recoveries and the accurate error."""
    _run(lambda: os.replace(src, dst), dst, sleep=sleep)


def remove(path: str, *, sleep=time.sleep) -> None:
    """Delete a file; a file already gone is not an error."""
    def go():
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    _run(go, path, sleep=sleep)


def copy_file(src: str, dst: str, *, sleep=time.sleep) -> None:
    """``shutil.copy2`` with the recoveries and the accurate error."""
    _run(lambda: shutil.copy2(src, dst), dst, sleep=sleep)


def rmtree(path: str, *, sleep=time.sleep) -> None:
    """Remove a folder tree, read-only files included; a folder already gone is not an error."""
    def onexc(func, p, exc):
        exc = exc if isinstance(exc, BaseException) else (exc[1] if exc else None)
        if isinstance(exc, FileNotFoundError):
            return
        if clear_readonly(p):
            func(p)
            return
        raise exc
    def go():
        if not os.path.exists(path):
            return
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=onexc)
        else:
            shutil.rmtree(path, onerror=lambda f, p, ei: onexc(f, p, ei[1]))
    _run(go, path, sleep=sleep)


def relaunch_elevated(shell_execute=None) -> bool:
    """Start this program again with administrator rights (the standard Windows UAC prompt). The caller quits the
    current instance when this returns True. Returns False when the user declines or this is not Windows."""
    if not platforms.WINDOWS:
        return False
    if shell_execute is None:
        import ctypes

        def shell_execute(file, params):
            return ctypes.windll.shell32.ShellExecuteW(None, "runas", file, params, None, 1)
    if getattr(sys, "frozen", False):
        file, params = sys.executable, " ".join(f'"{a}"' for a in sys.argv[1:])
    else:
        file, params = sys.executable, " ".join(f'"{a}"' for a in sys.argv)
    return int(shell_execute(file, params)) > 32


def offer_elevation(host, e) -> bool:
    """Ask the host (when it can) to offer the administrator restart for this failure; the legacy Tk window has no
    such dialog and simply keeps the accurate message."""
    offer = getattr(host, "_offer_elevation", None)
    return bool(offer(e)) if offer and needs_elevation(e) else False
