"""The "game client update" state: when to check, what was found, and installing from the player's files. Qt-free.

The only network request is the manifest (``core/manifest.py``); its last copy is kept, so checking works offline.
Hashing is remembered per piece (``clientupdate.PieceCache``), so a check of an unchanged client costs a few dozen
``stat`` calls. ``stale()`` is that cheap test: it is what notices another launcher changing the client.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import threading
import time

from .. import gamepaths
from ..i18n import tr
from . import atomic, clientupdate as cu, manifest as manifest_mod, oplock
from . import tweaks as T
from .logsink import log

UNKNOWN, CHECKING, CURRENT, AVAILABLE, INSTALLING, ERROR = (
    "unknown", "checking", "current", "available", "installing", "error")
MANIFEST_TTL = 15 * 60
_installing: set = set()                     # game folders an installation is writing to, in this process


def _key(client_dir: str) -> str:
    return os.path.normcase(os.path.abspath(client_dir or ""))


def busy(client_dir: str) -> bool:
    return _key(client_dir) in _installing


def launch_block(client_dir: str) -> str:
    """Why the game must not be started right now, or "". An installation a crash cut short is undone here."""
    if busy(client_dir):
        return tr("A game client update is being installed. Wait for it to finish.")
    if client_dir and cu.pending_recovery(client_dir):
        try:
            with oplock.game_folder(client_dir, 0.5, "restoring an unfinished update"):
                for rel in cu.recover(client_dir):
                    log(f"Restored {rel} after an unfinished update.", "err")
        except (OSError, cu.UpdateError, oplock.GameFolderBusy) as exc:
            return tr("An unfinished game client update could not be undone: {error}", error=exc)
    return ""


class ClientUpdateService:
    def __init__(self, game_dir, data_dir: str, fetch=None, running=None, locked=None, base_path=None,
                 candidates=None, clock=time.time):
        self.game_dir = game_dir                      # callable
        self.data_dir = data_dir
        self._fetch = fetch or (lambda: manifest_mod.fetch_torrent()[0])
        self._running = running
        self._locked = locked or T.client_exe_locked
        self._base_path = base_path or (lambda: T.PRISTINE_WOW_PATH)
        self._candidates = candidates or self._default_candidates
        self.clock = clock
        self.state, self.message, self.report = UNKNOWN, "", None
        self.progress, self.step = 0.0, ""
        self.cancel = threading.Event()
        self.on_change = lambda: None
        self._manifest, self._fetched, self._stamp = None, 0.0, None
        self._lock = threading.Lock()                 # one check or installation at a time

    # -- small things ------------------------------------------------------------------------------------------------
    def _set(self, state=None, message=None):
        if state is not None:
            self.state = state
        if message is not None:
            self.message = message
        self.on_change()

    def _default_candidates(self):
        out = [self._base_path()]
        appdata = os.environ.get("APPDATA")
        if appdata:                                   # OctoLauncher's clean copy: read and verified, never trusted
            out.append(os.path.join(appdata, "octo-launcher", "base-WoW.exe"))
        rebuilt = self._rebuilt_base()
        return out + [rebuilt] if rebuilt else out

    def _rebuilt_base(self) -> str:
        """The installed WoW.exe with its tweaks taken out again, for a player who has no clean copy: without one a
        tweaked game always read as out of date. Like every candidate it counts only if it verifies."""
        folder = (self.game_dir() or "").strip()
        if not folder:
            return ""
        try:
            with open(gamepaths.game_path(folder, cu.GAME_EXE), "rb") as f:
                installed = f.read()
            data = T.stock_exe(installed)
            if data == installed:
                return ""
            path = os.path.join(self.data_dir, "client-update", "rebuilt-WoW.exe")
            if cu._stat(path) is None or open(path, "rb").read() != data:      # left alone when the same: it is hashed once
                atomic.write_bytes(path, data)
            return path
        except (OSError, struct.error):
            return ""

    def _file(self, name: str) -> str:
        key = __import__("hashlib").sha1(_key(self.game_dir()).encode("utf-8", "replace")).hexdigest()[:12]
        return os.path.join(self.data_dir, "client-update", key + "-" + name)

    def manifest(self, refresh: bool = False) -> cu.Manifest:
        path = os.path.join(self.data_dir, "client-update", "client.torrent")
        if self._manifest and not refresh and self.clock() - self._fetched < MANIFEST_TTL:
            return self._manifest
        try:
            raw = self._fetch()
            m = cu.parse_manifest(raw)
            atomic.write_bytes(path, raw)
            self._fetched = self.clock()
        except Exception as exc:                      # noqa: BLE001 - offline or a bad answer: use the last good one
            try:
                with open(path, "rb") as f:
                    m = cu.parse_manifest(f.read())
            except OSError:
                raise cu.UpdateError(tr("The client manifest could not be read: {error}", error=exc)) from exc
            log(f"Client manifest not refreshed, using the saved one: {exc}", "dim")
        self._manifest = m
        return m

    def _stats(self, folder: str, m: cu.Manifest):
        return (_key(folder), m.version, tuple(cu._stat(cu._path(folder, e.rel)) for e in m.files))

    def stale(self) -> bool:
        """Whether the client, the folder or the manifest changed since the last check. A few stat calls."""
        folder = (self.game_dir() or "").strip()
        if not folder or not os.path.isdir(folder):
            return False
        if self._manifest is None or self._stamp is None:
            return True
        return self._stamp != self._stats(folder, self._manifest)

    def fetch_due(self) -> bool:
        return self.clock() - self._fetched >= MANIFEST_TTL

    # -- checking ----------------------------------------------------------------------------------------------------
    def check(self, refresh: bool = False):
        """Compare the client with the manifest. Returns at once if a check or installation is already running."""
        folder = (self.game_dir() or "").strip()
        if not folder or not os.path.isfile(gamepaths.game_path(folder, cu.GAME_EXE)):
            self.report, self._stamp = None, None
            self._set(UNKNOWN, "")
            return None
        if not self._lock.acquire(blocking=False):
            return None
        try:
            return self._check(folder, refresh)
        finally:
            self._lock.release()

    def _check(self, folder: str, refresh: bool):
        before = self.state
        self.cancel.clear()
        self._set(CHECKING, tr("Checking the game client…"))
        try:
            launch = launch_block(folder)
            if launch:
                raise cu.UpdateError(launch)
            m = self.manifest(refresh)
            stamp = self._stats(folder, m)
            cache = cu.PieceCache(self._file("pieces.json"))

            def progress(done, total):
                self.progress = done / max(total, 1)
                self.on_change()
            report = cu.check(folder, m, cache, self._candidates(), self.cancel, progress)
            self._adopt_base(report)
            self._remember(folder, m, report)
        except cu.Cancelled:
            self._set(before if before != CHECKING else UNKNOWN, tr("Cancelled."))
            return None
        except Exception as exc:                      # noqa: BLE001 - shown to the player, with Check again
            log(f"Client update check failed: {exc}", "err")
            self._set(ERROR, str(exc))
            return None
        self.report, self._stamp, self.progress = report, stamp, 0.0
        if report.update_available:
            self._set(AVAILABLE, tr("Game client update available: {count} file(s).", count=len(report.files)))
        else:
            self._set(CURRENT, tr("The game client is up to date."))
        return report

    def _adopt_base(self, report: cu.Report):
        """Keep the clean WoW.exe tweaks are built from at the version that matches the manifest."""
        source, base = report.exe_base, self._base_path()
        if not source or os.path.normcase(source) == os.path.normcase(base):
            return
        with open(source, "rb") as f:
            data = f.read()
        if data[T._LOCALE_ASSERT_OFFSET:T._LOCALE_ASSERT_OFFSET + 1] != b"\xa1":
            return                                    # a patched copy is no base
        atomic.write_bytes(base, data)
        log("Refreshed the clean WoW.exe used for tweaks.", "dim")

    def _verified(self) -> dict:
        try:
            with open(self._file("verified.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _remember(self, folder, m, report):
        """The size and time of every file that matched, to tell an old official file from one the player changed."""
        seen = self._verified()
        for e in m.files:
            if cu.judged(e) and e.rel not in report.files:
                st = cu._stat(cu._path(folder, e.rel))
                if st:
                    seen[e.rel] = list(st)
        atomic.write_text(self._file("verified.json"), json.dumps(seen), encoding="utf-8")

    def changed_locally(self) -> list:
        """Files about to be replaced that are not, as far as EqUpdater knows, an earlier official copy."""
        if not self.report:
            return []
        folder, seen = self.game_dir().strip(), self._verified()
        out = []
        for rel, why in self.report.files.items():
            st = cu._stat(cu._path(folder, rel))
            if why != cu.MISSING and rel != cu.GAME_EXE and seen.get(rel) != (list(st) if st else None):
                out.append(rel)
        return sorted(out)

    # -- installing --------------------------------------------------------------------------------------------------
    def _game_running(self, folder) -> bool:
        if self._running:
            return self._running(folder)
        from .gamewatch import game_running
        return game_running(folder) or self._locked(folder)

    def install(self, path: str, confirm=None) -> bool:
        """Install what the client needs from ``path`` (a ZIP or a client folder). ``confirm(files)`` is asked before
        files the player may have changed are replaced."""
        folder = (self.game_dir() or "").strip()
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if self._game_running(folder):
                self._set(ERROR, tr("Close the game before updating the client."))
                return False
            if self.report is None or self.stale():
                self._check(folder, False)
            report = self.report
            if report is None:
                return False
            if not report.update_available:
                return True
            return self._install(folder, path, report, confirm)
        finally:
            self.cancel.clear()
            self._lock.release()

    def _install(self, folder, path, report, confirm) -> bool:
        self.cancel.clear()
        key, source = _key(folder), None
        _installing.add(key)
        try:
            self.progress = 0.0
            self._set(INSTALLING, tr("Reading your files…"))
            m = self._manifest
            with oplock.game_folder(folder, 5, "installing a client update"):
                source = cu.Source(path, m)

                def progress(done, total, rel):
                    self.progress = done / max(total, 1)
                    self.step = rel
                    self._set(message=tr("Verifying {file}…", file=rel))
                staged = cu.stage(folder, m, report, source, self.cancel, progress)
                if not staged.files:
                    raise cu.UpdateError(self._nothing_usable(staged))
                local = [r for r in self.changed_locally() if r in staged.files]
                if local and confirm and not confirm(local):
                    raise cu.Cancelled()
                if self._game_running(folder):
                    raise cu.UpdateError(tr("Close the game before updating the client."))
                self._set(message=tr("Installing…"))
                backup = cu.install(folder, staged, keep=frozenset(local))
                notes = self._after_install(folder, staged)
        except cu.Cancelled:
            self._set(AVAILABLE, tr("Cancelled. Nothing was changed."))
            return False
        except Exception as exc:                      # noqa: BLE001 - shown to the player, with retry
            log(f"Client update failed: {exc}", "err")
            self._set(ERROR, str(exc))
            return False
        finally:
            _installing.discard(key)
            if source:
                source.close()
            shutil.rmtree(os.path.join(folder, cu.WORK_DIR, "staged"), ignore_errors=True)

        self._check(folder, False)
        done = [tr("{count} file(s) updated.", count=len(staged.files))]
        if staged.absent:
            done.append(tr("Not in your files: {files}", files=", ".join(staged.absent[:6])))
        if staged.rejected:
            done.append(tr("Did not match the official client, so not installed: {files}",
                           files=", ".join(staged.rejected[:6])))
        if backup:
            done.append(tr("Your earlier copies are in {folder}", folder=backup))
        self._set(message=" ".join(done + notes))
        return not (staged.absent or staged.rejected)

    def _nothing_usable(self, staged) -> str:
        if staged.rejected:
            return tr("Your files do not match the current official client, so nothing was changed: {files}",
                      files=", ".join(staged.rejected[:6]))
        return tr("Your files do not contain any of the files that need updating.")

    def _after_install(self, folder, staged) -> list:
        """A new WoW.exe: keep it as the clean base and put the saved tweaks back on it."""
        if cu.GAME_EXE not in staged.files:
            return []
        try:
            with open(gamepaths.game_path(folder, cu.GAME_EXE), "rb") as f:
                atomic.write_bytes(self._base_path(), f.read())
            skipped = T.patch_exe(folder) or []
        except Exception as exc:                      # noqa: BLE001 - the update itself is in place
            log(f"Tweaks were not reapplied: {exc}", "err")
            return [tr("Your tweaks could not be reapplied: {error}", error=exc)]
        from .. import autodismount
        cfg = T.load_tweaks_config()
        if cfg.get("autoDismount") and autodismount.exe_state(gamepaths.game_path(folder, cu.GAME_EXE)) is not True:
            skipped.append("autoDismount")
        return [tr("These tweaks do not fit the new game version and were left out: {names}",
                   names=", ".join(skipped))] if skipped else []
