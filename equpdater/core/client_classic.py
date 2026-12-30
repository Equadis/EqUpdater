"""OctoWoW's 1.12 client, as ``core/clients.py`` asks about it. Qt-free.

Nothing is decided here: this names, under the names every client module uses, the functions EqUpdater has always used for
the 1.12 client. ``core/forever.py`` answers the same questions for the other client.
"""

from __future__ import annotations

import os

from .. import gamepaths, platforms
from . import forever, install

STATE_NAMES = install.STATE_NAMES
FOLDER_EXAMPLE = "C:\\Games\\OctoWoW"


def find_installs() -> list:
    """Every folder on this computer that looks like this client (``install.Candidate``), best first."""
    return install.find_installs()


def inspect_folder(path: str):
    """What is in ``path``, without changing it (an ``install.Candidate``; its path is the game folder)."""
    return install.inspect_folder(path)


def game_folder(path: str) -> str:
    """The game folder a chosen folder stands for, or "" when it cannot be one. 1.12 takes the folder as it is: a game that
    is still to be put there has always been allowed."""
    return path


def recognises(path: str) -> bool:
    """Is there an install of this client in ``path``?"""
    return not forever.recognises(path) and os.path.isfile(gamepaths.game_path(path, platforms.GAME_EXE))


def claimed_folder(game_dir: str) -> str:
    """The whole of what an install at ``game_dir`` owns on disk."""
    return game_dir


def launch_options(game_dir: str) -> list:
    """What PLAY can start there, by the names shown in its menu."""
    return platforms.launch_options(game_dir)


def in_use(game_dir: str) -> bool:
    """Is the game running from this folder?"""
    from .tweaks import client_exe_locked
    return bool(client_exe_locked(game_dir))


def host_class():
    from .ops_host import OpsHost
    return OpsHost


def tweaks_service(settings, tasks):
    from .tweaks_service import TweaksService
    return TweaksService(settings, tasks)
