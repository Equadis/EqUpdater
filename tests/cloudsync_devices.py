"""Computers for the cloud sync tests: each has its own data folder, game folder and records, and installs through the launcher's
real code. Only the internet is made up (``FakeInternet``)."""

import hashlib
import io
import json
import os
import queue
import shutil
import tempfile
import time
import urllib.error
import zipfile

from equpdater import config
from equpdater.config import new_addon_record, new_mod_record
from equpdater.core import account as A
from equpdater.core import mods as M
from equpdater.core import settings as core_settings
from equpdater.core.cloudsync_service import CloudSyncService
from equpdater.core.ops_host import OpsHost
from equpdater.core.tasks import TaskManager
from equpdater.core.tweaks_service import TweaksService

SHA = "a1" * 20
DLL = b"MZ" + b"\0" * 64
MPQ = b"MPQ\x1a" + b"p" * 64


class _Answer(io.BytesIO):
    def __init__(self, data, headers=None):
        super().__init__(data)
        self.headers = headers or {}


def _refs(sha):
    def pkt(text):
        return b"%04x" % (len(text) + 4) + text
    return pkt(b"# service=git-upload-pack\n") + b"0000" + pkt(sha.encode() + b" HEAD\0caps\n") + pkt(sha.encode() + b" refs/heads/main\n") + b"0000"


def zip_of(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


class FakeInternet:
    """The git hosts and download servers: ``open`` stands in for ``secure_urlopen``."""

    def __init__(self):
        self.pages, self.asked = {}, []

    def addon(self, owner, repo, sha=SHA):
        base = f"https://github.com/{owner}/{repo}"
        self.pages[f"{base}.git/info/refs?service=git-upload-pack"] = (
            _refs(sha), {"Content-Type": "application/x-git-upload-pack-advertisement"})
        self.pages[f"{base}/archive/{sha}.zip"] = (zip_of({f"{repo}-{sha}/{repo}.toc": "## Title: " + repo, f"{repo}-{sha}/{repo}.lua": "-- new"}), {})

    def release(self, owner, repo, files, tag="v2.0"):
        assets = []
        for name, data in files.items():
            url = f"https://github.com/{owner}/{repo}/releases/download/{tag}/{name}"
            self.pages[url] = (data, {})
            assets.append({"name": name, "size": len(data), "browser_download_url": url})
        self.pages[f"https://api.github.com/repos/{owner}/{repo}/releases/latest"] = (json.dumps({"tag_name": tag, "assets": assets}).encode(), {})

    def pack(self, url, data=MPQ):
        self.pages[url] = (data, {})
        self.pages[url + ".sha256"] = (hashlib.sha256(data).hexdigest().encode(), {})

    def open(self, req, **_kw):
        url = req.full_url
        self.asked.append(url)
        if url not in self.pages:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        data, headers = self.pages[url]
        return _Answer(data, headers)


class Answers:
    """The player: says yes unless a question's title is in ``no``. Every question is kept."""

    def __init__(self):
        self.no, self.asked = set(), []

    def ask_yes_no(self, title, body, **_kw):
        self.asked.append((title, body))
        return title not in self.no

    ask_ok_cancel = ask_yes_no

    def ask_yes_no_cancel(self, title, body, **_kw):
        return None

    def info(self, title, body, **_kw):
        self.asked.append((title, body))

    error = info


class Account:
    """What the service needs of ``AccountService``."""

    def __init__(self, token=""):
        self.token = token

    @property
    def state(self):
        return A.SIGNED_IN if self.token else A.SIGNED_OUT

    def valid_access(self):
        return self.token or None


class CloudServer:
    """The account service's /v1/sync in memory, for one account per token. The real one is tested in
    tests/test_v3_accounts_worker.py, with these same computers."""

    def __init__(self):
        self.copies, self.calls, self.fail = {}, [], None

    def call(self, method, path, body=None, token=""):
        self.calls.append((method, path))
        if isinstance(self.fail, Exception):
            raise self.fail
        if self.fail:
            return self.fail, {"error": "x"}, {}
        body = json.loads(json.dumps(body))
        row = self.copies.get(token)
        if method == "GET":
            return 200, dict(row) if row else {"revision": 0, "manifest": None}, {}
        if method == "DELETE":
            self.copies.pop(token, None)
            return 204, None, {}
        if body["revision"] != (row["revision"] if row else 0):
            return 409, {"revision": row and row["revision"]}, {}
        now = int(time.time() * 1000)
        self.copies[token] = {"revision": max(now, (row["revision"] if row else 0) + 1), "updated": now, "manifest": body["manifest"]}
        return 200, {"revision": self.copies[token]["revision"], "updated": now}, {}


class Computer:
    """One launcher on one computer. ``use`` makes it the running one: config.json is one file per process."""

    def __init__(self, case, name, call, token="tok"):
        self.root = tempfile.mkdtemp(prefix=f"equ-cloud-{name}-")
        case.addCleanup(shutil.rmtree, self.root, True)
        self.game = os.path.join(self.root, "Games", name)
        for d in ("Data", os.path.join("Interface", "AddOns"), "WTF"):
            os.makedirs(os.path.join(self.game, d))
        self.write("WoW.exe", b"MZ")
        self.write("WTF/Config.wtf", b'SET locale "enUS"\r\nSET gxResolution "1920x1080"\r\n')
        self.config_file = os.path.join(self.root, "config.json")
        self.use()
        self.settings = core_settings.open_settings(self.root, legacy={"out_dir": self.game})
        self.settings.set("game_dir", self.game)
        config.update_config(lambda c: c.update(addons={}, mods={}, addons_catalog_cache={"timestamp": time.time(), "catalog": []}))
        self.gui, self.answers, self.exe_tweaks = queue.Queue(), Answers(), []
        self.tasks = TaskManager(2, self.gui.put)
        self.host = OpsHost(self.settings, schedule=lambda _ms, fn=None, *a: fn and self.gui.put(lambda: fn(*a)), dialogs=self.answers)
        self.tweaks = TweaksService(self.settings, self.tasks, patch=lambda _game, values: self.exe_tweaks.append(values))
        self.sync = CloudSyncService(self.host, self.tasks, self.settings, Account(token), call, skins=lambda: {"bubbles", "slate"},
                                     set_pref=self._set_pref, change_tweaks=self._change_tweaks, app_version="test")
        self.sync.poll_s = 0.01
        case.addCleanup(self._stop)

    def _stop(self):
        self.tasks.shutdown()
        self.settings.flush()

    def use(self):
        config.CONFIG_FILE = self.config_file
        M.load_custom_mods({} if not os.path.exists(self.config_file) else None)

    def _set_pref(self, key, value):
        from equpdater.core import cloudsync
        if key == "after_game_start":
            config.update_config(lambda c: c.__setitem__(key, value))
        elif key in cloudsync.CONFIG_PREFS:
            config.update_config(lambda c: c.__setitem__(key, value))
        else:
            self.settings.set(key, value)

    def _change_tweaks(self, changes, done):
        return self.tweaks.change(changes, "restore", lambda: done(self.tweaks.message if self.tweaks.message_error else ""))

    # -- what is on the disk ---------------------------------------------------
    def path(self, rel):
        return os.path.join(self.game, *rel.split("/"))

    def write(self, rel, data):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "wb") as f:
            f.write(data)

    def read(self, rel):
        with open(self.path(rel), "rb") as f:
            return f.read()

    def files(self):
        """Every file of the game folder, with its contents."""
        out = {}
        for base, _dirs, names in os.walk(self.game):
            for n in names:
                rel = os.path.relpath(os.path.join(base, n), self.game).replace("\\", "/")
                out[rel] = self.read(rel)
        return out

    def config(self):
        return config.load_config()

    def has_addon(self, folder, git=None, **record):
        self.write(f"Interface/AddOns/{folder}/{folder}.toc", b"## Title: " + folder.encode())
        if git:
            config.update_config(lambda c: c["addons"].__setitem__(folder, new_addon_record(managed=True, git=git, sha=SHA, **record)))

    def has_mod(self, mid, files, managed=True):
        for f in files:
            self.write(f, DLL)
        config.update_config(lambda c: c["mods"].__setitem__(mid, new_mod_record(
            managed=managed, enabled=True, installed_version="v1" if managed else None, installed_files=files)))

    def has_custom_mod(self, record, files):
        config.update_config(lambda c: c.setdefault("custom_mods", []).append(record))
        M.load_custom_mods()
        self.has_mod(M._custom_rec_id(record), files)

    def has_pack(self, file, source=None):
        self.write("Data/" + file, MPQ)
        if source:
            config.update_config(lambda c: c.setdefault("mpq", {}).__setitem__(file, {"managed": True, "sha": "0" * 64, "source": source}))

    # -- the GUI thread ----------------------------------------------------------
    def run(self, until=lambda: False, limit=20):
        """Deliver what the workers post, until the service is idle (and ``until`` holds, when given)."""
        end = time.time() + limit
        while time.time() < end:
            try:
                self.gui.get(timeout=0.02)()
            except queue.Empty:
                if not self.sync.busy and self.tasks.active_count() == 0 and self.gui.empty() and not self.host._addons_busy:
                    return
        raise AssertionError("cloud sync did not finish: " + self.sync.message)

    def back_up(self):
        self.use()
        self.sync.back_up()
        self.run()
        return self.sync.message

    def preview(self):
        self.use()
        self.sync.preview()
        self.run()
        return {i.key: i for i in self.sync.items}

    def tick_all(self):
        """Tick what the preview leaves unticked: addons that are not in EqUpdater's list."""
        for i in self.sync.items:
            if i.key not in self.sync.chosen:
                self.sync.toggle(i.key)

    def restore(self):
        started = self.sync.restore()
        self.run()
        return started
