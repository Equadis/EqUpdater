"""Cloud sync: back this computer's setup up to the player's account, and restore it on another one. Qt-free.

Nothing is sent or fetched until the player presses a button. A restore is a preview first (``cloudsync.plan``), then the
ticked items go through the same install paths as a press on their own row, one kind at a time, so every rule those paths
keep holds here too. What the restore did is read back from the records and the disk, not assumed.
"""

from __future__ import annotations

import json
import os
import threading
import time

from .. import branding, config, gamepaths, gitcompare
from ..i18n import tr
from . import account as A
from . import clients
from . import cloudsync_game as G
from . import cloudsync as S
from . import loadingscreens
from . import mods as M
from . import shared_prefs
from .addons import CURATED_ADDONS, addon_is_managed, addons_path
from .custom_service import CustomSourceService
from .logsink import log
from .tweaks import client_exe_locked, load_tweaks_config

PATH = "/v1/sync"
STEP_LIMIT_S = 1800
PREF_LIMIT_S = 30


class SyncError(Exception):
    """Why something did not happen, as a sentence for the player."""


class _Inline:
    """The tasks object of a service that already runs on a worker."""

    @staticmethod
    def submit(_key, work, on_done=None, on_error=None):
        on_done(work())
        return True


def _own_settings(settings) -> dict:
    return {k: settings.get(k) for k in S.PREFS if k not in S.CONFIG_PREFS or k == shared_prefs.AFTER_LAUNCH}


def _game_characters(game: str) -> list:
    """The characters game settings can travel from or to (Forever keeps its settings differently: none)."""
    return G.characters(gamepaths.game_path(game, "WTF")) if game and clients.active().has("mods") else []


def _game_settings_here(game: str, settings) -> dict:
    found = _game_characters(game)
    if not found:
        return {}
    chosen = settings.get("cloud_sync_character")
    return {"wtf": gamepaths.game_path(game, "WTF"), "character": chosen if chosen in found else found[0]}


def look(host, settings, skins) -> S.Here:
    """This computer now (reads the disk: call it on a worker)."""
    cfg = config.load_config()
    game = host._game_path.get().strip()
    folder = addons_path(game)
    listed, pins = {}, {}
    for a in (cfg.get("addons_catalog_cache") or {}).get("catalog") or []:
        name, git = a.get("name"), gitcompare.canonical_repo_url(a.get("git") or "")
        if name and gitcompare.same_repo(CURATED_ADDONS.get(name, git), git):      # another repository's branches are not this one's
            listed[name], pins[name] = git, (a.get("branch") or None, a.get("ref") or None)
    mods_folder = gamepaths.game_path(game, M.CUSTOM_MOD_DIR)
    return S.Here(
        config=cfg, settings=_own_settings(settings), tweaks=load_tweaks_config(),
        addon_folders=sorted(n for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n))) if os.path.isdir(folder) else [],
        mpq_files=host._scan_mpq_patches(),
        mods_found={m["id"] for m in M.MODS_REGISTRY if not m.get("custom") and M.mod_files_on_disk(m, game)},
        skins=set(skins()),
        listed_addons={**listed, **CURATED_ADDONS}, listed_pins=pins,
        mods_folder={n.lower() for n in os.listdir(mods_folder)} if os.path.isdir(mods_folder) else set(),
        # (Forever keeps its settings differently: none of them travel from or to it)
        **_game_settings_here(game, settings))


class CloudSyncService:
    """``call(method, path, body, token)`` is the account service, and raises when it cannot be reached (None: this run has none).
    ``set_pref(key, value)`` and ``change_tweaks(changes, done)`` are the settings pages' own setters; ``done(problem)`` gets "" when the tweaks are in."""

    def __init__(self, host, tasks, settings, account, call, *, skins, set_pref, change_tweaks, app_version,
                 dialog_open=lambda: False, custom=None):
        self.host, self.tasks, self.settings, self.account, self.call = host, tasks, settings, account, call
        self.skins, self.set_pref, self.change_tweaks, self.app_version = skins, set_pref, change_tweaks, app_version
        self.dialog_open = dialog_open
        self.custom = custom or (lambda: CustomSourceService(host, _Inline()))
        self.on_change = lambda: None
        self.busy = ""                       # "", "backup", "look", "restore" or "delete"
        self.message, self.tone = "", "dim"
        self.items: list = []                # the preview: Items of cloudsync.plan
        self.chosen: set = set()
        self.results: dict = {}              # key -> "" (restored) or why not
        self.open = self.finished = False
        self.poll_s = 0.2

    # -- state ---------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return bool(self.settings.get("cloud_sync"))

    def set_enabled(self, on: bool):
        self.settings.set("cloud_sync", bool(on))
        self._say("")

    # -- the character game settings are read from and written to ---------------
    @property
    def characters(self) -> list:
        return _game_characters(self.host._game_path.get().strip())

    @property
    def character(self) -> str:
        return _game_settings_here(self.host._game_path.get().strip(), self.settings).get("character", "")

    def set_character(self, who: str):
        if who in self.characters:
            self.settings.set("cloud_sync_character", who)
            self.on_change()

    @property
    def signed_in(self) -> bool:
        return self.account.state == A.SIGNED_IN

    def _say(self, text, tone="dim"):
        self.message, self.tone = text, tone
        self.on_change()

    def _start(self, what: str, text: str, work, then) -> bool:
        """Run ``work`` on a worker and ``then(its result)`` on the GUI thread; a SyncError becomes the message."""
        if self.busy:
            return False
        self.busy = what
        self._say(text)

        def done(result):
            self.busy = ""
            then(result)

        def failed(exc):
            self.busy = ""
            if not isinstance(exc, SyncError):
                log(f"Cloud sync: {type(exc).__name__}: {exc}", "err")
            self._say(str(exc) if isinstance(exc, SyncError) else tr("Something went wrong: {error}", error=exc), "err")
        return bool(self.tasks.submit("cloudsync", work, on_done=done, on_error=failed))

    # -- the account service ---------------------------------------------------
    def _ask(self, method: str, body=None):
        """(status, answer) for an answer the caller handles: 200, 204 or 409. Everything else is a SyncError."""
        if self.call is None:
            raise SyncError(tr("The account service could not be reached."))
        token = self.account.valid_access()
        if not token:
            raise SyncError(tr("Sign in to use cloud sync."))
        try:
            status, answer, _headers = self.call(method, PATH, body, token)
        except Exception as e:                           # noqa: BLE001 - whatever this client raises for no usable answer
            log(f"Cloud sync: {type(e).__name__}: {e}", "err")
            raise SyncError(tr("The account service could not be reached.")) from None
        if status in (200, 204, 409):
            return status, answer if isinstance(answer, dict) else {}
        raise SyncError({
            401: tr("Your sign-in has expired. Please sign in again."),
            403: tr("Verify your email address first. We sent you a link."),
            404: tr("Cloud sync is not available yet. The account service does not offer it."),
            413: tr("This setup is too large to upload."),
            429: tr("Too many requests. Try again later."),
        }.get(status) or tr("The account service has a problem ({status}). Try again later.", status=status))

    def _needs_game(self) -> bool:
        game = self.host._game_path.get().strip()
        if game and os.path.exists(os.path.join(game, "WoW.exe")):
            return False
        self._say(tr("Choose the game folder first."), "err")
        return True

    # -- back up -----------------------------------------------------------------
    def back_up(self) -> bool:
        if self.busy or self._needs_game():
            return False

        def work():
            manifest = S.build(look(self.host, self.settings, self.skins), self.app_version)
            if len(json.dumps(manifest).encode()) > S.MAX_BYTES:
                raise SyncError(tr("This setup is too large to upload."))
            return manifest, self._ask("GET")[1]

        def then(res):
            manifest, cloud = res
            revision = cloud.get("revision") or 0
            if revision:
                foreign = revision != self.settings.get("cloud_sync_revision")
                try:
                    lost = S.dropped(S.read(cloud.get("manifest")), manifest)
                except ValueError:                           # what it holds is unknown
                    foreign, lost = True, 0
                why = []
                if lost:
                    why.append(tr("The cloud has addons, mods or MPQs this PC does not. Uploading removes them from the cloud: {count}.", count=lost))
                if foreign:
                    why.append(tr("The cloud copy from {when} did not come from this PC, or has changed since. Uploading "
                                  "replaces all of it with this PC's setup.\n\nReplace it?", when=when(cloud.get("updated"))))
                elif lost:
                    why.append(tr("Replace it?"))
                if why and not self.host.dialogs.ask_yes_no(tr("Replace the cloud copy?"), "\n\n".join(why)):
                    self._say(tr("Nothing was changed."))
                    return
            self._start("backup", tr("Uploading…"), lambda: self._ask("PUT", {"revision": revision, "manifest": manifest}),
                        lambda answer: self._backed_up(manifest, *answer))
        return self._start("backup", tr("Uploading…"), work, then)

    def _backed_up(self, manifest, status, answer):
        if status == 409:
            self._say(tr("Another computer changed the cloud copy just now. Try again."), "err")
            return
        self.settings.set("cloud_sync_revision", answer.get("revision"))
        kept = {k: [e for e in manifest[k] if e["managed"]] for k in ("addons", "mods", "mpqs")}
        left = sum(len(manifest[k]) - len(kept[k]) for k in kept)
        text = tr("Uploaded: {addons} addons, {mods} mods, {packs} MPQs and your preferences.",
                  addons=len(kept["addons"]), mods=len(kept["mods"]), packs=len(kept["mpqs"]))
        game = manifest.get("game", {})
        if game.get("account") or game.get("character"):
            text += " " + tr("Key bindings, chat settings and CAW settings of {character} are included.",
                             character=game["from"].replace("/", " · "))
        if left:
            text += " " + tr("{count} items EqUpdater does not manage cannot be downloaded.", count=left)
        self._say(text, "ok")

    # -- delete ------------------------------------------------------------------
    def delete(self) -> bool:
        if self.busy or not self.host.dialogs.ask_yes_no(
                tr("Delete the cloud copy?"),
                tr("Your setup is deleted from your account. Nothing on this computer changes.\n\nDelete it?")):
            return False

        def then(_answer):
            self.settings.set("cloud_sync_revision", 0)
            self._say(tr("The cloud copy was deleted."), "ok")
        return self._start("delete", tr("Deleting…"), lambda: self._ask("DELETE"), then)

    # -- restore: the preview --------------------------------------------------------
    def preview(self) -> bool:
        if self.busy or self._needs_game():
            return False

        def work():
            cloud = self._ask("GET")[1]
            if not cloud.get("revision"):
                raise SyncError(tr("Nothing in the cloud yet. Upload from your other PC first."))
            try:
                manifest = S.read(cloud.get("manifest"))
            except ValueError as e:
                raise SyncError(str(e)) from None
            return cloud, S.plan(manifest, look(self.host, self.settings, self.skins))

        def then(res):
            cloud, self.items = res
            can = {i.key for i in self.items if i.action != S.SKIP}
            self.chosen = {i.key for i in self.items if i.key in can and not i.data.get("custom")}       # an unlisted addon waits for a tick
            self.results, self.finished, self.open = {}, False, True
            self._say(tr("Cloud copy from {when}.", when=when(cloud.get("updated"))) if can
                      else tr("Cloud copy from {when}. Nothing new to download.", when=when(cloud.get("updated"))))
        return self._start("look", tr("Reading the cloud copy…"), work, then)

    def toggle(self, key: str):
        if not self.busy and not self.finished and any(i.key == key and i.action != S.SKIP for i in self.items):
            self.chosen ^= {key}
            self.on_change()

    def close(self):
        if self.busy != "restore":
            self.open, self.items, self.chosen, self.results = False, [], set(), {}
            self._say("")

    # -- restore: the work ------------------------------------------------------------
    def _idle(self) -> bool:
        h = self.host
        return not (h._btn_mode == "busy" or h._addons_busy or h._mpq_busy or self.dialog_open())

    def restore(self) -> bool:
        todo = [i for i in self.items if i.key in self.chosen]
        if self.busy or self.finished or not todo:
            return False
        if not self._idle():
            self._say(tr("Another installation is running. Wait for it to finish."), "err")
            return False
        unlisted = [f"{i.name} ({i.detail})" for i in todo if i.data.get("custom")]
        if unlisted and not self.host.dialogs.ask_yes_no(
                tr("Install these addons?"),
                tr("{addons}\n\nThese are not in EqUpdater's list, or not the version it lists. {app} does not check what they do. "
                   "Only install addons you trust.\n\nInstall them?", addons="\n".join(unlisted), app=branding.APP_NAME)):
            return False
        mods = [f"{i.name} ({i.detail})" if i.detail else i.name for i in todo if i.section == "mods" and "link" not in i.data]
        if any(i.data.get("key") == "custom_splash" and i.data["value"] for i in todo):
            mods.append(tr("EqLoadingScreens.dll (part of {app}, for custom load screen art)", app=branding.APP_NAME))
        if mods and not self.host.dialogs.ask_yes_no(
                tr("Install these mods?"),
                tr("{mods}\n\nA mod runs code inside the game, with the same access to this computer as the game itself."
                   "\n\nInstall them?", mods="\n".join(mods))):
            return False
        if not self._keep_copies():
            self._say(tr("Your current settings could not be copied to a safe place, so nothing was changed."), "err")
            return False
        game = self.host._game_path.get().strip()
        if any(i.section == "game" for i in todo) and client_exe_locked(game):
            self._say(tr("Close the game first. It writes these settings when it closes."), "err")
            return False
        self.busy = "restore"
        self._say(tr("Downloading…"))
        threading.Thread(target=self._work, args=(todo,), name="cloud-restore", daemon=True).start()
        return True

    def _keep_copies(self) -> bool:
        """Copy the settings a restore can change into the backups folder. False when one that exists could not be copied."""
        self.settings.flush()
        wtf = gamepaths.game_path(self.host._game_path.get().strip(), "WTF", "Config.wtf")
        return all(config.backup_file(p, "cloud-restore") for p in (config.CONFIG_FILE, self.settings.path, wtf) if os.path.isfile(p))

    def _gui(self, fn):
        """Run ``fn`` on the GUI thread, wait for it and return what it returned."""
        done, box = threading.Event(), {}

        def run():
            try:
                box["value"] = fn()
            except Exception as e:                       # noqa: BLE001 - raised again on the worker that asked
                box["error"] = e
            finally:
                done.set()
        self.host.after(0, run)
        done.wait()
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def _step(self, start):
        """Start one of the launcher's own operations and wait until it, and any question it asked, is over."""
        self._wait()
        self._gui(start)
        self._wait()

    def _wait(self):
        end = time.time() + STEP_LIMIT_S
        while not self._gui(self._idle):                 # asked there: between two callbacks, never in the middle of one
            if time.time() > end:
                raise SyncError(tr("It took too long. See the session log."))
            time.sleep(self.poll_s)

    def _work(self, todo: list):
        of = {s: [i for i in todo if i.section == s] for s in S.SECTIONS}

        def one(item, fn):
            try:
                problem = fn(item)
            except Exception as e:                       # noqa: BLE001 - one item never stops the others
                log(f"Cloud sync: {item.name}: {type(e).__name__}: {e}", "err")
                problem = str(e) or type(e).__name__
            self.results[item.key] = problem or ""
            self.host.after(0, self.on_change)

        try:
            if of["addons"]:
                self._step(lambda: self.host._addon_apply([
                    {**i.data, "status": "available", "toc": {}, "description": None, "error": None} for i in of["addons"]]))
            for item in of["addons"]:
                one(item, self._addon_problem)
            for item in of["mods"]:
                one(item, self._custom_mod if "link" in item.data else self._listed_mod)
            for item in of["mpqs"]:
                one(item, self._mpq)
            for item in of["prefs"]:
                one(item, self._pref)
            for item in of["game"]:
                one(item, self._game_settings)
        except Exception as e:                           # noqa: BLE001
            log(f"Cloud sync: {type(e).__name__}: {e}", "err")
        self._change_tweaks(of["tweaks"])

    def _change_tweaks(self, items: list):
        """Last, because a new language offers to restart EqUpdater."""
        def done(problem):
            self.results.update({i.key: problem for i in items})
            self._finish()
        if not items:
            self.host.after(0, self._finish)
            return

        def start():
            if not self.change_tweaks({i.data["key"]: i.data["value"] for i in items}, done):
                done(tr("Another installation is running. Wait for it to finish."))
        self.host.after(0, start)

    def _finish(self):
        for key in self.chosen:
            self.results.setdefault(key, tr("Not installed. See the session log."))
        failed = sum(1 for p in self.results.values() if p)
        self.busy, self.finished = "", True
        done = tr("Downloaded {done} of {total}.", done=len(self.results) - failed, total=len(self.results))
        self._say(done + " " + tr("Your earlier settings are in the backups folder."), "err" if failed else "ok")

    # -- one item: "" when it is in place, else why not --------------------------------------
    def _addon_problem(self, item) -> str:
        folder = item.data["folder"]
        record = (config.load_config().get("addons") or {}).get(folder)
        if (addon_is_managed(record) and gitcompare.same_repo(record.get("git"), item.data["git"])
                and os.path.isdir(os.path.join(addons_path(self.host._game_path.get().strip()), folder))):
            return ""
        return (self.host._addon_errors.get(folder) or {}).get("error") or tr("Not installed. See the session log.")

    def _mod_problem(self, mid: str) -> str:
        record = (config.load_config().get("mods") or {}).get(mid) or {}
        problem = record.get("error") or record.get("update_error")
        if problem:
            return tr(problem)
        return "" if record.get("managed") and record.get("installed_files") else tr("Not installed. See the session log.")

    def _pref(self, item) -> str:
        key, value = item.data["key"], item.data["value"]
        self._gui(lambda: self.set_pref(key, value))
        end = time.time() + PREF_LIMIT_S                  # a font may have to be downloaded first
        while S.read_prefs(config.load_config(), _own_settings(self.settings))[key] != value:
            if time.time() > end:
                return tr("It could not be set.")
            time.sleep(self.poll_s)
        if key == "custom_splash" and value:              # the setting is only the wish: the art is downloaded and set up after it
            end = time.time() + STEP_LIMIT_S
            while self.tasks.running(loadingscreens.TASK) and time.time() < end:
                time.sleep(self.poll_s)
            if not loadingscreens.in_place(self.host._game_path.get().strip()):
                return tr("Could not set up the splash art. Check your connection and try again.")
        return ""

    def _game_settings(self, item) -> str:
        wtf = gamepaths.game_path(self.host._game_path.get().strip(), "WTF")
        G.write(wtf, item.data["to"], item.data["kind"], item.data["files"])
        return ""

    def _listed_mod(self, item) -> str:
        self._step(lambda: self.host._update_mod(item.data["id"]))
        return self._mod_problem(item.data["id"])

    def _custom_mod(self, item) -> str:
        """Look the release up again and ask, as adding the mod by hand does."""
        svc = self.custom()
        if not svc.find(item.data["link"]):
            return svc.status[0]
        name = S.pick_file(svc.choices, item.data["file"])
        if name is None:
            return svc.status[0] if svc.status[1] == "err" else tr("The latest release has no file like {name}.", name=item.data["file"])
        ready = []
        svc.prepare(name, lambda warning, chosen: ready.append((warning, chosen)))
        if not ready:
            return svc.status[0]
        warning, chosen = ready[0]
        game = self.host._game_path.get().strip()
        here = [f for f in chosen["files"] or [f"{M.CUSTOM_MOD_DIR}/{chosen['name']}"]
                if os.path.lexists(gamepaths.game_path(game, *f.split("/")))]
        if here:
            more = [tr("and {count} more", count=len(here) - 3)] if len(here) > 3 else []
            return tr("It would replace files that are already here, so it was not installed: {files}", files=", ".join(here[:3] + more))
        self._wait()
        if not self.host.dialogs.ask_yes_no(tr("Install {name}?", name=name), warning):
            return tr("Left out.")
        self._step(lambda: svc.add(chosen))
        return self._mod_problem(item.data["id"])

    def _mpq(self, item) -> str:
        self._wait()
        done, box = threading.Event(), []

        def finished(err):
            box.append(err)
            done.set()
        self._gui(lambda: self.host._mpq_add(item.data["source"], item.data["file"], finished))
        if not done.wait(STEP_LIMIT_S):
            return tr("It took too long. See the session log.")
        self._wait()
        return box[0]


def when(ms) -> str:
    """A time from the service, in this computer's time zone."""
    if not isinstance(ms, (int, float)):
        return "?"
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(ms / 1000))
    except (OverflowError, OSError, ValueError):
        return "?"
