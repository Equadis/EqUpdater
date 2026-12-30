"""The game clients EqUpdater can look after, and which one this run looks after. Qt-free.

EqUpdater serves two installs of World of Warcraft: OctoWoW's 1.12 client, and WoW: Forever. They have nothing in common but
the player. A ``ClientProfile`` says what is true of one of them: its name, its program, and the ``features`` the rest of
EqUpdater may offer for it. Services and the interface ask ``active().has("mods")``; none of them asks *which* client it is.
What a client *does* differently (finding an install, checking a folder, PLAY) is the ``ops`` module of its profile:
``client_classic`` and ``forever`` answer the same questions.

**One client per run.** ``activate`` is called once, first, by a 3.x entry point (``qtui.main.build``, the background process)
and picks the client the player chose last. Switching saves the choice and starts EqUpdater again, so nothing of one client
can still be in memory, or on a worker, while the other is on screen.

**Where a client's own state lives** is decided here and nowhere else. ``config.CONFIG_FILE``, ``config.BACKUP_DIR`` and
``config.STATE_DIR`` are the only way to a client's records, and ``activate`` points all three at the client's folder:

* 1.12 keeps the files it always had, where they always were. It is not moved, copied or rewritten.
* any other client: ``<data>/clients/<id>/``.

Everything that is about the player (account, friends, chat, skins, fonts, language, launcher preferences) is not here: it
stays in ``<data>/settings.json`` and beside it, one copy for both. ``docs/v3/CLIENTS.md`` lists every file.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass

from .. import branding, config
from .forever_addons import ADDONS as FOREVER_ADDONS

#: Every feature a client can have. ``has`` refuses a name that is not here, so a typing mistake cannot hide a page.
FEATURES = frozenset({
    "mods",               # DLL mods and dlls.txt
    "mpq",                # MPQ patches
    "tweaks",             # the Tweaks page; its rows come from the ops module's tweaks_service
    "game_language",      # the game's language, patched into the program (1.12)
    "client_update",      # game files fetched and checked by EqUpdater
    "addon_catalogue",    # OctoWoW's addon list, the recommended addons and their fixes
    "cloud_sync",         # the cloud copy of an install (its format describes the 1.12 client)
    "diagnostics",        # Game Diagnostics and the troubleshooting tools
    "display",            # which monitor's resolutions the game lists
    "splash",             # the season's loading screens
    "wdb",                # clearing the game's WDB cache
    "runner",             # the Linux launch command (Wine, UMU, Proton)
    "archive",            # putting a downloaded game archive in place
    "realm",              # telling which realm the player is on
})


def _classic_ops():
    from . import client_classic
    return client_classic


def _forever_ops():
    from . import forever
    return forever


@dataclass(frozen=True)
class ClientProfile:
    id: str
    label: str                    # on the switch in the header: a name, never translated
    exe: str                      # the program that is running while the game runs
    features: frozenset
    load_ops: Callable            # -> the module that finds, checks and starts this client (imported when first needed)
    folder: str = ""              # its folder under <data>; "" = the paths EqUpdater has always used (1.12)
    interface: str = ""           # the Interface number of its addons; "" = not known, so never warned about
    toc_flavours: bool = False    # it loads <addon>_<flavour>.toc files (any modern client)
    release_addons: tuple = ()    # the addons offered from their GitHub releases (core/addon_releases.py)

    def __post_init__(self):
        unknown = self.features - FEATURES
        if unknown:
            raise ValueError(f"unknown features: {sorted(unknown)}")

    def has(self, feature: str) -> bool:
        if feature not in FEATURES:
            raise KeyError(feature)
        return feature in self.features

    @property
    def ops(self):
        return self.load_ops()


CLASSIC = ClientProfile("classic", "1.12", "WoW.exe", FEATURES, _classic_ops, interface="11200")
FOREVER = ClientProfile("forever", "Forever", "Wow.exe", frozenset({"tweaks"}), _forever_ops, folder=os.path.join("clients", "forever"),
                        toc_flavours=True, release_addons=FOREVER_ADDONS)
ALL = (CLASSIC, FOREVER)

#: The key in the shared settings file.
SETTING = "active_client"
#: Names the client of a background process that outlives a switch (core/presence_daemon.py).
ENV = "EQU3_CLIENT"

_active = CLASSIC
_base: str | None = None          # the data folder of this run; None until ``activate`` (2.x, and tests of single services)
_kept: tuple | None = None        # config's own paths while another client's are in place


def get(client_id) -> ClientProfile:
    """The profile with this id; 1.12 for an id that is not known (an older or damaged settings file)."""
    return next((c for c in ALL if c.id == client_id), CLASSIC)


def active() -> ClientProfile:
    return _active


def other() -> ClientProfile:
    return FOREVER if _active is CLASSIC else CLASSIC


def _saved(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, "settings.json"), encoding="utf-8") as f:
            found = json.load(f)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def saved_id(data_dir: str) -> str:
    """The client chosen last, as it stands on disk (settings are not open yet when this is asked)."""
    return get(_saved(data_dir).get(SETTING)).id


def activate(data_dir: str | None = None, client_id: str | None = None) -> ClientProfile:
    """Make one client the client of this process. ``data_dir`` is EQU3_DATA_DIR (or None for a normal install)."""
    global _active, _base, _kept
    if _kept is not None:                                       # only in tests: a run never changes its client
        config.CONFIG_FILE, config.BACKUP_DIR, config.STATE_DIR = _kept
        _kept = None
    if data_dir:                                                # an isolated instance has its own copy of the 1.12 records too
        config.CONFIG_FILE = os.path.join(data_dir, "config.json")
    _base = data_dir or os.path.join(branding.app_data_dir(), "v3")
    _active = get(client_id or saved_id(_base))
    if _active.folder:
        _kept = (config.CONFIG_FILE, config.BACKUP_DIR, config.STATE_DIR)
        root = os.path.join(_base, _active.folder)
        config.CONFIG_FILE = os.path.join(root, "config.json")
        config.BACKUP_DIR = os.path.join(root, "backups")
        config.STATE_DIR = root
    return _active


def config_file(client: ClientProfile) -> str:
    """Where ``client`` keeps its records, active or not. For reading: only the active client's are ever written."""
    if client is _active:
        return config.CONFIG_FILE
    if client.folder:
        return os.path.join(_base or os.path.join(branding.app_data_dir(), "v3"), client.folder, "config.json")
    return _kept[0] if _kept else config.CONFIG_FILE


# -- two installs never share a folder ------------------------------------------------------------------------------

def _real(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def overlaps(a: str, b: str) -> bool:
    """Is one folder the other, inside it, or around it? Links and spelling are resolved first."""
    a, b = _real(a), _real(b)
    try:
        return os.path.commonpath([a, b]) in (a, b)
    except ValueError:                                          # different drives
        return False


def folder_of(client: ClientProfile) -> str:
    """The game folder ``client`` is set to, as it stands on disk; "" when none was chosen."""
    chosen = config.load_config(config_file(client)).get("out_dir")
    if not chosen and not client.folder:                        # 1.12 also remembers it in the shared file (core/settings.py)
        chosen = _saved(_base or "").get("game_dir")
    return chosen if isinstance(chosen, str) else ""


def owner_of(path: str) -> ClientProfile | None:
    """The other client, when making ``path`` the active client's game folder would touch that client's install: the one it is
    set to, or one it simply recognises there."""
    if _base is None:
        return None
    us, them = active(), other()
    theirs = folder_of(them)
    if theirs and overlaps(us.ops.claimed_folder(path), them.ops.claimed_folder(theirs)):
        return them
    return them if them.ops.recognises(path) and not us.ops.recognises(path) else None
