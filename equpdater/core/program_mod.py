"""A mod that comes as its own setup program (EqVoice): run silently to install, its own uninstaller run to remove.

What is different from every other mod, and why:

* The setup is a program EqUpdater *runs*, so its release must publish a SHA-256 for it and the download must match. A
  DLL without a published checksum is installed as before; a program without one is not run.
* It is downloaded to a temporary folder outside the game folder. The game folder may be one the player excluded from
  Microsoft Defender, and a program must be looked at by Windows like any other download.
* Its files outside the game folder (the program itself, its settings) belong to it. EqUpdater records the one file the
  game loads and leaves the rest to the setup and the uninstaller.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import urllib.request

from .. import branding, platforms
from ..i18n import N_, tr
from . import fileops
from .logsink import log
from .net import ALLOWED_DOWNLOAD_HOSTS, secure_urlopen
from .tweaks import client_exe_locked

UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
SETUP_TIMEOUT = 300.0                  # seconds; an antivirus may read every file it writes
UNINSTALL_TIMEOUT = 90.0

GAME_OPEN = N_("Close the game first: it is using this mod's files.")

#: What the setup's exit code means (eqvoice_client/setup_app.py, EXIT_*).
SETUP_ERRORS = {
    2: GAME_OPEN,
    3: N_("The mod's setup did not accept this game folder."),
}


def version_key(version: str) -> tuple:
    from .mods import _parse_version
    return _parse_version(version or "")


def not_released(mod: dict, release: dict | None) -> str:
    """Why a release cannot be used by this mod ("" when it can): an older one than EqUpdater can drive."""
    least = mod["source"].get("min_version")
    tag = (release or {}).get("tag_name") or ""
    if not least or not release or version_key(tag) >= version_key(least):
        return ""
    return tr("version {version} is not released yet (the newest is {tag})", version=least, tag=tag or "?")


def waiting_for_release(mod: dict) -> str:
    """Why this mod cannot be installed yet, from the last look at its releases ("" when it can, or nobody has looked)."""
    from .mods import MOD_LOOKUPS
    look = MOD_LOOKUPS.get(mod["id"]) or {}
    return look.get("reason") or "" if look.get("outcome") == "too-old" else ""


# ── Trying a setup before it is published ────────────────────────────────────

TEST_SETUP_ENV = "EQUPDATER_TEST_SETUP"   # the full path of a built setup, to install it as if it were released


def test_release(mod: dict) -> dict | None:
    """A stand-in release for the setup named by ``EQUPDATER_TEST_SETUP``, so it can be installed from the Mods list before
    anyone else can get it. It is never cached: without the variable, only published releases exist."""
    path = os.environ.get(TEST_SETUP_ENV) or ""
    name = os.path.basename(path)
    if name.lower() != mod["source"]["asset_pattern"].lower() or not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        data = f.read()
    return {"tag_name": "v" + mod["source"]["min_version"],
            "assets": [{"name": name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                        "browser_download_url": "", "path": path}]}


# ── What is installed ────────────────────────────────────────────────────────

def _registered_dir(name: str) -> str:
    """The folder the program registered in Settings > Apps, or ""."""
    if not platforms.WINDOWS:
        return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY + "\\" + name) as key:
            return str(winreg.QueryValueEx(key, "InstallLocation")[0])
    except OSError:
        return ""


def installed(mod: dict, client_dir: str) -> dict | None:
    """The program's own install record when it is installed *for this game folder*: {"dir", "exe", "version"}."""
    name = mod["source"]["program"]
    folder = _registered_dir(name)
    exe = os.path.join(folder, name + ".exe") if folder else ""
    if not exe or not os.path.isfile(exe):
        return None
    try:
        with open(os.path.join(folder, "install.json"), encoding="utf-8") as f:
            rec = json.load(f)
        theirs = [os.path.normcase(os.path.abspath(rec[k])) for k in ("wow_dir", "forever_dir") if rec.get(k)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    here = os.path.normcase(os.path.abspath(client_dir))
    if here not in theirs and os.path.join(here, "_forever_") not in theirs:
        return None
    return {"dir": folder, "exe": exe, "version": str(rec.get("version") or "")}


def is_release(mod: dict, client_dir: str, release: dict | None) -> bool:
    """Whether the installed copy is ``release``: its own record says so."""
    rec = installed(mod, client_dir)
    return bool(rec and release and version_key(rec["version"]) == version_key(release.get("tag_name") or "")
                and rec["version"])


# ── Running it ───────────────────────────────────────────────────────────────

def _run(argv: list, timeout: float) -> int:
    with platforms.external_dll_search():
        proc = subprocess.Popen(argv, env=platforms.child_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, close_fds=True, cwd=os.path.dirname(argv[0]))
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise RuntimeError(N_("The mod's setup did not finish. An antivirus program may be holding it: allow it there and "
                              "try again.")) from None


def _download(asset: dict) -> bytes:
    from .mods import DOWNLOAD_TIMEOUT, _check_digest
    if not (asset.get("digest") or "").startswith("sha256:"):
        raise RuntimeError(N_("This release publishes no checksum for its setup, so it was not run."))
    if asset.get("path"):                               # a test setup, from this computer
        log(f"  Using the test setup {asset['path']}")
        with open(asset["path"], "rb") as f:
            data = f.read()
        _check_digest(asset, data)
        return data
    log(f"  Downloading {asset['name']} ({(asset.get('size') or 0) // 1024} KB)...")
    req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": branding.USER_AGENT})
    with secure_urlopen(req, timeout=max(120, DOWNLOAD_TIMEOUT), allowed_hosts=ALLOWED_DOWNLOAD_HOSTS) as r:
        data = r.read()
    _check_digest(asset, data)
    return data


def install(mod: dict, client_dir: str, release: dict | None = None) -> list:
    """Install or update: download the release's setup, check it, run it silently for this game folder. Returns the files
    in the game folder that EqUpdater records. Nothing is changed unless the setup itself ran."""
    from .mods import _release_latest, release_asset
    if not platforms.WINDOWS:
        raise RuntimeError(N_("This mod is a Windows program and cannot be installed here."))
    if client_exe_locked(client_dir):
        raise RuntimeError(GAME_OPEN)
    rel = release if release is not None else test_release(mod) or _release_latest(mod["source"], raise_errors=True)
    if not rel:
        raise RuntimeError(N_("no release found on GitHub"))
    early = not_released(mod, rel)
    if early:
        raise RuntimeError(tr("{name} cannot be installed yet: {reason}.", name=mod["name"], reason=early))
    asset = release_asset(mod, rel)
    if not asset:
        raise RuntimeError(f"No matching asset '{mod['source']['asset_pattern']}' in {mod['id']} release")
    data = _download(asset)
    folder = tempfile.mkdtemp(prefix="equpdater-setup-")
    try:
        setup = os.path.join(folder, asset["name"])
        with open(setup, "wb") as f:
            f.write(data)
        log("  Running its setup...")
        try:
            code = _run([setup, "--silent", "--game", os.path.abspath(client_dir)], SETUP_TIMEOUT)
        except OSError as e:
            raise RuntimeError(fileops.describe(e, setup)) from e
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if code == 4:                                        # its files could not be written: say why, from the folder itself
        probe = os.path.join(client_dir, mod["installed_files"][0])
        raise fileops._wrap(fileops.classify(PermissionError(13, "Permission denied", probe), probe), probe,
                            PermissionError(13, "Permission denied", probe))
    if code != 0:
        raise RuntimeError(tr(SETUP_ERRORS[code]) if code in SETUP_ERRORS else
                           tr("The mod's setup stopped with code {code}. Nothing else was changed.", code=code))
    gone = [f for f in mod["installed_files"] if not os.path.isfile(os.path.join(client_dir, f))]
    if gone:
        raise RuntimeError(tr("{file} is not there after the setup ran. An antivirus program may have removed it: allow it "
                              "there and try again.", file=", ".join(gone)))
    log(f"  Installed {mod['name']}")
    return list(mod["installed_files"])


def uninstall(mod: dict, client_dir: str) -> None:
    """Remove the program (only the copy installed for this game folder) and its files in the game folder."""
    if client_exe_locked(client_dir):
        raise OSError(tr(GAME_OPEN))
    rec = installed(mod, client_dir)
    if rec:
        # --keep-folder: a running program cannot delete its own folder, so that is done here once it has ended.
        code = _run([rec["exe"], "--uninstall", "--quiet", "--keep-folder"], UNINSTALL_TIMEOUT)
        if code != 0:
            raise OSError(tr("The mod's uninstaller stopped with code {code}.", code=code))
        inside = os.path.normcase(os.path.abspath(client_dir) + os.sep)
        if not inside.startswith(os.path.normcase(os.path.abspath(rec["dir"]) + os.sep)):      # never a folder the game is in
            shutil.rmtree(rec["dir"], ignore_errors=True)
        log(f"  Removed the {mod['name']} program")
    for name in mod["installed_files"]:
        full = os.path.join(client_dir, name)
        if os.path.exists(full):
            fileops.remove(full)
            log(f"  Removed {name}")
