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
    from PySide6.QtCore import QMetaObject, QPointF, Qt, QTimer
    from PySide6.QtTest import QTest

TABS = ["news", "tweaks", "addons", "mods", "mpq"]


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
        self.assertEqual(self.tabs(), TABS)
        for page, words in (("mods", "cannot load mods"), ("mpq", "does not read MPQ")):
            self.p["app"].setProperty("tab", page)
            pump(400)
            said = [i for i in self.named("notForClient") if i.isVisible()]
            self.assertEqual(len(said), 1, page)
            self.assertIn(words, said[0].property("text"))
        self.p["app"].setProperty("tab", "news")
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
        self.assertEqual(self.tabs(), TABS)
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
        self.restarts, self.asked, self.answer = [], [], True
        p["game_client"].restart = lambda text: self.restarts.append((p["settings"].get("active_client"), text))
        p["game_client"].confirm = lambda *words: self.asked.append(words) or self.answer
        return p["game_client"]

    def saved(self):
        with open(os.path.join(self.data, "settings.json"), encoding="utf-8") as f:
            return json.load(f)["active_client"]

    def click_the_other(self, answer):
        """Click the other client with the real question on screen; ``answer`` gets the window to deal with it."""
        self.p["game_client"].confirm = lambda title, body, action: self.p["dialog"].ask("ok_cancel", title, body, action)
        QTimer.singleShot(500, answer)
        QMetaObject.invokeMethod(self.lst("segment_forever"), "choose")
        pump(300)

    def press(self, name):
        it = self.lst(name)
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, it.mapToScene(QPointF(it.width() / 2, it.height() / 2)).toPoint())

    def test_a_click_asks_first_then_saves_the_choice_and_restarts(self):
        bridge = self.ready()
        seen = {}

        def answer():
            seen.update(yes=self.lst("dialogYes").property("text"), no=self.lst("dialogNo").property("text"),
                        words=[i.property("text") for i in walk(self.lst("dialogHost")) if i.property("text")],
                        kind=self.lst("dialogYes").property("kind"), at=(self.x("dialogNo"), self.x("dialogYes")), saved=self.saved())
            self.press("dialogYes")
        self.click_the_other(answer)
        self.assertEqual((seen["yes"], seen["no"], seen["kind"], seen["saved"]), ("Switch to Forever", "Cancel", "button.primary", "classic"))
        self.assertLess(*seen["at"])                                               # Cancel first, the button that does it last
        self.assertIn("Switch to Forever?", seen["words"])
        self.assertTrue(any("EqUpdater restarts for Forever" in w for w in seen["words"]))
        self.assertEqual(self.restarts, [("forever", "Switching to Forever…")])
        self.assertEqual((self.saved(), bridge.selected), ("forever", "forever"))
        self.assertEqual(self.qml_errors(), [])

    def x(self, name):
        return self.lst(name).mapToScene(QPointF(0, 0)).x()

    def test_cancel_and_escape_change_nothing(self):
        bridge = self.ready()
        for answer in (lambda: self.press("dialogNo"), lambda: QTest.keyClick(self.win, Qt.Key_Escape)):
            self.click_the_other(answer)
            self.assertEqual((self.restarts, self.saved(), bridge.selected), ([], "classic", "classic"))

    def test_work_that_starts_while_the_question_is_open_still_stops_the_switch(self):
        bridge = self.ready()
        told, busy = [], []
        bridge.tell, bridge.busy = lambda title, body: told.append(title), lambda: bool(busy)
        bridge.confirm = lambda *words: busy.append(1) or True
        bridge.choose("forever")
        self.assertEqual((self.restarts, len(told), self.saved()), ([], 1, "classic"))

    def test_the_thumb_slides_and_can_be_caught_on_the_way(self):
        bridge = self.ready()
        thumb, here, there = (self.lst(n) for n in ("segmentThumb", "segment_classic", "segment_forever"))
        self.assertEqual((thumb.x(), thumb.width()), (here.x(), here.width()))
        bridge.choose("forever")
        self.assertLess(thumb.x(), there.x())                                      # on its way, not there at once
        self.assertTrue(pump(until=lambda: thumb.x() > here.x(), limit=1000))
        bridge._selected = "classic"
        bridge.selectedChanged.emit()                                              # changed our mind half way: it turns round where it is
        self.assertGreater(thumb.x(), here.x())
        self.assertTrue(pump(until=lambda: (thumb.x(), thumb.width()) == (here.x(), here.width()), limit=1000))
        self.p["settings_bridge"].animatedBackground = False
        bridge._selected = "forever"
        bridge.selectedChanged.emit()
        self.assertEqual((thumb.x(), thumb.width()), (there.x(), there.width()))   # no movement wanted: at once

    def test_the_cover_hides_and_blocks_the_window_until_the_restart(self):
        self.ready()
        app, cover = self.p["app"], self.lst("cover")
        self.assertFalse(cover.isVisible())
        app.cover("Switching to Forever…")
        self.assertTrue(pump(until=lambda: cover.opacity() == 1, limit=1000))
        self.assertEqual(self.lst("coverText").property("text"), "Switching to Forever…")
        tab = app.tab
        nav = self.lst("navRow")
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, nav.mapToScene(QPointF(nav.width() - 8, nav.height() / 2)).toPoint())
        pump(100)
        self.assertEqual(app.tab, tab)
        app.uncover()
        self.assertTrue(pump(until=lambda: not cover.isVisible(), limit=1000))

    def test_the_client_in_use_and_an_unknown_one_do_nothing(self):
        bridge = self.ready()
        bridge.choose("classic")
        bridge.choose("retail")
        self.assertEqual((self.restarts, self.asked, bridge.settings.get("active_client")), ([], [], "classic"))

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
            self.assertEqual((self.restarts, self.asked, len(told)), ([], [], 1), name)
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
    def test_it_sits_under_play_from_where_the_pills_flat_edge_starts_in_every_skin(self):
        self.open_with("classic", language="ruRU")
        for skin in sorted(self.p["manager"].skins):
            self.p["settings_bridge"].setSkin(skin)
            for width in (860, 1000, 1280):
                self.win.setProperty("width", width)
                pump(120)
                box = {n: self.rect(n) for n in ("clientSwitch", "playButton", "footerArea")}
                where = f"{skin} at {width}"
                sw, play, foot = box["clientSwitch"], box["playButton"], box["footerArea"]
                self.assertGreater(sw[2] - sw[0], 80, where)
                self.assertAlmostEqual((sw[0] + sw[2]) / 2, (play[0] + play[2]) / 2, delta=1, msg=where)    # centred under PLAY
                self.assertGreaterEqual(sw[1], play[3], where)                      # under PLAY
                for name in ("serverChip", "voiceButton", "updateAllButton", "footerLink_discord", "footerLink_support"):
                    link = self.rect(name)                                          # level with the middle of PLAY
                    self.assertAlmostEqual((link[1] + link[3]) / 2, (play[1] + play[3]) / 2, delta=1.5, msg=f"{where} {name}")
                self.assertLessEqual(sw[3], foot[3], where)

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
        engine.rootObjects()[0].setGeometry(37, 41, 900, 640)
        p["dialog"].auto = lambda kind, title, body: True
        p["game_client"].choose("forever")
    QTimer.singleShot(1500, switch)
    return app, engine, p
m.build = build
sys.exit(m.run([]))
"""


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestARealRestart(TwoClients, unittest.TestCase):
    def watch(self, note, places):
        end = time.time() + 50
        while time.time() < end and not places:
            try:
                with open(note, encoding="utf-8") as f:
                    places.append(json.load(f))
            except (OSError, ValueError):
                time.sleep(0.01)

    def test_the_successor_opens_where_the_last_window_was_under_its_cover(self):
        from equpdater.qtui import main as qmain
        self.make_clients()
        note = write(os.path.join(self.box, "note.json"), json.dumps(
            {"x": 30, "y": 40, "width": 900, "height": 640, "maximized": False, "text": "Switching to Forever…"}))
        engine, shell = mock.Mock(), mock.Mock()
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.instance() or QGuiApplication([])
        with mock.patch.dict(os.environ, {"EQU3_HANDOVER": note}):
            shown = qmain.arrive(engine, shell)
            self.assertNotIn("EQU3_HANDOVER", os.environ)                 # nothing we start may take itself for a successor
        engine.setInitialProperties.assert_called_once_with({"x": 30, "y": 40, "width": 900, "height": 640})
        shell.cover.assert_called_once_with("Switching to Forever…")
        self.assertTrue(os.path.exists(note))
        shown()
        self.assertFalse(os.path.exists(note))
        shell.uncover.assert_called_once_with()

    def test_choosing_forever_ends_this_program_and_a_new_one_comes_up_in_forever(self):
        self.make_clients()
        marks = os.path.join(self.box, "marks.json")
        before = tree(self.classic), tree(self.data)["config.json"]
        env = {k: v for k, v in os.environ.items() if not k.startswith("EQU3_")}
        env.update(EQU3_DATA_DIR=self.data, EQU3_OFFLINE="1", EQU3_NO_SETUP="1", EQUPDATER_NO_LANGUAGE_PROMPT="1", EQU3_MARKS=marks,
                   EQUPDATER_NO_DEFENDER_PROMPT="1", EQUPDATER_NO_MIGRATION_PROMPT="1", QT_QPA_PLATFORM="offscreen",
                   QT_QUICK_BACKEND="software", EQU3_EXIT_AFTER_MS="12000", APPDATA=os.path.join(self.box, "appdata"))
        note, places = os.path.join(self.data, "handover.json"), []
        import threading
        threading.Thread(target=lambda: self.watch(note, places), daemon=True).start()
        first = subprocess.run([sys.executable, "-c", RUN], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(first.returncode, 0, first.stderr)
        text = places and places[0].pop("text")
        self.assertEqual(places, [{"x": 37, "y": 41, "width": 900, "height": 640, "maximized": False}])
        self.assertIn("Forever", text)
        self.assertFalse(os.path.exists(note))                            # the new window was up before the old one went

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
