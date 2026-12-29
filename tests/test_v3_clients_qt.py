"""The game client switch in the real window (qtui): what each client shows, the switch itself, and a real restart."""
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests.clients_env import TwoClients, tree, write
from tests.test_v3_qt import HAVE_QT, ROOT, Base, pump, walk

if HAVE_QT:
    from PySide6.QtCore import QMetaObject, QPointF

FOREVER_TABS, CLASSIC_TABS = ["news", "addons"], ["news", "tweaks", "addons", "mods", "mpq"]


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class Window(TwoClients, Base):
    def setUp(self):
        self.make_clients()
        env = mock.patch.dict(os.environ, {"EQU3_NO_SETUP": "1", "EQUPDATER_NO_LANGUAGE_PROMPT": "1", "EQUPDATER_NO_DEFENDER_PROMPT": "1",
                                           "EQUPDATER_NO_MIGRATION_PROMPT": "1", "APPDATA": os.path.join(self.box, "appdata")})
        env.start()
        self.addCleanup(env.stop)

    def open_with(self, client, language="enUS", **kw):
        data = self.data
        with open(os.path.join(data, "settings.json"), encoding="utf-8") as f:
            saved = json.load(f)
        write(os.path.join(data, "settings.json"), json.dumps({**saved, "active_client": client, "ui_locale": language}))
        write(self.forever_config, json.dumps({"out_dir": self.forever, "found_offered_for": self.forever}))
        self.start(data_dir=data, offline=True, **kw)
        self.settle_news()
        return self.p

    def named(self, name):
        return [i for i in walk(self.win.property("contentItem")) if i.objectName() == name]

    def seen(self, name):
        found = self.named(name)
        self.assertTrue(found, f"no item named {name}")
        return any(i.isVisible() for i in found)

    def tabs(self):
        return [t["id"] for t in self.win.property("pages").toVariant()]

    def debug(self, what):
        self.p["app"].debugAction.emit(what)
        pump(200)


class TestWhatEachClientShows(Window):
    def test_forever_shows_only_what_it_can_do(self):
        self.open_with("forever")
        self.assertEqual(self.tabs(), FOREVER_TABS)
        for page in ("mods", "tweaks", "mpq"):
            self.assertNotIn(page, self.tabs())
        self.debug("settings")
        for name in ("antivirusSection", "clearWdbBox", "clientUpdateButton", "quickInstallRow", "cloudSyncSection"):
            self.assertFalse(self.seen(name), name)
        self.assertTrue(self.seen("installedElsewhereNote"))
        self.p["setup"].open()
        pump(200)
        self.assertFalse(self.seen("archiveRow"))
        self.assertEqual(self.qml_errors(), [])

    def test_1_12_shows_everything_it_did(self):
        self.open_with("classic")
        self.assertEqual(self.tabs(), CLASSIC_TABS)
        self.debug("settings")
        for name in ("clearWdbBox", "clientUpdateButton", "quickInstallRow", "cloudSyncSection"):
            self.assertTrue(self.seen(name), name)
        self.assertFalse(self.seen("installedElsewhereNote"))
        self.p["setup"].open()
        pump(200)
        self.assertTrue(self.seen("archiveRow"))
        self.assertEqual(self.qml_errors(), [])

    def test_troubleshooting_offers_forever_only_the_two_logs(self):
        self.open_with("forever")
        self.debug("troubleshooting")
        ids = [a["id"] for a in self.lst("troubleshootingOverlay").property("actions").toVariant()]
        self.assertEqual(ids, ["logs", "session"])

    def test_starting_and_looking_around_in_forever_leaves_1_12_alone(self):
        before = tree(self.classic), tree(self.data)["config.json"]
        p = self.open_with("forever")
        p["launch"].refresh()
        for tab in self.tabs():
            p["app"].tab = tab
            pump(200)
        for panel in ("settings", "troubleshooting"):
            self.debug(panel)
        p["launch"].before_play()
        self.settle_news()
        self.stop()
        self.assertEqual((tree(self.classic), tree(self.data)["config.json"]), before)
        self.assertFalse(os.path.exists(os.path.join(self.data, "diagnostics")))


class TestTheSwitch(Window):
    def ready(self, client="classic"):
        p = self.open_with(client)
        pump(until=lambda: not p["game_client"].busy(), limit=5000)
        self.restarts = []
        p["game_client"].restart = lambda: self.restarts.append(p["settings"].get("active_client"))
        return p["game_client"]

    def test_a_click_saves_the_choice_and_restarts(self):
        self.ready()
        part = self.lst("segment_forever")
        QMetaObject.invokeMethod(part, "choose")
        pump(100)
        self.assertEqual(self.restarts, ["forever"])
        with open(os.path.join(self.data, "settings.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["active_client"], "forever")

    def test_the_client_in_use_and_an_unknown_one_do_nothing(self):
        bridge = self.ready()
        bridge.choose("classic")
        bridge.choose("retail")
        self.assertEqual((self.restarts, bridge.settings.get("active_client")), ([], "classic"))

    def test_not_while_something_is_being_written(self):
        bridge = self.ready()
        told = []
        bridge.tell = lambda title, body: told.append(title)
        host, general = self.p["host"], self.p["general_service"]
        self.assertFalse(bridge.busy())
        for owner, name, value in ((host, "_running", True), (host, "_addons_installing", {"pfUI"}), (host, "_btn_mode", "busy"),
                                   (host, "_mpq_busy", {"x"}), (self.p["setup_service"], "extracting", True),
                                   (self.p["client_update"].service, "state", "installing"), (self.p["cloud_service"], "busy", True)):
            old = getattr(owner, name)
            setattr(owner, name, value)
            try:
                bridge.choose("forever")
            finally:
                setattr(owner, name, old)
            self.assertEqual((self.restarts, len(told)), ([], 1), name)
            told.clear()
        self.assertEqual(bridge.settings.get("active_client"), "classic")
        self.assertTrue(general is not None and not bridge.busy())

    def test_a_choice_that_cannot_be_saved_does_not_restart(self):
        bridge = self.ready()
        told = []
        bridge.tell = lambda title, body: told.append(title)
        with mock.patch.object(bridge.settings, "flush", lambda: None):
            bridge.choose("forever")
        self.assertEqual((self.restarts, len(told), bridge.settings.get("active_client")), ([], 1, "classic"))


class TestTheSwitchFits(Window):
    def test_it_stays_in_the_header_and_clear_of_the_tabs_in_every_skin(self):
        self.open_with("classic", language="ruRU")
        for skin in sorted(self.p["manager"].skins):
            self.p["settings_bridge"].setSkin(skin)
            for width in (860, 1000, 1280):
                self.win.setProperty("width", width)
                pump(120)
                box = {n: self.rect(n) for n in ("clientSwitch", "navRow", "headerArea", "wordmark", "pageArea")}
                where = f"{skin} at {width}"
                sw = box["clientSwitch"]
                self.assertGreater(sw[2] - sw[0], 80, where)
                self.assertGreaterEqual(sw[1], box["wordmark"][3] - 1, where)
                self.assertGreaterEqual(sw[1], box["headerArea"][1], where)
                self.assertLessEqual(sw[3], box["headerArea"][3], where)
                self.assertLessEqual(sw[3], box["pageArea"][1] + 0.5, where)
                self.assertFalse(sw[0] < box["navRow"][2] and box["navRow"][0] < sw[2]
                                 and sw[1] < box["navRow"][3] and box["navRow"][1] < sw[3], where)

    def rect(self, name):
        it = self.lst(name)
        a, b = it.mapToScene(QPointF(0, 0)), it.mapToScene(QPointF(it.width(), it.height()))
        return a.x(), a.y(), b.x(), b.y()


RUN = """
import sys
from PySide6.QtCore import QTimer
from equpdater.core import single
from equpdater.qtui import main as m
real, acquire = m.build, single.SingleInstance.acquire
def build(argv=None):
    app, engine, p = real(argv)
    def switch():
        if p["game_client"].busy():
            return QTimer.singleShot(100, switch)
        p["game_client"].choose("forever")
    QTimer.singleShot(1500, switch)
    return app, engine, p
m.build = build
sys.exit(m.run([]))
"""


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestARealRestart(TwoClients, unittest.TestCase):
    def test_choosing_forever_ends_this_program_and_a_new_one_comes_up_in_forever(self):
        self.make_clients()
        marks = os.path.join(self.box, "marks.json")
        before = tree(self.classic), tree(self.data)["config.json"]
        env = {k: v for k, v in os.environ.items() if not k.startswith("EQU3_")}
        env.update(EQU3_DATA_DIR=self.data, EQU3_OFFLINE="1", EQU3_NO_SETUP="1", EQUPDATER_NO_LANGUAGE_PROMPT="1", EQU3_MARKS=marks,
                   EQUPDATER_NO_DEFENDER_PROMPT="1", EQUPDATER_NO_MIGRATION_PROMPT="1", QT_QPA_PLATFORM="offscreen",
                   QT_QUICK_BACKEND="software", EQU3_EXIT_AFTER_MS="12000", APPDATA=os.path.join(self.box, "appdata"))
        first = subprocess.run([sys.executable, "-c", RUN], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(first.returncode, 0, first.stderr)

        def client():
            try:
                with open(marks, encoding="utf-8") as f:
                    return json.load(f).get("client")
            except (OSError, ValueError):
                return None
        end = time.time() + 40
        while time.time() < end and client() != "forever":
            time.sleep(0.1)
        self.assertEqual(client(), "forever", first.stderr)               # (a second copy that met the lock would have ended before this)
        from equpdater.core.single import SingleInstance
        while time.time() < end:                                          # it ends by itself; its folder can go then
            lock = SingleInstance(self.data)
            if lock.acquire(wait=0.5):
                lock.release()
                break
        else:
            self.fail("the second program did not end")
        self.assertEqual((tree(self.classic), tree(self.data)["config.json"]), before)


if __name__ == "__main__":
    unittest.main()
