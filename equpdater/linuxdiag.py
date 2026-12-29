"""The support ZIP's ``linux.json``: what usually stops EqUpdater or the game on Linux.

``findings`` names each known cause in a sentence; the rest is the evidence. Facts are read, nothing is started or
changed. Only the environment variables listed here are looked at. The caller removes names and folders
(``diagnostics.Redactor``)."""

from __future__ import annotations

import os
import platform
import re
import shutil

from . import gamepaths, platforms

#: Variables that change which libraries, modules or plugins a program loads, or how it draws.
ENVIRONMENT = (
    "LD_LIBRARY_PATH", "LD_LIBRARY_PATH_ORIG", "LD_PRELOAD",
    "GIO_MODULE_DIR", "GIO_EXTRA_MODULES", "GIO_USE_VFS", "GSETTINGS_BACKEND", "GTK_PATH", "GTK_MODULES",
    "GDK_BACKEND", "GDK_PIXBUF_MODULE_FILE",
    "QT_PLUGIN_PATH", "QT_QPA_PLATFORM", "QT_QPA_PLATFORMTHEME", "QT_STYLE_OVERRIDE", "QML_IMPORT_PATH",
    "QML2_IMPORT_PATH", "QT_QUICK_CONTROLS_STYLE", "QT_QUICK_BACKEND", "QSG_RHI_BACKEND",
    "PYTHONHOME", "PYTHONPATH", "LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE", "VK_ICD_FILENAMES",
    "APPIMAGE", "APPDIR", "APPIMAGE_EXTRACT_AND_RUN",
    "WINEPREFIX", "WINEARCH", "WINELOADER", "WINEDLLOVERRIDES", "PROTONPATH", "GAMEID", "STEAM_COMPAT_DATA_PATH",
    "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE")

#: Libraries that must be the system's own (see platforms).
SYSTEM_LIBRARIES = platforms.HOST_SYSTEM_STACK + platforms.HOST_FONT_STACK

#: What a library or permission problem looks like in a program's output.
OUTPUT_PROBLEM = re.compile(
    r"undefined symbol|version `[^']+' not found|cannot open shared object file|wrong ELF class|"
    r"Exec format error|Permission denied|Failed to load module|could not load the Qt platform plugin", re.I)

#: Files and folders the game needs, as EqUpdater spells them.
GAME_NAMES = ("WoW.exe", "VanillaFixes.exe", "dlls.txt", "Data", "Interface", "WTF")


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def distribution(os_release: str) -> dict:
    fields = dict(re.findall(r'(?m)^(PRETTY_NAME|ID|ID_LIKE|VERSION_ID)="?([^"\n]*)"?$', os_release))
    return {k.lower(): v for k, v in fields.items()}


def mapped_libraries(maps: str) -> list:
    """Every shared library in /proc/<pid>/maps, once, in order."""
    found = re.findall(r"(?m)^\S+ \S+ \S+ \S+ \d+\s+(/.*\.so(?:\.[\w.]+)?)$", maps)
    return list(dict.fromkeys(found))


def mount_of(path: str, mounts: str) -> dict:
    """The filesystem type of ``path`` and whether it is read-only or noexec, from /proc/self/mounts."""
    best, out = -1, {}
    for line in mounts.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), parts[1])
        if (path == point or path.startswith(point.rstrip("/") + "/")) and len(point) >= best:
            options = parts[3].split(",")
            best = len(point)
            out = {"type": parts[2], "read_only": "ro" in options, "noexec": "noexec" in options}
    return out


def package_findings(env: dict, libraries: list) -> list:
    """What is wrong with the package itself: a library that must be the system's loaded from it, or a path into it in
    what other programs are given."""
    roots = platforms.package_roots(env)
    out = [f"{os.path.basename(path)} was loaded from EqUpdater's package instead of the system: system modules and "
           f"graphics drivers can fail with 'undefined symbol'." for path in libraries
           if os.path.basename(path) in SYSTEM_LIBRARIES and platforms.names_package(path, roots)]
    return out + [f"{name} names EqUpdater's package in the environment the game is given."
                  for name, value in platforms.child_env(env).items() if platforms.names_package(value, roots)]


def loaded_libraries(proc: str = "/proc/self") -> list:
    return mapped_libraries(_read(os.path.join(proc, "maps")))


def report(client_dir: str = "", launcher: dict | None = None, output: str = "", environ: dict | None = None,
           proc: str = "/proc/self", os_release: str = "/etc/os-release") -> dict:
    """``launcher``: the Game launcher settings. ``output``: what the runner printed at the recorded launch."""
    env = dict(os.environ if environ is None else environ)
    libraries = loaded_libraries(proc)
    findings = package_findings(env, libraries)
    if env.get("LD_PRELOAD"):
        findings.append("LD_PRELOAD is set: it is loaded into EqUpdater and the game.")
    for name in ("GIO_MODULE_DIR", "GIO_EXTRA_MODULES"):
        if env.get(name):
            findings.append(f"{name} is set: GLib loads modules from there, and ones built for another GLib fail with "
                            f"'undefined symbol'.")

    image = env.get("APPIMAGE") or ""
    if os.path.isfile(image) and not os.access(image, os.X_OK):
        findings.append("The AppImage file is not executable, so EqUpdater cannot start itself again: chmod +x it.")

    plan = platforms.launch_plan(client_dir, gamepaths.game_path(client_dir, platforms.GAME_EXE), launcher,
                                 which=shutil.which)
    if plan.env_problems:
        findings.append("The Game launcher's environment variables have lines that cannot be used.")
    elif not plan.ok:
        findings.append("Nothing to run the game with: no usable launch command, and no wine or umu-run on PATH.")
    findings += [f"Game launcher: {reason}: {value}" for reason, value in platforms.launch_problems(plan, shutil.which)]

    folder = {}
    if client_dir and os.path.isdir(client_dir):
        folder = {"filesystem": mount_of(os.path.realpath(client_dir), _read(os.path.join(proc, "mounts"))),
                  "writable": os.access(client_dir, os.W_OK),
                  "names": {n: gamepaths.case_variants(client_dir, n) for n in GAME_NAMES}}
        if not folder["writable"]:
            findings.append("The game folder cannot be written to.")
        for name, found in folder["names"].items():
            if len(found) > 1:
                findings.append(f"The game folder has {' and '.join(found)}: Linux keeps them apart, and the game reads "
                                f"only one.")

    problems = [line.strip() for line in output.splitlines() if OUTPUT_PROBLEM.search(line)][:20]
    if problems:
        findings.append("The game's runner reported a library or permission problem (see runner_problems).")

    given = platforms.child_env(env)
    return {
        "findings": findings,
        "system": {**distribution(_read(os_release)), "kernel": platform.release(),
                   "libc": " ".join(platform.libc_ver())},
        "package": {"packaged": platforms.frozen(), "appimage": bool(image)},
        "environment": {k: env[k] for k in ENVIRONMENT if k in env},
        "given_to_the_game": {k: given[k] for k in ENVIRONMENT if k in given},
        "system_libraries_in_use": [p for p in libraries if os.path.basename(p) in SYSTEM_LIBRARIES],
        "gio_modules_loaded": [p for p in libraries if "/gio/modules/" in p],
        "programs_found": {name: shutil.which(name) for name in ("wine", "umu-run", "xdg-open", "secret-tool")},
        "launch": {"runner": plan.runner, "program": plan.argv[0] if plan.argv else ""},
        "game_folder": folder,
        "runner_problems": problems,
    }
