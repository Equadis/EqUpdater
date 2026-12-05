"""Share Discord Status: what is shown, when, and by whom. Qt-free.

Off unless the player turns it on. Independent of any EqUpdater account. Shown only while the game runs: "OctoWoW", the
realm's type and name when the realm is known (never guessed), and the time the game has been running. Nothing about the
character, the place or the account.

The launcher drives this on a small thread of its own; while the launcher is closed the background presence process
(core/presence_daemon.py) calls ``tick``. ``discord.lock`` is held by whichever of them has the connection, so there is
never more than one.
"""

from __future__ import annotations

import os
import threading
import time

from . import discord_rpc, gamewatch
from .single import SingleInstance

CLIENT_ID = "1578368333818892288"
#: the application's own icon (the OctoWoW logo). The application has no Rich Presence art assets; Discord accepts an address.
IMAGE = "https://cdn.discordapp.com/app-icons/1578368333818892288/5c842c215fe1dc06630b1bfffae772a0.png?size=512"
REALMS = {"cthun": ("Hardcore", "C'Thun"), "nzoth": ("PvE", "N'Zoth"), "yshaarj": ("PvP", "Y'Shaarj")}
SETTING = "discord_share"
LOCK_NAME = "discord.lock"
POLL_S = 3.0
BACKOFF_S = (5.0, 10.0, 20.0, 40.0, 60.0)


def allowed(settings) -> bool:
    """On, and not hidden: a signed-in player who chose Invisible shares nothing. Read from the saved settings, so it holds
    from the first moment, before the account has been restored."""
    if not settings.get(SETTING):
        return False
    return not (settings.get("own_status") == "invisible" and settings.get("account_username"))


def activity_for(realm: str, started: float) -> dict:
    out = {"timestamps": {"start": int(started)}, "assets": {"large_image": IMAGE, "large_text": "OctoWoW"}}
    if realm in REALMS:
        out["details"] = " · ".join(REALMS[realm])
    return out


class DiscordPresence:
    def __init__(self, data_dir: str, settings, source, *, connect=discord_rpc.connect,
                 started_at=gamewatch.game_started_at, clock=time.monotonic, now=time.time, log=lambda text: None):
        self.settings, self.source = settings, source
        self.connect, self.started_at, self.clock, self.now, self.log = connect, started_at, clock, now, log
        self.lock = SingleInstance(data_dir, LOCK_NAME)
        self.conn = None
        self.sent = None
        self.first_seen = None                  # only for a system that cannot say when the game process started
        self.failures = 0
        self.retry_at = 0.0
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._mutex = threading.RLock()

    def tick(self) -> None:
        """One look: connect, update, or clear. Never raises."""
        with self._mutex:
            try:
                self._tick()
            except Exception as e:                                       # noqa: BLE001 - an optional extra
                self._fail(e)

    def _tick(self) -> None:
        if not allowed(self.settings):
            self.clear()
            return
        seen = self.source.read()
        if seen.kind != gamewatch.IN_GAME:
            self.first_seen = None
            self.clear()
            return
        started = self.started_at(self.settings.get("game_dir") or "")
        if started is None:
            self.first_seen = self.first_seen or self.now()
            started = self.first_seen
        if self.conn is None:
            if self.clock() < self.retry_at or not self.lock.acquire(wait=0.0):
                return
            self.conn = self.connect(CLIENT_ID)
            self.sent = None
        wanted = activity_for(seen.realm, started)
        if not allowed(self.settings):                                   # chosen while we were looking
            self.clear()
            return
        if wanted != self.sent:
            self.conn.set_activity(wanted)
            self.sent = wanted
        else:
            self.conn.ping()
        self.failures = 0

    def clear(self) -> None:
        """Remove the activity and let the connection go."""
        with self._mutex:
            if self.conn is not None:
                try:
                    if self.sent is not None:
                        self.conn.set_activity(None)
                except Exception:                                        # noqa: BLE001 - closing removes it anyway
                    pass
            self._drop()
            self.failures, self.retry_at = 0, 0.0

    def _drop(self) -> None:
        if self.conn is not None:
            self.conn.close()
        self.conn, self.sent = None, None
        self.lock.release()

    def _fail(self, error) -> None:
        self._drop()
        if not self.failures:                                            # once, not on every retry
            self.log(f"Discord: {error}")
        self.retry_at = self.clock() + BACKOFF_S[min(self.failures, len(BACKOFF_S) - 1)]
        self.failures += 1

    # -- the launcher's thread ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="discord-presence", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            self.tick()
            self._wake.wait(POLL_S)
        self.clear()

    def poke(self) -> None:
        """A setting or the status changed: act now."""
        self._wake.set()

    def stop(self, timeout: float = 5.0) -> None:
        thread, self._thread = self._thread, None
        self._stop.set()
        self._wake.set()
        if thread is not None:
            thread.join(timeout)


def create(data_dir: str, settings, realms, **kw) -> DiscordPresence:
    """With its own read of the machine (the same detection the friends list uses, including mods/OctoLogin.log)."""
    source = gamewatch.make_source(lambda: settings.get("game_dir") or "", realms,
                                   known_path=os.path.join(data_dir, "realm_endpoints.json"))
    return DiscordPresence(data_dir, settings, source, **kw)
