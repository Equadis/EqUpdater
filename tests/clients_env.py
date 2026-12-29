"""Two pretend installs, one of each game client, over one pretend data folder. Nothing here is a real game."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

from equpdater import config
from equpdater.core import clients

EXE = b"MZ" + b"\0" * 1_100_000             # big enough to be taken for a game program


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    return path


def tree(path) -> dict:
    """{relative path: content hash} of every file under ``path`` (empty folders as None)."""
    out = {}
    for d, dirs, files in os.walk(path):
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, path)] = hashlib.sha256(fh.read()).hexdigest()
        if not dirs and not files:
            out[os.path.relpath(d, path)] = None
    return out


def forever_install(root, folder="_classic_beta_", connector=True) -> str:
    """The layout OctoLauncher leaves. Returns the game folder."""
    write(os.path.join(root, ".octo-forever"), b"")
    if connector:
        write(os.path.join(root, "_piece", "svptr-install.exe"), b"MZ connector")
    game = os.path.join(root, folder)
    write(os.path.join(game, "WowB.exe"), EXE)
    write(os.path.join(game, "WTF", "Config.wtf"), 'SET portal "127.0.0.1"\n')
    write(os.path.join(game, "Interface", "AddOns", "Handmade", "Handmade.toc"), "## Interface: 16001\n## Title: Handmade\n")
    return game


def classic_install(game) -> str:
    write(os.path.join(game, "WoW.exe"), EXE)
    write(os.path.join(game, "dlls.txt"), "mods\\nampower.dll\r\n")
    write(os.path.join(game, "WTF", "Config.wtf"), 'SET locale "enUS"\r\nSET farclip "777"\r\n')
    for n in ("base.MPQ", "patch.MPQ", "dbc.MPQ"):
        write(os.path.join(game, "Data", n), n)
    write(os.path.join(game, "Interface", "AddOns", "pfUI", "pfUI.toc"), "## Interface: 11200\n## Title: pfUI\n")
    return game


#: A 1.12 player's config as 3.1.0 leaves it, with things in it this program must not "tidy".
CLASSIC_CONFIG = {"schema": 2, "app_version": "2.1.4", "launch_default": "WoW.exe", "after_game_start": "minimize",
                  "close_on_launch": True, "close_after_play": False, "clear_wdb_on_launch": True,
                  "tweaks": {"fieldOfView": 120, "locale": "deDE"}, "found_offered_for": "x",
                  "mods": {"nampower": {"managed": True, "enabled": True, "installed_version": "v4", "error": None}},
                  "addons": {"pfUI": {"managed": True, "git": "https://github.com/shagu/pfUI", "sha": "a" * 40}},
                  "a_key_of_a_later_version": [1, 2, {"three": 3}]}


def addon_zip(files: dict) -> bytes:
    """A repository archive as a forge serves it: everything under one "<repo>-<sha>" folder."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr("repo-sha/" + name, text)
    return buf.getvalue()


class TwoClients:
    """Mixin for a TestCase: ``self.data`` holds the shared data folder, ``self.classic`` and ``self.forever`` the games."""

    def make_clients(self):
        self.box = tempfile.mkdtemp(prefix="equ-two-")
        self.addCleanup(shutil.rmtree, self.box, True)
        saved = (config.CONFIG_FILE, config.BACKUP_DIR, config.STATE_DIR, clients._active, clients._base, clients._kept)
        self.addCleanup(self._put_back, saved)
        config.BACKUP_DIR = os.path.join(self.box, "data", "backups")
        config.STATE_DIR = os.path.join(self.box, "data", "state")
        self.data = os.path.join(self.box, "data")
        self.root = os.path.join(self.box, "Games", "WoW Forever")
        self.classic = classic_install(os.path.join(self.box, "Games", "OctoWoW"))
        self.forever = forever_install(self.root)
        write(os.path.join(self.data, "config.json"), json.dumps({**CLASSIC_CONFIG, "out_dir": self.classic}, indent=2))
        write(os.path.join(self.data, "settings.json"),
              json.dumps({"_schema": 1, "imported_from_2x": True, "skin": "turtle-wow", "game_dir": self.classic}))

    @staticmethod
    def _put_back(saved):
        (config.CONFIG_FILE, config.BACKUP_DIR, config.STATE_DIR, clients._active, clients._base, clients._kept) = saved

    @property
    def forever_config(self):
        return os.path.join(self.data, "clients", "forever", "config.json")


def fake_connector(script: str):
    """A stand-in for ``platforms.spawn_windowless`` that runs ``script`` (Python) in the connector's place and records how it
    was called: ``calls`` holds (argv, keywords)."""
    import subprocess
    calls = []

    def spawn(argv, **kw):
        calls.append((list(argv), kw))
        return subprocess.Popen([sys.executable, "-c", script, *argv[1:]], cwd=kw["cwd"], stdin=kw["stdin"], stdout=kw["stdout"],
                                stderr=kw["stderr"])
    spawn.calls = calls
    return spawn
