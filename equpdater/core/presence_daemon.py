"""Presence while the game runs and the launcher window is closed. Qt-free; no window, no animation, no news.

When the player closes EqUpdater while WoW.exe is still running, the launcher starts this program and exits. It keeps
the one WebSocket to the social service up and reports what the game is doing (in the game, and the realm when it can
be told reliably), so friends do not see the player drop to Offline in the middle of a session. Then it goes away:

=========================  ==============================================================================
the daemon stops when      why
=========================  ==============================================================================
WoW.exe is no longer there  nothing left to report: the account is Offline
EqUpdater is opened again   the launcher takes the connection over (a new connection replaces the old one)
the player signed out       presence is published only for a signed-in player
the session was rejected    the service no longer knows the sign-in
=========================  ==============================================================================

One daemon at a time (an operating-system file lock, released by the system if the process dies). It is not a
Windows service, does not start with Windows, does not touch the game process or its memory (the same read-only
process and connection list the launcher uses) and runs only while the game does. A player who chose Invisible stays
invisible: the chosen status is read from the same settings and published unchanged.

    python -m equpdater.core.presence_daemon            (a packaged build: EqUpdater3.exe --presence-daemon)
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

from .. import branding, platforms
from . import clients, discord_presence, gamewatch, settings as core_settings
from .single import SingleInstance

POLL_S = 3.0                      # how often the game and the launcher are looked at: a process list, nothing else
START_WAIT_S = 10.0              # how long a fresh daemon waits for the closing launcher to let go
LOCK_NAME = "presence.lock"
HANDOFF_ENV = "EQU3_HANDOFF"      # set by the launcher that is closing: connect now, the launcher's connection is replaced, friends see no gap
CONNECTED = "presence.connected"  # touched once the first connection is up, so the closing launcher knows it may let go
LAUNCHER_LOCK = "instance.lock"   # held by the launcher window for as long as it is open (core/single.py)


def launcher_running(data_dir: str) -> bool:
    """Is the launcher window open for this data folder? Asked by trying to take its lock."""
    probe = SingleInstance(data_dir, LAUNCHER_LOCK)
    if probe.acquire(wait=0.0):
        probe.release()
        return False
    return True


def daemon_running(data_dir: str) -> bool:
    probe = SingleInstance(data_dir, LOCK_NAME)
    if probe.acquire(wait=0.0):
        probe.release()
        return False
    return True


def build(data_dir: str):
    """The same Qt-free social stack the launcher uses, over the same settings, credentials and friends cache."""
    from . import account as _account, credstore, devsocial, octobot_account, presence as _presence, realms as _realms
    from .friends import FriendBook
    from .server import http_fetch
    from .social_service import SocialService
    settings = core_settings.open_settings(data_dir)
    social_store = core_settings.open_social_store(data_dir)
    # the same choice as the launcher's (qtui/main.py): real accounts, else a development backend named by hand
    accounts_url = octobot_account.accounts_url()
    test_url = devsocial.backend_url()
    if not accounts_url and not test_url:
        return None
    cred_store = credstore.open_store()
    realm_list = _realms.RealmList(social_store, fetch=http_fetch)
    book = FriendBook(social_store, realms=realm_list.ids)
    backend = devsocial.Backend(accounts_url or test_url)
    auth = (_account.OAuthProvider(octobot_account.provider_config(accounts_url)) if accounts_url
            else devsocial.DevAuthProvider(backend, devsocial.Vault(cred_store, branding.profile())))
    provider = devsocial.DevPresenceProvider(backend, book)
    account = _account.AccountService(auth, cred_store, settings)
    presence = _presence.PresenceService(book, provider, account)
    provider.on_friends = book.sync_from
    provider.attach(presence, account.valid_access)
    rejected = []
    provider.on_rejected = lambda why: rejected.append(why)
    activity = gamewatch.make_source(lambda: settings.get("game_dir") or "", realm_list.all,
                                     known_path=os.path.join(data_dir, "realm_endpoints.json"))
    from .idle import system_idle_seconds
    service = SocialService(settings, book, presence, account, realm_list, activity=activity, idle=system_idle_seconds)
    return settings, account, provider, service, rejected


def build_discord(data_dir: str, settings):
    from . import realms as _realms
    realm_list = _realms.RealmList(core_settings.open_social_store(data_dir))         # the cached list: no fetch
    return discord_presence.create(data_dir, settings, realm_list.all, who="background")     # logs to presence.log itself


def wait_connected(data_dir: str, timeout: float = 8.0, sleep=time.sleep, clock=time.monotonic) -> bool:
    """The closing launcher waits (briefly) until the background process says its connection is up, then closes its own: the service
    sees the new connection replace the old one, never a gap."""
    path = os.path.join(data_dir, CONNECTED)
    end = clock() + timeout
    while clock() < end:
        if os.path.exists(path):
            return True
        sleep(0.1)
    return os.path.exists(path)


def _await_link(provider, timeout: float = START_WAIT_S, sleep=time.sleep, clock=time.monotonic) -> bool:
    """Is the live connection up (within ``timeout``)? A provider with no live link has nothing to wait for."""
    end = clock() + timeout
    while True:
        link = getattr(provider, "link", None)
        if link is None or link.connected:
            return True
        if clock() >= end:
            return False
        sleep(0.05)


LOG_NAME = discord_presence.LOG_NAME


def _log(data_dir: str, text: str) -> None:
    """One line in ``<data>/logs/presence.log`` (kept small): the background process has no window, so this is how a problem is found."""
    discord_presence.write_log(data_dir, text)


def _marker(data_dir: str, on: bool) -> None:
    path = os.path.join(data_dir, CONNECTED)
    try:
        if on:
            with open(path, "w"):
                pass
        elif os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def run(data_dir: str | None = None, *, poll=POLL_S, sleep=time.sleep, max_loops=None, stack=None,
        game_running=gamewatch.game_running, launcher_open=launcher_running, handoff=None, discord=None) -> int:
    """Report presence until the game closes or the launcher opens; also stops once there is nobody to tell (signed out
    and Share Discord Status off). Returns 0.

    ``handoff`` (default: ``EQU3_HANDOFF=1`` in the environment, set by the launcher that started this): the launcher is closing on
    purpose, so connect at once instead of waiting for it to finish. The service lets the newest connection replace the old one and the
    new one starts with what friends were already told, so the player never blinks Offline."""
    data_dir = data_dir or core_settings.data_dir()
    if handoff is None:
        handoff = os.environ.get(HANDOFF_ENV) == "1"
    lock = SingleInstance(data_dir, LOCK_NAME)
    if not lock.acquire(wait=0.0):
        return 0                                                          # one is already running: never two
    _marker(data_dir, False)
    _log(data_dir, "started (hand-over)" if handoff else "started")
    try:
        built = stack or build(data_dir)
        if built is None:
            settings, account, provider, service, rejected = core_settings.open_settings(data_dir), None, None, None, []
        else:
            settings, account, provider, service, rejected = built
        sharing = bool(settings.get(discord_presence.SETTING))
        if built is None and not sharing:
            _log(data_dir, "no social service is configured: nothing to report")
            return 0
        game_dir = settings.get("game_dir") or ""
        social = False
        if handoff:
            if not game_running(game_dir):
                _log(data_dir, "the game is not running: nothing to report")
                return 0
            if account is not None:
                account.restore()
                social = account.state == "signed_in"
            if not social and not sharing:
                _log(data_dir, "not signed in: nothing is reported")
                return 0
        if social:
            service.refresh_activity()                                    # first: the connection must open with the true state
            service.sync_link()                                           # connect now: this replaces the launcher's connection
            service.publish()
            # sync_link only *starts* the connection. Saying "connected" before it is up let the launcher close its own
            # first, and friends saw Offline for a moment.
            if _await_link(provider):
                _marker(data_dir, True)
                _log(data_dir, "connected: the launcher's connection is replaced")
            else:
                _log(data_dir, "not connected yet: still trying")
        # The launcher that started this is still finishing (it releases its lock a moment after it spawns us).
        for _ in range(int(START_WAIT_S / 0.3)):
            if not launcher_open(data_dir):
                break
            sleep(0.3)
        if not game_running(game_dir) or launcher_open(data_dir):
            if social:
                try:
                    provider.ensure_link(False)
                except Exception:                                         # noqa: BLE001
                    pass
            return 0
        if not handoff and account is not None:
            account.restore()
            social = account.state == "signed_in"
        if not social and not sharing:
            return 0                                                      # nothing to report to anyone
        if sharing and discord is None:
            discord = build_discord(data_dir, settings)
        loops = 0
        try:
            while True:
                if launcher_open(data_dir) or not game_running(game_dir):
                    break
                if social and (rejected or account.state != "signed_in"):
                    social = False
                    provider.ensure_link(False)
                if not social and not sharing:
                    break
                if social:
                    service.refresh_activity()
                    service.check_idle()                                  # Away still applies with the window closed
                    service.sync_link()
                    service.publish()
                if sharing:
                    discord.tick()
                loops += 1
                if max_loops is not None and loops >= max_loops:
                    break
                sleep(poll)
        finally:
            if sharing:
                discord.clear()
            try:
                if provider is not None:
                    provider.ensure_link(False)                           # the connection ends with the game
            except Exception:                                             # noqa: BLE001
                pass
        return 0
    finally:
        _log(data_dir, "stopped")
        _marker(data_dir, False)
        lock.release()


def command() -> list:
    """How to start this program again, detached (a packaged build is its own executable)."""
    if getattr(sys, "frozen", False):
        # an AppImage's own files are unmounted when the launcher exits: start the image itself, not the binary inside it
        image = os.environ.get("APPIMAGE", "") if os.name != "nt" else ""
        return [image or sys.executable, "--presence-daemon"]
    exe = sys.executable
    if os.name == "nt" and exe.lower().endswith("python.exe"):
        pyw = exe[:-len("python.exe")] + "pythonw.exe"
        exe = pyw if os.path.exists(pyw) else exe
    return [exe, "-m", "equpdater.core.presence_daemon"]


def spawn(data_dir: str, popen=subprocess.Popen) -> bool:
    """Called as the launcher closes: start the background process if there is one to start, never a second.
    Returns whether a process was started."""
    if daemon_running(data_dir):
        return False
    kw = {}
    if os.name == "nt":
        kw = windowless_kwargs()
    else:
        kw["start_new_session"] = True
    env = dict(os.environ)
    # Name the data folder only when it is not the normal one: EQU3_DATA_DIR also changes which saved sign-in is read
    # (branding.profile), so naming the normal folder left the background process "not signed in".
    if os.path.normcase(os.path.abspath(data_dir)) != os.path.normcase(os.path.abspath(core_settings.data_dir())):
        env["EQU3_DATA_DIR"] = data_dir
    env[HANDOFF_ENV] = "1"
    env[clients.ENV] = clients.active().id         # the game that is running now, whichever client is chosen by the time it looks
    for attempt in (0, 1):
        try:
            popen(command(), cwd=os.path.expanduser("~"), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, close_fds=True, **kw)
            return True
        except OSError as e:
            if attempt == 0 and os.name == "nt" and getattr(e, "winerror", None) == 5:     # a job that forbids breaking away: once more without
                kw = windowless_kwargs(breakaway=False)
                continue
            return False
    return False


def windowless_kwargs(breakaway: bool = True) -> dict:
    """No window of any kind, now or later (the shared rule: platforms.windowless_popen_kwargs)."""
    return platforms.windowless_popen_kwargs(breakaway)


def handoff(data_dir: str, settings, account, game_running=gamewatch.game_running, spawner=spawn) -> bool:
    """The launcher is closing: keep presence going only if there is something to report (a running game, and a
    signed-in player or Share Discord Status). Returns whether the background process was started."""
    signed_in = account is not None and account.state == "signed_in"
    if not signed_in and not settings.get(discord_presence.SETTING):
        return False
    if not game_running(settings.get("game_dir") or ""):
        return False
    return spawner(data_dir)


def main() -> int:
    """The program: the client named by the launcher that started this (its game is the one running), then ``run``."""
    data_dir = os.environ.get("EQU3_DATA_DIR") or None
    clients.activate(data_dir, os.environ.get(clients.ENV))
    return run(data_dir)


if __name__ == "__main__":
    sys.exit(main())
