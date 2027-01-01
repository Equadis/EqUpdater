"""What differs between Windows and Linux, in one place.

EqUpdater is one program on both. Everything it does -- the client sync,
mods, addons, texture packs, tweaks, the WoW.exe patch -- is the same code;
this module holds only what genuinely depends on the operating system:

- starting other programs (no console window on Windows; on Linux, without
  the frozen app's own library path leaking into them);
- opening a folder or a web page;
- the directory link the torrent sync writes through;
- where aria2c comes from;
- whether the game is running (Windows locks a running WoW.exe; Linux runs
  it under Wine and locks nothing, so the processes are asked instead);
- how PLAY starts a Windows game client (directly on Windows; through Wine,
  UMU or the player's own command on Linux);
- how EqUpdater restarts itself.

The game client is the Windows WoW.exe on every platform and is read,
patched and launched as that file; nothing here changes it.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field

WINDOWS = os.name == "nt"
LINUX = sys.platform.startswith("linux")

#: The client's executables, as the game names them on every platform.
GAME_EXE = "WoW.exe"
LOADER_EXE = "VanillaFixes.exe"


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


# ──────────────────────────────────────────────────────────────────────────────
#  Starting other programs
# ──────────────────────────────────────────────────────────────────────────────

def no_window_flags() -> int:
    """creationflags for a helper that must not flash a console (Windows)."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if WINDOWS else 0


def windowless_popen_kwargs(breakaway: bool = False) -> dict:
    """Popen keyword arguments that start a helper with NO window of any kind (Windows), now or later; {} elsewhere.

    ``CREATE_NO_WINDOW`` gives a console program a *hidden* console, which everything it starts inherits. Never combine it with
    ``DETACHED_PROCESS``: that flag means "no console at all", and then every console program the helper starts (``ping``, ``cmd``,
    ``powershell``) opens a console window of its own (that is how a ``ping -n 3 127.0.0.1`` window appeared after an uninstall).
    ``SW_HIDE`` covers a program that makes a window anyway. The helper gets its own process group, and with ``breakaway`` also leaves the
    caller's job where that is allowed, so it outlives the caller. Callers that use ``breakaway`` retry without it on error 5 (a job that forbids it)."""
    if not WINDOWS:
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = subprocess.SW_HIDE
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    if breakaway:
        flags |= getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
    return {"creationflags": flags, "startupinfo": si}


def spawn_windowless(argv, popen=None, **kw):
    """Start ``argv`` with no window (see windowless_popen_kwargs), outside the caller's job if allowed, retried inside it if not."""
    popen = popen or subprocess.Popen
    try:
        return popen(argv, **windowless_popen_kwargs(breakaway=True), **kw)
    except OSError as e:
        if getattr(e, "winerror", None) != 5:
            raise
        return popen(argv, **windowless_popen_kwargs(breakaway=False), **kw)


def own_env(var: str, value: str) -> None:
    """Set an environment variable for EqUpdater itself, remembering the
    player's own value so programs EqUpdater starts get theirs back (see
    child_env). The ``<VAR>_ORIG`` convention is PyInstaller's."""
    if var + "_ORIG" not in os.environ and var in os.environ:
        os.environ[var + "_ORIG"] = os.environ[var]
    os.environ[var] = value


#: How the desktop started EqUpdater: startup notification (X11), XDG
#: activation (Wayland) and the launched-desktop-file hints GLib and BAMF
#: set. They belong to EqUpdater's own launch, never to a program it starts.
LAUNCH_CONTEXT_VARS = ("DESKTOP_STARTUP_ID", "XDG_ACTIVATION_TOKEN",
                       "GIO_LAUNCHED_DESKTOP_FILE",
                       "GIO_LAUNCHED_DESKTOP_FILE_PID",
                       "BAMF_DESKTOP_FILE_HINT")
#: Set by the AppImage runtime for EqUpdater's AppImage; a program started
#: from it is not running from that AppImage.
APPIMAGE_RUNTIME_VARS = ("APPIMAGE", "APPDIR", "ARGV0", "OWD")


#: Linux: libraries a frozen build must take from the host, never bundle --
#: fontconfig and what it needs to read its configuration and fonts.
#: PyInstaller copies them from the build machine (Ubuntu 22.04 in CI:
#: fontconfig 2.13) because Tk/Xft links them, but the library then reads
#: the *player's* /etc/fonts, written for the player's own, newer
#: fontconfig: on Fedora that printed a wall of "invalid attribute
#: 'xsi:nil'" / "invalid constant used: system-ui" errors at every start.
#: Every Linux desktop has these, each matching its own configuration, so
#: build.py leaves them out (as AppImage's own exclusion list does) and the
#: packaged --self-test fails if one comes back.
HOST_FONT_STACK = ("libfontconfig.so.1", "libfreetype.so.6", "libexpat.so.1",
                   "libpng16.so.16", "libbrotlidec.so.1", "libbrotlicommon.so.1")


#: Libraries EqUpdater 3's AppImage must take from the player's system, by file
#: name. The player's own graphics driver, GIO modules (dconf, gvfs) and GTK
#: load into the same process and are built against the system's versions, which
#: are newer than the build machine's (Ubuntu 22.04):
#:   * the compiler runtime: an old bundled libstdc++ stops the graphics driver
#:     from loading, and Qt aborts before drawing its window;
#:   * GLib: an old bundled one makes dconf and gvfs fail with "undefined symbol".
#: Newer system copies are backwards compatible with what was built on 22.04.
#: libgthread stays bundled: it is a stub, and openSUSE packages it apart from GLib.
HOST_SYSTEM_STACK = ("libstdc++.so.6", "libgcc_s.so.1",
                     "libglib-2.0.so.0", "libgobject-2.0.so.0", "libgio-2.0.so.0", "libgmodule-2.0.so.0",
                     "libX11.so.6", "libX11-xcb.so.1", "libz.so.1", "libgbm.so.1")


def loaded_library(stem: str, maps: str = "/proc/self/maps") -> str | None:
    """The file of a shared library this process has loaded, by name stem
    (``"libfontconfig.so"``), from /proc/self/maps; None if none."""
    try:
        with open(maps, encoding="utf-8", errors="replace") as f:
            for line in f:
                path = line.rstrip("\n").split(None, 5)[-1] if line.count(" ") >= 5 else ""
                if os.path.basename(path).startswith(stem):
                    return path
    except OSError:
        pass
    return None


_WINDOWS_PATH = re.compile(r"^[A-Za-z]:[\\/]")


def foreign_windows_path(path: str) -> bool:
    """A drive-letter path (C:\\..., Z:\\...) seen on Linux: settings that
    came from Windows or a Wine prefix, naming a folder that is not a path
    on this system."""
    return bool(path) and not WINDOWS and bool(_WINDOWS_PATH.match(path))


def native_path_for(path: str) -> str | None:
    """The Linux folder a Wine ``Z:`` path names (Wine maps Z: to /), when it
    exists. Other drive letters live inside a Wine prefix that settings do
    not name, so they are not guessed at."""
    if not foreign_windows_path(path) or path[0].upper() != "Z":
        return None
    native = "/" + path[3:].replace("\\", "/").strip("/")
    return native if os.path.isdir(native) else None


def package_roots(env) -> list:
    """The folders of this packaged EqUpdater: PyInstaller's bundle, and the
    AppImage mount around it. An APPDIR the bundle is not in is some other
    program's, and not listed."""
    bundle = getattr(sys, "_MEIPASS", None)
    if not bundle:
        return []
    roots = [os.path.abspath(bundle)]
    appdir = env.get("APPDIR")
    if appdir and _inside(bundle, [os.path.abspath(appdir)]):
        roots.append(os.path.abspath(appdir))
    return roots


def _inside(path: str, roots: list) -> bool:
    return os.path.isabs(path) and any(
        os.path.abspath(path) == r or os.path.abspath(path).startswith(r.rstrip(os.sep) + os.sep)
        for r in roots)


def names_package(value: str, roots: list) -> bool:
    """Whether a variable's value, one path or a list of them, has one inside ``roots``."""
    return any(_inside(p, roots) for p in value.split(os.pathsep))


def child_env(base: dict | None = None) -> dict:
    """The environment for a program that is not part of EqUpdater: the
    game, its runner, a file manager, a browser.

    A frozen Linux build runs with its own folders in several variables:
    LD_LIBRARY_PATH (PyInstaller, and the AppImage's AppRun before it),
    QT_PLUGIN_PATH and QML2_IMPORT_PATH (PyInstaller's PySide6 hook), Tcl/Tk's,
    and FONTCONFIG_FILE for its own fonts (ui.py). Wine or a browser started
    with those would load EqUpdater's copies of libraries and plugins instead
    of the system's and can crash. So a variable that was replaced gets its
    original value back, and no path into the package is passed on, whatever
    variable it is in.

    Variables that describe how *EqUpdater* was started go too
    (LAUNCH_CONTEXT_VARS, the AppImage runtime's and PyInstaller's): a desktop
    launcher's startup-notification ID or activation
    token is single-use and names EqUpdater's launch, so a game inheriting
    it presents its windows as part of that finished startup -- Wine copies
    DESKTOP_STARTUP_ID onto its windows -- and a taskbar or dock can file
    them under EqUpdater, or nowhere. The desktop session itself (DISPLAY,
    WAYLAND_DISPLAY, XDG_RUNTIME_DIR, DBUS_SESSION_BUS_ADDRESS,
    XDG_CURRENT_DESKTOP, ...) is passed through untouched."""
    env = dict(os.environ if base is None else base)
    if WINDOWS:
        return env
    roots = package_roots(env)
    for var in LAUNCH_CONTEXT_VARS:
        env.pop(var, None)
    if env.get("APPIMAGE") or env.get("APPDIR"):
        for var in APPIMAGE_RUNTIME_VARS:
            env.pop(var, None)
    for var in ("LD_LIBRARY_PATH", "FONTCONFIG_FILE"):
        orig = env.pop(var + "_ORIG", None)
        if orig is not None:
            env[var] = orig
            if not orig:
                env.pop(var)
        elif var == "FONTCONFIG_FILE" and env.get("EQUPDATER_FONTCONFIG") == env.get(var):
            env.pop(var, None)
    env.pop("EQUPDATER_FONTCONFIG", None)
    if env.get("QT_QUICK_CONTROLS_STYLE") == "Basic":        # EqUpdater's own window style (qtui/main.py)
        env.pop("QT_QUICK_CONTROLS_STYLE")
    for var, value in list(env.items()):
        if var.startswith("_PYI_"):
            env.pop(var)
        elif names_package(value, roots):
            kept = [p for p in value.split(os.pathsep) if p and not _inside(p, roots)]
            if kept:
                env[var] = os.pathsep.join(kept)
            else:
                env.pop(var)
    return env


def program_problem(path: str) -> str | None:
    """Why ``path`` cannot be a Windows program, or None when it looks like
    one. Windows answers an empty or cut-off .exe with WinError 193, "%1 is
    not a valid Win32 application" -- true, and no help to anybody. Read
    here first, the problem can be named: "empty", "damaged". Raises OSError
    when the file cannot be read at all."""
    size = os.path.getsize(path)
    if size == 0:
        return "empty"
    with open(path, "rb") as f:
        head = f.read(64)
        if len(head) < 64 or head[:2] != b"MZ":
            return "damaged"
        offset = struct.unpack_from("<I", head, 0x3c)[0]
        if offset + 24 > size:
            return "damaged"
        f.seek(offset)
        pe = f.read(24)
    if len(pe) < 24 or pe[:4] != b"PE\0\0":
        return "damaged"
    # The sections must fit in the file: a download cut short keeps its
    # headers and loses its end.
    sections, opt = struct.unpack_from("<H", pe, 6)[0], struct.unpack_from("<H", pe, 20)[0]
    table = offset + 24 + opt
    with open(path, "rb") as f:
        f.seek(table)
        raw = f.read(40 * sections)
    if len(raw) < 40 * sections:
        return "damaged"
    for i in range(sections):
        raw_size, raw_ptr = struct.unpack_from("<II", raw, 40 * i + 16)
        if raw_ptr and raw_ptr + raw_size > size:
            return "damaged"
    return None


@contextmanager
def external_dll_search():
    """Do not hand the bundle's DLL folder to the game.

    PyInstaller's bootloader calls SetDllDirectoryW with EqUpdater's own
    folder, and a child process inherits it: a 32-bit VanillaFixes.exe would
    then look for its DLLs among EqUpdater's 64-bit ones first. It is cleared
    for the moment the child is created, and put back however that ends."""
    if not WINDOWS or not frozen():
        yield
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    get_dir = kernel.GetDllDirectoryW
    get_dir.argtypes = [wintypes.DWORD, wintypes.LPWSTR]
    get_dir.restype = wintypes.DWORD
    set_dir = kernel.SetDllDirectoryW
    set_dir.argtypes = [wintypes.LPCWSTR]
    set_dir.restype = wintypes.BOOL
    size = get_dir(0, None)
    previous = None
    if size:
        buf = ctypes.create_unicode_buffer(size)
        if get_dir(size, buf):
            previous = buf.value
    set_dir(None)
    try:
        yield
    finally:
        set_dir(previous)


class ShellProcess:
    """A process started by ShellExecuteEx, with the part of Popen's face
    the launch code uses: pid, poll() and wait()."""

    def __init__(self, handle, pid):
        self._handle, self.pid, self.returncode = handle, pid, None

    def poll(self):
        import ctypes
        k = ctypes.windll.kernel32
        if self.returncode is None and k.WaitForSingleObject(self._handle, 0) == 0:
            code = ctypes.c_ulong()
            k.GetExitCodeProcess(self._handle, ctypes.byref(code))
            self.returncode = code.value
            k.CloseHandle(self._handle)
        return self.returncode

    def wait(self, timeout=None):
        import ctypes
        if self.returncode is None:
            ctypes.windll.kernel32.WaitForSingleObject(
                self._handle, 0xFFFFFFFF if timeout is None else int(timeout * 1000))
        return self.poll()


def shell_start(path: str, cwd: str | None = None) -> ShellProcess:
    """Start a program the way Explorer's double-click does (ShellExecuteEx,
    "open"). Raises OSError with Windows' error when it cannot."""
    import ctypes
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG),
                    ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR),
                    ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE),
                    ("hProcess", wintypes.HANDLE)]
    SEE_MASK_NOCLOSEPROCESS, SEE_MASK_NOASYNC, SEE_MASK_FLAG_NO_UI = \
        0x40, 0x100, 0x400
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI
    info.lpVerb = "open"
    info.lpFile = path
    info.lpDirectory = cwd
    info.nShow = 1                                   # SW_SHOWNORMAL
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not info.hProcess:
        raise OSError("the program was handed to another one; it cannot be watched")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel.GetProcessId.restype = wintypes.DWORD
    return ShellProcess(info.hProcess, kernel.GetProcessId(info.hProcess))


@contextmanager
def _environment(env: dict | None):
    """This process's environment as ``env`` for a moment: ShellExecuteEx
    takes no environment of its own, and the player's launcher variables
    must still reach the game."""
    if env is None:
        yield
        return
    saved = dict(os.environ)
    os.environ.clear()
    os.environ.update(env)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def spawn_detached(argv: list, cwd: str | None = None,
                   env: dict | None = None,
                   output: str | None = None,
                   console: bool = False) -> subprocess.Popen:
    """Start a program that outlives EqUpdater (the game).

    Windows: a detached process outside EqUpdater's job, so closing the
    updater -- or the job a launcher put it in -- does not close the game;
    retried without the breakaway when the job does not allow it.
    Linux: its own session, with the original environment (child_env).
    ``output`` (Linux): a file its output goes to, written afresh, so a
    runner that gives up at once can say why; otherwise it goes nowhere.
    ``console`` (Windows): give it a window of its own. A batch script may
    print a problem or wait at PAUSE, and with no window nobody could see
    that or answer it."""
    if WINDOWS:
        flags = (getattr(subprocess, "CREATE_NEW_CONSOLE" if console
                         else "DETACHED_PROCESS", 0)
                 | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0))
        with external_dll_search():
            try:
                try:
                    return subprocess.Popen(argv, cwd=cwd, env=env,
                                            creationflags=flags, close_fds=True)
                except OSError as e:
                    # A job that does not allow breaking away says "access
                    # denied"; only that is worth the same call without it.
                    if getattr(e, "winerror", None) != 5:
                        raise
                    flags &= ~getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
                    return subprocess.Popen(argv, cwd=cwd, env=env,
                                            creationflags=flags, close_fds=True)
            except OSError as e:
                # Windows refused a file that is a whole program (193: "not a
                # valid Win32 application", 216: "not compatible"). A player
                # saw exactly this while a double-click on the same file
                # worked, so the double-click's way is tried before giving up.
                # A file that is not a whole program is not: the caller said
                # so before it got here (program_problem).
                if (getattr(e, "winerror", None) not in (193, 216)
                        or len(argv) != 1
                        or not str(argv[0]).lower().endswith(".exe")):
                    raise
                try:
                    with _environment(env):
                        return shell_start(argv[0], cwd)
                except OSError:
                    raise e from None
    sink = open(output, "wb") if output else subprocess.DEVNULL
    try:
        return subprocess.Popen(argv, cwd=cwd, env=child_env(env),
                                stdin=subprocess.DEVNULL,
                                stdout=sink,
                                stderr=subprocess.STDOUT if output
                                else subprocess.DEVNULL,
                                start_new_session=True, close_fds=True)
    finally:
        if output:
            sink.close()             # the child has its own copy


# ──────────────────────────────────────────────────────────────────────────────
#  Folders, links and web pages
# ──────────────────────────────────────────────────────────────────────────────

def open_folder(path: str) -> None:
    """Show ``path`` in the file manager. Raises OSError when it cannot.

    Windows: explorer.exe by name, not os.startfile -- ShellExecute
    resolves an extensionless path against PATHEXT/.lnk, so a desktop
    shortcut named like the folder ("OctoWoW.lnk") would be *run*.
    Linux: xdg-open, the desktop's own choice."""
    if WINDOWS:
        subprocess.Popen(["explorer.exe", path])
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    if not shutil.which(opener):
        raise OSError(f"{opener} was not found")
    spawn_detached([opener, path])


def open_url(url: str) -> None:
    """Open a web page in the player's browser."""
    if WINDOWS or sys.platform == "darwin":
        import webbrowser
        webbrowser.open(url)
        return
    if shutil.which("xdg-open"):
        spawn_detached(["xdg-open", url])
        return
    import webbrowser
    webbrowser.open(url)


def link_dir(link: str, target: str) -> None:
    """Make ``link`` a directory link to ``target``. Windows: an NTFS
    junction (no administrator rights needed, unlike a symlink). Elsewhere:
    a symlink. Raises RuntimeError when the link did not appear."""
    if WINDOWS:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target],
                           capture_output=True, text=True,
                           creationflags=no_window_flags())
        detail = (r.stderr or r.stdout or "").strip()
    else:
        try:
            os.symlink(target, link, target_is_directory=True)
            detail = ""
        except OSError as e:
            detail = str(e)
    if not os.path.isdir(link):
        raise RuntimeError("could not create download link: " + detail)


# ──────────────────────────────────────────────────────────────────────────────
#  aria2c
# ──────────────────────────────────────────────────────────────────────────────

def aria2c_name() -> str:
    """The aria2c executable's file name on this platform.

    A function, not a constant: every platform decision in this module reads
    WINDOWS/LINUX when it is made, so nothing here can disagree with them --
    a name fixed at import time would (the tests switch platforms, and a
    constant computed on Linux stayed "aria2c" inside a Windows branch)."""
    return "aria2c.exe" if WINDOWS else "aria2c"


def bundled_aria2c() -> list:
    """Where a packaged build carries its own aria2c: beside the executable
    (the AppImage puts it in usr/bin next to EqUpdater), in the AppImage's
    usr/bin, or inside the PyInstaller bundle."""
    name = aria2c_name()
    places = []
    if frozen():
        places.append(os.path.join(os.path.dirname(sys.executable), name))
    appdir = os.environ.get("APPDIR")
    if appdir:
        places.append(os.path.join(appdir, "usr", "bin", name))
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        places.append(os.path.join(bundle, name))
    return places


def find_aria2c(app_data_dir: str) -> str | None:
    """The aria2c to run, or None when the caller must provide one.

    Windows: the pinned, checksum-verified build EqUpdater downloads into its
    data folder (app.ensure_aria2c fetches it when this says None).
    Linux: a native aria2c -- the AppImage's own first, then the system's.
    A Windows aria2c.exe is never run under Wine."""
    if WINDOWS:
        path = os.path.join(app_data_dir, aria2c_name())
        return path if os.path.isfile(path) else None
    for path in bundled_aria2c():
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return shutil.which(aria2c_name())


# ──────────────────────────────────────────────────────────────────────────────
#  Is the game running?
# ──────────────────────────────────────────────────────────────────────────────

_GAME_NAMES = (GAME_EXE.lower(), LOADER_EXE.lower())


def _exe_locked(path: str) -> bool:
    """Windows: a running executable cannot be opened for writing. "r+b"
    opens without truncating and nothing is written."""
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r+b"):
            return False
    except PermissionError:
        return True
    except OSError:
        return False


def _windows_path_to_unix(arg: str) -> str | None:
    """A path as Wine shows it in a process's command line, as a Linux path:
    Z:\\home\\me\\Games\\OctoWoW\\WoW.exe (Wine's Z: is /) or an already-Unix
    path. Other drive letters live inside a Wine prefix; None for those."""
    if len(arg) >= 3 and arg[1] == ":" and arg[2] in "\\/":
        if arg[0].lower() == "z":
            return "/" + arg[3:].replace("\\", "/")
        return None
    if arg.startswith("/"):
        return arg
    return None


def _same_dir(a: str, b: str) -> bool:
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except OSError:
        return False


def _processes(proc_root: str = "/proc"):
    """(pid, command-line arguments, working directory) of every process
    this user can see."""
    try:
        pids = [p for p in os.listdir(proc_root) if p.isdigit()]
    except OSError:
        return
    for pid in pids:
        try:
            with open(os.path.join(proc_root, pid, "cmdline"), "rb") as f:
                raw = f.read()
        except OSError:
            continue
        args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        try:
            cwd = os.readlink(os.path.join(proc_root, pid, "cwd"))
        except OSError:
            cwd = None
        yield pid, args, cwd


def game_process_running(client_dir: str, proc_root: str = "/proc",
                         names: tuple = _GAME_NAMES) -> bool:
    """Linux: whether this client's WoW.exe (or VanillaFixes.exe) is running
    under Wine, Proton or anything else.

    A process counts when one of its arguments names WoW.exe or
    VanillaFixes.exe (``names``) and it is *this* client's: the path (Wine shows
    Z:\\...\\WoW.exe or a Unix path) or the process's working directory is
    the client folder. wine, wineserver and the runner's other processes
    name no game executable and never count. When a game process cannot be
    placed in any folder -- a C:\\ path inside a prefix, no readable working
    directory -- it counts: refusing to patch a file that might be running
    is the safe mistake."""
    for _pid, args, cwd in _processes(proc_root):
        for arg in args:
            name = arg.replace("\\", "/").rsplit("/", 1)[-1].lower()
            if name not in names:
                continue
            unix = _windows_path_to_unix(arg)
            if unix is not None:
                if _same_dir(os.path.dirname(unix), client_dir):
                    return True
                if "/" in arg or "\\" in arg:
                    break          # a WoW.exe in some other folder
            if cwd is None or _same_dir(cwd, client_dir):
                return True
            break
    return False


def client_in_use(client_dir: str) -> bool:
    """Whether the client's WoW.exe must not be written now.

    Windows asks the file: a running image cannot be opened for writing, so
    the answer is exact for the very file about to be patched (and covers a
    read-only WoW.exe too). Linux would happily let EqUpdater overwrite a
    running game, so it asks the processes instead."""
    from . import gamepaths
    exe = gamepaths.game_path(client_dir, GAME_EXE)
    if WINDOWS:
        return _exe_locked(exe)
    if os.path.exists(exe) and not os.access(exe, os.W_OK):
        return True                      # read-only: the same refusal
    if LINUX:
        return game_process_running(client_dir)
    return False


# ──────────────────────────────────────────────────────────────────────────────
#  PLAY
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class LaunchPlan:
    """How PLAY starts the game: the command line, its environment and
    folder, and which runner was chosen ("" when none could be)."""
    argv: list = field(default_factory=list)
    cwd: str = ""
    env: dict | None = None
    runner: str = ""
    #: Windows: a batch script, which gets a console window (spawn_detached).
    console: bool = False
    #: (line, reason) for each unusable line in the player's environment
    #: variables (parse_env_lines). Any at all and the game is not started.
    env_problems: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.argv) and not self.env_problems


#: What an environment variable may be called: a letter or underscore, then
#: letters, digits and underscores.
_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_env_lines(text) -> tuple:
    """(variables, problems) from the Game launcher's environment variables.

    One ``NAME=value`` per line. Blank lines are skipped; the name is
    trimmed; the value is everything after the first ``=`` exactly as typed,
    spaces and further ``=`` included. Each problem is (line number, reason)
    with reason "no_equals", "bad_name" or "nul" -- every unusable line is
    reported, never dropped quietly. Nothing here is run or expanded: on
    Linux launch_plan resolves ~, $NAME and quotes (shell_value), and
    nothing is ever run through a shell."""
    variables, problems = {}, []
    for number, line in enumerate((text or "").splitlines(), start=1):
        if not line.strip():
            continue
        name, eq, value = line.partition("=")
        name = name.strip()
        if not eq:
            problems.append((number, "no_equals"))
        elif not _ENV_NAME.match(name):
            problems.append((number, "bad_name"))
        elif "\0" in value:
            problems.append((number, "nul"))
        else:
            variables[name] = value
    return variables, problems


#: $NAME or ${NAME} in a value.
_VAR_REF = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")


def unquote_value(value: str) -> str:
    """``value`` without one matching pair of outer quotes, as a shell
    would group it: ``"$HOME/Games"`` is $HOME/Games, ``'/a b'`` is /a b.
    Quotes anywhere else, or unmatched, are part of the value."""
    s = value.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return value


def expand_value(value: str, env: dict) -> str:
    """``value`` with a leading ~ (or ~user) and every $NAME / ${NAME}
    resolved from ``env``, in that order, as a shell would -- without one.
    A name ``env`` does not have is left as typed, so a mistake shows in
    the error instead of vanishing; $(...) and anything else is literal."""
    if value == "~" or value.startswith("~/"):
        value = (env.get("HOME") or os.path.expanduser("~")) + value[1:]
    elif value.startswith("~"):
        value = os.path.expanduser(value)
    return _VAR_REF.sub(lambda m: env.get(m.group(1) or m.group(2), m.group(0)),
                        value)


def shell_value(value: str, env: dict) -> str:
    """A path or value from the Game launcher's own fields (the Wine
    prefix, an environment variable) as the player meant it: one pair of
    outer quotes dropped, then ~ and $NAME resolved (expand_value). A space
    stays part of the value -- nothing splits it."""
    return expand_value(unquote_value(value), env)


def detect_runner(which=shutil.which) -> tuple:
    """(name, path) of the runner PLAY uses on Linux when the player has not
    set a launch command, or ("", "") when there is none.

    Wine first: it is the system's configured Wine, starts at once, and is
    what most people already run the game with. Then UMU (umu-run), which
    runs Proton outside Steam -- after Wine, because with no PROTONPATH set
    its first launch downloads a whole Proton build without saying so.
    Steam installs, Lutris and Faugus each keep their own configuration,
    which the player's launch command can name."""
    for name in ("wine", "umu-run"):
        path = which(name)
        if path:
            return name, path
    return "", ""


#: The programs that are the game, the loader first: it is what PLAY starts
#: until the player chooses otherwise, because starting WoW.exe directly
#: leaves out every mod in dlls.txt.
GAME_EXE = "WoW.exe"
LAUNCH_PROGRAMS = (LOADER_EXE, GAME_EXE)

#: Names a batch script may have to be offered. It goes to cmd.exe by name, and
#: cmd reads & ^ % ! ( ) @ and quotes as syntax, even inside a file name.
_LAUNCH_SCRIPT_NAME = re.compile(r"^[\w .+\-]+\.(?:bat|cmd)$", re.IGNORECASE)
_LAUNCH_SCRIPT_MAX = 256 * 1024


def is_launch_script(path: str) -> bool:
    return path.lower().endswith((".bat", ".cmd"))


def _script_starts_the_game(path: str) -> bool:
    """Whether a batch script names the game or its loader. That is what
    separates a launch script from the game folder's other scripts."""
    try:
        with open(path, "rb") as f:
            text = f.read(_LAUNCH_SCRIPT_MAX).lower()
    except OSError:
        return False
    return any(p.lower().encode() in text for p in LAUNCH_PROGRAMS)


def launch_options(client_dir: str) -> list:
    """What PLAY can start in this game folder, as file names spelled as
    they are on disk: the loader, the game, then batch scripts that start one
    of them. Only the folder itself is looked in, and no other program is
    offered: installers and mods' own tools are not the game."""
    try:
        with os.scandir(client_dir) as it:
            names = [e.name for e in it if e.is_file()]
    except OSError:
        return []
    by_lower = {n.lower(): n for n in names}
    programs = [by_lower[p.lower()] for p in LAUNCH_PROGRAMS
                if p.lower() in by_lower]
    scripts = sorted(
        (n for n in names if _LAUNCH_SCRIPT_NAME.match(n)
         and _script_starts_the_game(os.path.join(client_dir, n))),
        key=str.lower)
    return programs + scripts


def resolve_launch_target(options: list, saved: str | None = None) -> str | None:
    """The one place that says what PLAY starts: the saved default while it
    is there, else the first option. The saved name is not overwritten by
    this -- a mod update removes VanillaFixes.exe for a moment, and the
    choice should still stand when it is back."""
    if saved:
        for name in options:
            if name.lower() == saved.lower():
                return name
    return options[0] if options else None


def launch_plan(client_dir: str, exe: str, settings: dict | None = None,
                which=shutil.which) -> LaunchPlan:
    """How to start ``exe``: the client's WoW.exe or VanillaFixes.exe, or a
    batch script from launch_options.

    Windows: the executable itself, or cmd.exe for a script: by name, from
    the game folder, so that a & in the folder's path is never read as
    syntax. Linux, in order, for scripts too (Wine runs .bat files):
      1. the player's launch command (Settings -> Game launcher). "{exe}" in
         it is replaced by the executable's path and "{dir}" by the client
         folder; with neither, the path is added at the end;
      2. Wine, then UMU, from PATH (detect_runner);
      3. nothing -- the plan is not ok, and PLAY says what is missing.
    A Wine prefix from Settings is passed as WINEPREFIX to all of them.

    The player's environment variables (Settings -> Game launcher, one
    NAME=value per line) are added on every platform, to a copy of this
    process's environment that only the game receives; they are applied
    last, so a line there wins. A line that cannot be used stops the launch
    (``env_problems``) rather than starting the game without it."""
    settings = settings or {}
    extra, problems = parse_env_lines(settings.get("env_vars"))
    if problems:
        return LaunchPlan(env_problems=problems)
    if WINDOWS:
        env = None
        if extra:
            env = child_env()
            env.update(extra)
        if is_launch_script(exe):
            return LaunchPlan(
                # ".\\": with NoDefaultCurrentDirectoryInExePath set, cmd does
                # not look in the current folder for a bare name.
                [os.environ.get("ComSpec") or "cmd.exe", "/d", "/c",
                 ".\\" + os.path.basename(exe)],
                client_dir, env, "windows", console=True)
        return LaunchPlan([exe], client_dir, env, "windows")

    # Nothing here goes through a shell, so ~, $HOME and quotes would reach
    # Wine as typed: "$HOME/Games/pfx" with its quotes is no folder at all,
    # and UMU gives up without a word. They are resolved here instead, each
    # variable against what the game gets, the lines before it included.
    env = child_env()
    prefix = (settings.get("wine_prefix") or "").strip()
    if prefix:
        env["WINEPREFIX"] = shell_value(prefix, env)
    for name, value in extra.items():
        env[name] = shell_value(value, env)

    command = (settings.get("launch_command") or "").strip()
    if command:
        try:
            parts = shlex.split(command)
        except ValueError:
            return LaunchPlan(runner="")
        if not parts:
            return LaunchPlan(runner="")
        uses_exe = any("{exe}" in p for p in parts)
        uses_dir = any("{dir}" in p for p in parts)
        # shlex has already dealt with the quotes; only ~ and $NAME are
        # left -- resolved before {exe} goes in, so the game's path is
        # never read as one.
        argv = [expand_value(p, env).replace("{exe}", exe)
                .replace("{dir}", client_dir) for p in parts]
        if not uses_exe and not uses_dir:
            argv.append(exe)
        return LaunchPlan(argv, client_dir, env, "custom")

    name, path = detect_runner(which)
    if not name:
        return LaunchPlan(runner="")
    if name == "umu-run":
        env.setdefault("GAMEID", "umu-default")
    return LaunchPlan([path, exe], client_dir, env, name)


def launch_problems(plan: LaunchPlan, which=shutil.which) -> list:
    """What would make a Linux launch fail at once, found before it is
    tried: (reason, value) pairs, reason one of

      "runner_missing"   the command's program is not on PATH
      "runner_not_file"  its path names nothing that can be run
      "prefix_relative"  WINEPREFIX is not an absolute path (an
                         unresolved $NAME shows up as this)
      "prefix_not_dir"   WINEPREFIX names a file
      "prefix_parent"    the folder WINEPREFIX would be made in is missing
      "protonpath_missing"  PROTONPATH names a folder that is not there

    A WINEPREFIX that does not exist yet is fine: Wine makes it. A
    PROTONPATH without a slash (GE-Proton) is a name UMU downloads, not a
    path. Windows and an unusable plan have none."""
    if plan.runner in ("windows", "") or not plan.argv:
        return []
    env = plan.env or {}
    out = []
    program = plan.argv[0]
    if "/" in program:
        if not (os.path.isfile(program) and os.access(program, os.X_OK)):
            out.append(("runner_not_file", program))
    elif not which(program):
        out.append(("runner_missing", program))
    prefix = env.get("WINEPREFIX")
    if prefix:
        if not os.path.isabs(prefix):
            out.append(("prefix_relative", prefix))
        elif os.path.exists(prefix) and not os.path.isdir(prefix):
            out.append(("prefix_not_dir", prefix))
        elif not os.path.isdir(os.path.dirname(prefix.rstrip("/")) or "/"):
            out.append(("prefix_parent", prefix))
    proton = env.get("PROTONPATH")
    if proton and "/" in proton and not os.path.isdir(proton):
        out.append(("protonpath_missing", proton))
    return out


# ──────────────────────────────────────────────────────────────────────────────
#  Restarting EqUpdater
# ──────────────────────────────────────────────────────────────────────────────

def self_command(source_entry: str) -> list:
    """The command that starts this EqUpdater again.

    An AppImage is the AppImage file ($APPIMAGE): the executable inside it
    lives on a mount that disappears when this process exits."""
    appimage = os.environ.get("APPIMAGE")
    if appimage and os.path.isfile(appimage):
        return [appimage]
    if frozen():
        return [sys.executable]
    return [sys.executable, source_entry]
