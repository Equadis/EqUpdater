"""Regressions: Install did nothing, a custom Git mod took two buttons, background presence lost the sign-in."""
import os
import tempfile
import unittest
from unittest import mock

from equpdater import branding
from equpdater.core import account, gamewatch, presence_daemon as D, settings as core_settings
from equpdater.core.custom_service import CustomSourceService
from equpdater.core.ops_host import OpsHost
from equpdater.core.social_service import SocialService
from tests.test_v3_beta2_ui import SKIN_IDS, UI
from tests.test_v3_qt import HAVE_QT, pump, walk


class Now:
    def submit(self, _key, work, on_done=None, **_kw):
        result = work()
        if on_done:
            on_done(result)
        return True


class TestEveryHostMethodExists(unittest.TestCase):
    def test_the_new_interface_has_what_the_lifted_logic_calls(self):
        for name in ("_apply_mods", "_addon_is_commit", "_mod_install", "_update_mod"):
            self.assertTrue(callable(getattr(OpsHost, name, None)), name)


class TestCustomLinkMessages(unittest.TestCase):
    def say(self, release, link="https://github.com/o/r"):
        svc = CustomSourceService(mock.Mock(), Now(), release=release)
        svc.find(link)
        return svc.status

    def test_invalid_missing_and_rate_limited_links_say_why(self):
        def fail(text):
            def release(_src):
                raise RuntimeError(text)
            return release
        self.assertEqual(self.say(None, "ftp://nope")[1], "err")
        self.assertIn("must have a release", self.say(fail("repository or branch not found"))[0])
        self.assertIn("rate limit", self.say(fail("API rate limit reached until 12:00"))[0])

    def test_several_files_wait_for_the_player_to_choose(self):
        went = []
        svc = CustomSourceService(mock.Mock(), Now(), release=lambda s: {"assets": [{"name": "a.dll"}, {"name": "b.dll"}]})
        svc.find("https://github.com/o/r", then=lambda: went.append(1))
        self.assertEqual((went, svc.choices), ([], ["a.dll", "b.dll"]))


class TestBackgroundPresenceSignIn(unittest.TestCase):
    def spawned_env(self, data_dir):
        calls = []
        with mock.patch.object(D, "daemon_running", lambda _d: False):
            D.spawn(data_dir, popen=lambda cmd, **kw: calls.append(kw["env"]))
        return calls[0]

    def test_the_background_process_reads_the_same_saved_sign_in(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EQU3_DATA_DIR", None)
            os.environ.pop("EQU3_PROFILE", None)
            key = account.session_key()
            env = self.spawned_env(core_settings.data_dir())
            self.assertNotIn("EQU3_DATA_DIR", env)
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(account.session_key(), key)
                self.assertEqual(branding.profile(), "")

    @unittest.skipIf(os.name == "nt", "AppImage is Linux")
    def test_an_appimage_starts_the_image_not_the_unmounting_binary(self):
        with mock.patch.object(D.sys, "frozen", True, create=True), mock.patch.dict(os.environ, {"APPIMAGE": "/x/E.AppImage"}):
            self.assertEqual(D.command(), ["/x/E.AppImage", "--presence-daemon"])

    def test_a_new_connection_opens_invisible_when_invisible_was_chosen(self):
        opened = []
        provider = mock.Mock(push=True)
        provider.ensure_link = lambda on: opened.append(provider.own.status)
        service = SocialService({"own_status": "invisible"}, None, mock.Mock(provider=provider), mock.Mock(state="signed_in"))
        service.sync_link()
        self.assertEqual(opened, ["invisible"])


class TestRealmAddresses(unittest.TestCase):
    def test_a_published_host_name_matches_the_connection_table_and_nothing_is_guessed(self):
        gamewatch._resolved.clear()
        self.addCleanup(gamewatch._resolved.clear)
        with mock.patch("socket.gethostbyname_ex", lambda h: (h, [], ["203.0.113.7"])):
            self.assertEqual(gamewatch.resolve_world("world.example:8092"), ["203.0.113.7:8092"])
        realms = [mock.Mock(id="nzoth"), mock.Mock(id="cthun")]
        self.assertEqual(gamewatch.realm_for(realms, [("203.0.113.9", 8092)], {"203.0.113.7:8092": "nzoth"}), "")


class TestRealmFromTheRunningConnection(unittest.TestCase):
    def setUp(self):
        from equpdater.core import realms as R
        self.realms = [R.Realm(i, n) for i, n, _k in R.FALLBACK]
        self.game = tempfile.mkdtemp(prefix="equ-realm-")
        os.makedirs(os.path.join(self.game, "mods"))
        self.conns = []

    def read(self):
        watcher = gamewatch.GameWatcher(lambda: self.game, lambda: self.realms, running=lambda _f: True)
        with mock.patch.object(gamewatch, "game_connections", lambda _f: self.conns),                 mock.patch.object(gamewatch, "login_hosts_of", lambda _f: {"185.246.188.177"}):
            return watcher.read()

    def test_each_realm_switching_and_the_login_screen(self):
        for port, realm in ((8092, "yshaarj"), (8091, "nzoth"), (8090, "cthun")):
            self.conns = [("185.246.188.177", port), ("127.0.0.1", 40041)]
            self.assertEqual(self.read(), gamewatch.Activity("in_game", realm))
        self.conns = [("185.246.188.177", 3724)]
        self.assertEqual(self.read(), gamewatch.Activity("in_game", ""))

    def test_a_route_named_in_the_login_log_and_an_ambiguous_one(self):
        with open(os.path.join(self.game, "mods", "OctoLogin.log"), "w") as f:
            f.write("22:13:51 world Y'Shaarj: using 92.114.107.49:8092 (50 ms, 2/2 answered)\n"
                    "22:13:51 world N'Zoth: keeping 92.114.107.9:8000 (offered)\n"
                    "22:13:52 world C'Thun: keeping 92.114.107.9:8000 (offered)\n")
        self.conns = [("92.114.107.49", 8092)]
        self.assertEqual(self.read().realm, "yshaarj")
        self.conns = [("92.114.107.9", 8000)]
        self.assertEqual(self.read().realm, "")
        self.conns = [("203.0.113.1", 8092)]                      # an unknown server: the port alone is not proof
        self.assertEqual(self.read().realm, "")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestInstallButtonInEverySkin(UI):
    def test_pressing_install_starts_the_install(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest
        game = tempfile.mkdtemp(prefix="equ-inst-")
        open(os.path.join(game, "WoW.exe"), "wb").close()
        for sid in SKIN_IDS:
            self.skin = sid
            try:
                self.stop()
            except Exception:
                pass
            p = self.start()
            p["settings"].set("game_dir", game)
            host = p["host"] if "host" in p else p["mods_service"].host
            started = []
            host._apply_mods_worker = lambda *a, **k: started.append(a)
            p["app"].tab = "mods"
            pump(600)

            def button():
                for it in walk(self.win.property("contentItem")):
                    tip = it.property("tip")
                    if it.objectName() == "actionPrimary" and it.isVisible() and str(tip).startswith("Install"):
                        return it
            pump(until=lambda: button() is not None, limit=6000)
            it = button()
            self.assertIsNotNone(it, sid)
            pt = it.mapToScene(QPointF(it.width() / 2, it.height() / 2))
            QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
            pump(until=lambda: started, limit=4000)
            self.assertTrue(started, f"{sid}: Install did nothing")

    def test_a_finished_install_moves_the_row_to_installed(self):
        game = tempfile.mkdtemp(prefix="equ-inst-")
        open(os.path.join(game, "WoW.exe"), "wb").close()
        p = self.start()
        p["settings"].set("game_dir", game)
        service = p["mods_service"] if "mods_service" in p else p["mods"].service
        host = service.host
        ns = type(host)._apply_mods_worker.__globals__       # the namespace this host really runs in (modules get reloaded)

        def install(mod, client, release=None):
            for rel in mod["installed_files"]:                   # the files the real release would put there
                os.makedirs(os.path.dirname(os.path.join(client, rel)), exist_ok=True)
                with open(os.path.join(client, rel), "wb") as f:
                    f.write(b"dll")
            return list(mod["installed_files"])

        def row():
            return next((r for r in service.build_items() if r.get("id") == "nampower"), None)
        before = row()["section"]
        with mock.patch.dict(ns, {"install_mod": install, "_fetch_release_cached": lambda m: {"tag_name": "v9", "assets": []},
                                  "_release_version": lambda m, r: "v9"}):
            service.install("nampower")
            pump(until=lambda: row()["section"] == "MANAGED", limit=15000)      # files land before the record is saved
        self.assertEqual((before, row()["section"]), ("AVAILABLE", "MANAGED"), (row()["problem"], host._btn_mode))


if __name__ == "__main__":
    unittest.main()
