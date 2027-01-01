"""The footer's left side: PLAY (UPDATE while the game client is behind), EqVoice's microphone, download updates, players online. Real QML
(offscreen Qt). EqVoice's setup, its program and the game client's files are stand-ins: nothing is installed or started."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests.test_v3_beta2_ui import SKIN_IDS, rect
from tests.test_v3_qt import Base, HAVE_QT, pump, walk

if HAVE_QT:
    from PySide6.QtCore import QObject, QPointF, Qt
    from PySide6.QtTest import QTest


class Footer(Base):
    def named(self, name):
        return next((i for i in walk(self.win.property("contentItem")) if i.objectName() == name), None) or self.win.findChild(QObject, name)

    def click(self, item, button=None):
        QTest.mouseClick(self.win, button or Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
        pump(300)

    def patch(self, target, name, value):
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)


@unittest.skipUnless(HAVE_QT and os.name == "nt", "a Windows program")
class TestTheMicrophone(Footer):
    def begin(self):
        p = self.start()
        self.voice = p["voice_service"]
        self.host = p["host"]
        from equpdater import platforms
        from equpdater.core import mods, program_mod
        self.here, self.started, self.installs, self.said = False, [], [], []
        self.patch(self.voice, "_client", lambda: "C:\\Game")
        self.patch(mods, "mod_files_on_disk", lambda mod, client: self.here)
        self.patch(program_mod, "installed", lambda mod, client: {"dir": "C:\\P", "exe": "C:\\P\\EqVoice.exe", "version": "1.1.0"} if self.here else None)
        self.patch(platforms, "spawn_detached", lambda argv, **kw: self.started.append(argv))
        self.patch(self.host, "_mod_install", self.fake_install)
        self.patch(self.host, "_show_error", lambda title, text: self.said.append(text))
        self.patch(self.host, "_show_info", lambda title, text: self.said.append(text))
        p["voice"].refresh()
        pump(80)
        return p

    def fake_install(self, mod_id):
        self.installs.append(mod_id)
        self.host._btn_mode = "busy"

    def finish(self, here, error=None):
        from equpdater import config
        self.here = here
        config.update_config(lambda c: c.setdefault("mods", {}).__setitem__("EqVoice", {"managed": here, "error": error}))
        self.host._btn_mode = "play"
        self.voice.finished()
        pump(80)

    def install(self, mic, button=Qt.MouseButton.LeftButton):
        """A click opens the menu; Install is chosen there."""
        self.click(mic, button)
        self.assertTrue(self.named("voiceMenu").property("showing"))
        self.assertEqual((self.installs[1:], self.started), ([], []))          # the click alone starts nothing
        self.named("voiceMenu").close()
        self.p["voice"].choose("install")
        pump(80)

    def test_faded_until_installed_from_its_menu_and_then_it_is_started(self):
        self.begin()
        mic = self.named("voiceButton")
        self.assertTrue(mic.property("visible") and mic.property("faded") and mic.property("alert"))      # "!" until installed
        self.install(mic)
        self.assertEqual((self.installs, self.started), (["EqVoice"], []))
        self.assertTrue(mic.property("busy"))
        self.click(mic)                                                   # while it installs, a click starts nothing twice
        self.assertEqual(self.installs, ["EqVoice"])
        self.finish(True)
        self.assertEqual(self.started, [])                                # the 1.12 game starts it itself
        self.assertEqual((mic.property("faded"), mic.property("busy"), mic.property("alert"), self.said), (False, False, False, []))
        self.assertTrue(mic.property("ok") and not mic.property("update"))      # a green tick
        self.assertEqual(mic.property("tip"), "Proximity voice chat enabled\nType /vc in-game to open the UI.")
        self.assertIn("EqVoice is installed", self.p["app"].statusText)
        for button in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):     # either click opens the menu
            self.click(mic, button)
            self.assertTrue(self.named("voiceMenu").property("showing"))
            self.named("voiceMenu").close()
            pump(300)
        self.assertEqual((self.installs, self.started), (["EqVoice"], []))

    def test_a_newer_release_turns_the_tick_into_a_download_arrow(self):
        self.begin()
        self.finish(True)
        mic = self.named("voiceButton")
        self.voice.update = True
        self.voice.on_change()
        pump(80)
        shown = {n: mic.findChild(QObject, n).property("visible") for n in ("updateBadge", "okBadge", "roundBadge")}
        self.assertEqual(shown, {"updateBadge": True, "okBadge": False, "roundBadge": False})
        self.assertIn("A new version of EqVoice is available.", mic.property("tip"))
        self.assertIn("update", [e.get("id") for e in self.p["voice"].entries])

    def test_a_failure_says_why_and_the_next_click_tries_again(self):
        self.begin()
        mic = self.named("voiceButton")
        self.install(mic)
        self.finish(False, "Close the game first.")
        self.assertEqual((self.said, self.started), (["Close the game first."], []))
        self.assertTrue(mic.property("alert") and mic.property("faded"))
        self.assertIn("Close the game first.", mic.property("tip"))
        self.p["voice"].choose("install")
        self.assertEqual(self.installs, ["EqVoice", "EqVoice"])

    def test_a_release_that_is_not_out_yet_is_said(self):
        from equpdater.core import program_mod
        self.begin()
        self.patch(program_mod, "waiting_for_release", lambda mod: "version 1.1.0 is not released yet")
        self.install(self.named("voiceButton"))
        self.finish(False)
        self.assertEqual(self.said, ["EqVoice cannot be installed yet: version 1.1.0 is not released yet."])

    def test_other_installs_ending_do_not_start_it(self):
        self.begin()
        self.finish(True)
        self.assertEqual((self.started, self.said), ([], []))

    def test_a_right_click_offers_to_remove_it(self):
        self.begin()
        self.finish(True)
        removed = []
        self.patch(self.host, "_mod_uninstall", removed.append)
        mic = self.named("voiceButton")
        self.click(mic, Qt.MouseButton.RightButton)
        self.assertEqual(self.started, [])
        self.assertTrue(self.named("voiceMenu").property("showing"))
        self.assertEqual([e.get("id") for e in self.p["voice"].entries], ["page", None, "uninstall"])
        self.p["voice"].choose("uninstall")
        self.assertEqual(removed, ["EqVoice"])

    def test_its_update_is_counted_by_the_download_button_and_not_on_the_mods_tab(self):
        p = self.begin()
        p["app"].setModUpdates(2, 1)
        self.assertEqual((p["app"].modUpdates, p["app"].updateAllCount), (1, 2))

    def test_not_for_the_forever_client(self):
        p = self.begin()
        from equpdater.qtui.eqvoice_bridge import EqVoiceBridge
        self.assertTrue(p["voice"].available)
        self.assertFalse(EqVoiceBridge(self.voice, False, p["app"]).available)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestUpdateInPlaceOfPlay(Footer):
    def client(self, state, why="outdated"):
        from equpdater.core import clientupdate as cu
        s = self.p["client_update"].service
        s.state, s.message = state, "1 file is out of date."
        s.report = cu.Report("v", {"Data/patch.MPQ": why}) if why else cu.Report("v", {})
        self.p["client_update"].changed.emit()
        pump(120)

    def test_play_reads_update_and_a_click_opens_the_window_instead_of_the_game(self):
        p = self.start()
        started = []
        self.patch(p["launch"], "play", lambda: started.append(1))
        play = self.named("playButton")
        self.client("current", None)
        self.assertEqual((play.property("update"), play.property("text")), (False, p["launch"].playText))
        for why in ("outdated", "missing"):
            self.client("available", why)
            self.assertEqual((play.property("update"), play.property("text")), (True, "UPDATE"), why)
        self.click(next(i for i in walk(play) if i.property("kind") == "button.update"))
        self.assertTrue(p["client_update"].isOpen)
        self.assertTrue(self.named("clientUpdateFolder").property("visible"))
        p["client_update"].close()
        self.client("installing")
        self.assertEqual(play.property("text"), "Updating…")
        self.client("current", None)
        self.assertFalse(play.property("update"))

    def test_a_file_that_only_needs_checking_leaves_play_alone(self):
        self.start()
        self.client("available", "suspect")
        self.assertFalse(self.named("playButton").property("update"))
        self.assertTrue(self.named("clientUpdateNotice").property("visible"))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestTheOrder(Footer):
    def test_play_microphone_updates_players_and_nothing_overlaps_at_the_smallest_window(self):
        from equpdater.core import clientupdate as cu
        names = [n for n in ("playButton", "voiceButton", "updateAllButton", "serverChip", "launcherUpdate", "footerLink_discord", "footerLink_support")
                 if n != "voiceButton" or os.name == "nt"]
        data = tempfile.mkdtemp(prefix="equ-footer-")
        self.addCleanup(shutil.rmtree, data, True)
        for lang in ("enUS", "deDE", "esES", "ptBR", "ruRU", "zhCN"):
            with open(os.path.join(data, "settings.json"), "w", encoding="utf-8") as f:
                json.dump({"_schema": 1, "imported_from_2x": True, "ui_locale": lang}, f)
            p = self.start(data_dir=data)
            p["app"].setModUpdates(12)
            p["app"].setUpdateVersion("3.99.99")
            s = p["client_update"].service
            self.win.setProperty("width", 860)
            self.win.setProperty("height", 600)
            for sid in SKIN_IDS:
                p["settings_bridge"].setSkin(sid)
                for state in ("current", "available", "installing"):
                    s.state, s.report = state, cu.Report("v", {"Data/patch.MPQ": "outdated"})
                    p["client_update"].changed.emit()
                    pump(120)
                    boxes = [rect(self.named(n)) for n in names]
                    for a, b, left, right in zip(names, names[1:], boxes, boxes[1:]):
                        self.assertLessEqual(left[2], right[0], (sid, lang, state, a, b))
                    self.assertLessEqual(boxes[-1][2], 860, sid)
            self.assertEqual(self.qml_errors(), [])


if __name__ == "__main__":
    unittest.main()
