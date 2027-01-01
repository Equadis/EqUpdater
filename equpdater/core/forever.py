"""The WoW: Forever client, as ``core/clients.py`` asks about it. Qt-free.

OctoLauncher installs, updates and repairs this client. EqUpdater finds the install, starts it and looks after its addons,
and changes nothing else in it. The install, as OctoLauncher lays it out (read from OctoLauncher; no client was at hand when
this was written, see ``docs/v3/CLIENTS.md``)::

    <root>/.octo-forever               marks the folder as this client's
    <root>/_piece/svptr-install.exe    OctoLauncher's connector
    <root>/<game folder>/Wow.exe       the game; usually _forever_
    <root>/<game folder>/Interface/AddOns, WTF

Windows cannot tell ``Wow.exe`` from 1.12's ``WoW.exe``, so the marker, not the program's name, says which client a folder
holds (``recognises``, which the 1.12 client asks too).

"The game folder" everywhere else in EqUpdater is ``<root>/<game folder>``: the one that holds the program and
``Interface``. The install *owns* the whole of ``<root>``.

**The game program is never started directly.** The connector checks the client and starts it itself; started any other way
the client does not reach OctoWoW. If the connector refuses, its reason is shown and nothing else is tried.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading

from .. import config, octolauncher, platforms
from ..i18n import N_, tr
from . import install
from .ops_host import OpsHost

NAME = "WoW: Forever"
EXE = "Wow.exe"
MARKER = ".octo-forever"
PIECE_DIR = "_piece"
CONNECTOR = "svptr-install.exe"
DEFAULT_GAME_FOLDER = "_forever_"
STATE_FILE = "forever-beta.json"             # OctoLauncher's own notes on this client, beside its settings.json
FOLDER_NAME = re.compile(r"[\w.-]+")         # one plain folder name: what is read from another program's file is not a path
LAUNCH_TIMEOUT_S = 180
LAUNCH_LOG = "last-launch.log"
FOLDER_EXAMPLE = "C:\\Games\\WoW Forever"

STATE_NAMES = {
    "complete": N_("Ready to play: the game and its connector are here"),
    "unfinished": N_("The game is here, but its connector is missing. OctoLauncher can repair it."),
    "incomplete": N_("No game here: this is not a WoW: Forever folder"),
}


# -- where it is ------------------------------------------------------------------------------------------------------

def _plain_name(name) -> bool:
    return isinstance(name, str) and name not in (".", "..") and bool(FOLDER_NAME.fullmatch(name))


def launcher_state() -> dict:
    """{"installDir", "gameFolder"} as OctoLauncher last saved them, or {}. Read only, and only these two."""
    settings = octolauncher.settings_path()
    if not settings:
        return {}
    try:
        with open(os.path.join(os.path.dirname(settings), STATE_FILE), encoding="utf-8") as f:
            data = json.load(f)
        root, folder = data.get("installDir"), data.get("gameFolder")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(root, str) or not root.strip():
        return {}
    return {"installDir": root, "gameFolder": folder if _plain_name(folder) else DEFAULT_GAME_FOLDER}


def _is_game_folder(path: str) -> bool:
    return (os.path.isfile(os.path.join(path, EXE))
            and os.path.exists(os.path.join(os.path.dirname(os.path.abspath(path)), MARKER)))


def game_folder(path: str) -> str:
    """The game folder that ``path`` stands for: itself, or the one inside it when ``path`` is the install's root. "" when
    there is no install."""
    if not path:
        return ""
    path = os.path.normpath(path)
    if _is_game_folder(path):
        return path
    if not os.path.exists(os.path.join(path, MARKER)):
        return ""
    names = [DEFAULT_GAME_FOLDER]
    try:
        names += sorted(n for n in os.listdir(path) if _plain_name(n) and n != DEFAULT_GAME_FOLDER)
    except OSError:
        return ""
    saved = launcher_state()
    if saved and os.path.normcase(os.path.normpath(saved["installDir"])) == os.path.normcase(path):
        names.insert(0, saved["gameFolder"])
    return next((os.path.join(path, n) for n in names if _is_game_folder(os.path.join(path, n))), "")


def recognises(path: str) -> bool:
    """Is ``path`` an install, or a folder inside one?"""
    if game_folder(path):
        return True
    here = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(here, MARKER)):
            return True
        up = os.path.dirname(here)
        if up == here:
            return False
        here = up


def claimed_folder(game_dir: str) -> str:
    """The root: the connector and the marker beside the game folder belong to the install too."""
    return os.path.dirname(os.path.abspath(game_dir))


def connector(game_dir: str) -> str:
    return os.path.join(claimed_folder(game_dir), PIECE_DIR, CONNECTOR)


def inspect_folder(path: str, source: str = "scan") -> install.Candidate:
    game = game_folder(path)
    if not game:
        return install.Candidate(os.path.normpath(path), source, "incomplete", [tr("{file} not found", file=EXE)])
    ready = os.path.isfile(connector(game))
    return install.Candidate(game, source, "complete" if ready else "unfinished", [tr("{file} found", file=EXE)])


def _common_places() -> list:
    home = os.path.expanduser("~")
    roots = [os.path.join(home, "Games")]
    if os.name == "nt":
        roots += [f"{drive}:\\Games" for drive in "CDE"] + [f"{drive}:\\" for drive in "CDE"]
    return [os.path.join(r, n) for r in roots for n in ("WoW Forever", "OctoWoW Forever", "Forever")]


def find_installs(places: list | None = None) -> list:
    """The folder EqUpdater already uses for this client, the one OctoLauncher names, then usual places. Only real installs
    are listed; nothing is changed by looking."""
    named = [(config.load_config().get("out_dir"), "equpdater"), (launcher_state().get("installDir"), "octolauncher")]
    named += [(p, "common") for p in (_common_places() if places is None else places)]
    seen, out = set(), []
    for path, source in named:
        game = game_folder(path) if path else ""
        key = os.path.normcase(game)
        if game and key not in seen:
            seen.add(key)
            out.append(inspect_folder(game, source))
    out.sort(key=lambda c: c.state != "complete")
    return out


# -- PLAY ---------------------------------------------------------------------------------------------------------------

def play_problem(game_dir: str) -> str:
    """Why PLAY cannot work here, for the status line; "" when it can."""
    if not game_dir or not _is_game_folder(game_dir):
        return tr("{game} was not found. OctoLauncher installs it.", game=NAME)
    if not platforms.WINDOWS:
        return tr("{game} can only be played on Windows for now.", game=NAME)
    if not os.path.isfile(connector(game_dir)):
        return tr("The connector is missing. Repair the game in OctoLauncher.")
    return ""


def launch_options(game_dir: str) -> list:
    return [] if play_problem(game_dir) else [NAME]


def in_use(game_dir: str) -> bool:
    """Is the game running from this folder? Asked of the process list: this client can live where a player has no right to
    write, and there a file that cannot be written says nothing."""
    from . import gamewatch
    if platforms.WINDOWS:
        return gamewatch.windows_process_in(game_dir, EXE)
    return platforms.game_process_running(game_dir, names=(EXE.lower(),))


def refusal(output: str) -> str:
    """The connector's own reason for not starting the game, or ""."""
    m = re.search(r"^svptr: (?:REFUSED|VERIFY FAILED): (.+)$", output, re.M)
    return m.group(1).strip()[:300] if m else ""


def start(game_dir: str, log_path: str, *, spawn=platforms.spawn_windowless, timeout: float = LAUNCH_TIMEOUT_S):
    """Have the connector check and start the game. Blocks until the connector is done: (its process, "" or why it failed).

    Its output goes to a file, not a pipe: the game inherits the handle and would hold a pipe open for as long as it runs."""
    exe = connector(game_dir)
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "wb") as sink:
        with platforms.external_dll_search():
            proc = spawn([exe, "launch", game_dir], cwd=os.path.dirname(exe), env=platforms.child_env(),
                         stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT)
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()                                                # the connector only, which this started; never the game
        proc.wait()
        return proc, tr("The connector did not answer.")
    with open(log_path, encoding="utf-8", errors="replace") as f:
        output = f.read()
    why = refusal(output)
    if why or code != 0:
        return proc, why or tr("The connector stopped with exit code {code}.", code=code)
    return proc, ""


class ForeverHost(OpsHost):
    """The operations host for this client: addons work as they always have; there are no mods, and PLAY goes through the
    connector."""

    def _launch_target(self, client_dir: str) -> str | None:
        return next(iter(launch_options(client_dir)), None)

    def _not_ready_text(self, client_dir: str) -> str:
        return play_problem(client_dir)

    def _launch_game(self, diagnostic: bool = False):
        client_dir = self._game_path.get().strip()
        problem = play_problem(client_dir)
        if not problem and in_use(client_dir):
            problem = tr("The game is already running.")
        if problem:
            self._launch_failed(problem, f"Not launched: {problem}\n")
            return
        self._set_btn_busy(tr("PLAY"))
        self._status_var.set(tr("Launching…"))

        def work():
            log_path = os.path.join(config.STATE_DIR, LAUNCH_LOG)
            try:
                proc, why = start(client_dir, log_path)
            except OSError as e:
                proc, why = None, tr("{program} could not be started: {error}", program=CONNECTOR, error=e.strerror or e)

            def done():
                if why:
                    self._launch_failed(why, f"The connector did not start {NAME}: {why}\n  output: {log_path}\n")
                    return
                self._log_line(f"Launched {NAME} through OctoLauncher's connector.\n", "ok")
                self._after_game_starts(proc, client_dir)
                self.on_game_started(client_dir)
                self.after(5000, self._refresh_ready_state)
            self.after(0, done)
        threading.Thread(target=work, name="forever-launch", daemon=True).start()

    # -- what this client does not have ----------------------------------------------------------------
    def on_game_started(self, client_dir: str):
        """Replaced by whatever starts with the game (``core/eqvoice``)."""

    def _new_version_installed(self):
        """The version migrations repair 1.12 installs."""

    def _offer_av_exclusion(self):
        """Offered because antivirus programs take mods for viruses."""

    def _mod_plans(self) -> dict:
        return {}

    def _found_mods(self) -> list:
        return []


def host_class():
    return ForeverHost


def tweaks_service(settings, tasks):
    from .forever_tweaks import ForeverTweaksService
    return ForeverTweaksService(settings, tasks)
