"""The launcher tells the player about a newer EqUpdater: a footer link, and one question each time it is opened."""
import os
import unittest
from unittest import mock

from equpdater.core import update_check as U
from tests.test_v3_beta2_ui import SKIN_IDS, UI, rect
from tests.test_v3_qt import HAVE_QT, pump


class TestNewerVersion(unittest.TestCase):
    def ask(self, tag, current="3.0"):
        with mock.patch.dict(os.environ, {"EQU3_OFFLINE": "", "EQUPDATER_OFFLINE": ""}):
            return U.newer_version(current, fetch=lambda: tag)

    def test_a_beta_is_offered_its_final_release_and_nothing_older(self):
        for tag, want in (("v2.1.4", ""), ("v3.0", "3.0"), ("v3.0.1", "3.0.1")):
            self.assertEqual(self.ask(tag, "3.0.0-beta.3"), want, tag)

    def test_only_a_higher_released_version_counts(self):
        self.assertEqual(self.ask("v3.0.1"), "3.0.1")
        self.assertEqual(self.ask("v3.1"), "3.1")
        for tag in ("v3.0", "v3.0.0", "v2.1.4", "v3.1.0-beta.1", "", None, "latest"):
            self.assertEqual(self.ask(tag), "", tag)

    def test_failures_and_offline_runs_say_nothing(self):
        def boom():
            raise OSError("no network")
        with mock.patch.dict(os.environ, {"EQU3_OFFLINE": "", "EQUPDATER_OFFLINE": ""}):
            self.assertEqual(U.newer_version("3.0", fetch=boom), "")
        with mock.patch.dict(os.environ, {"EQU3_OFFLINE": "1"}):
            self.assertEqual(U.newer_version("3.0", fetch=lambda: self.fail("asked while offline")), "")

    def test_each_system_downloads_its_own_file(self):
        self.assertTrue(U.download_url(True).endswith("/releases/latest/download/EqUpdater-Windows-Installer.exe"))
        self.assertTrue(U.download_url(False).endswith("/releases/latest/download/EqUpdater-Linux-x86_64.AppImage"))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestUpdatePrompt(UI):
    def test_the_footer_link_fits_in_every_skin(self):
        for sid in SKIN_IDS:
            self.skin = sid
            try:
                self.stop()
            except Exception:
                pass
            p = self.start()
            self.win.setProperty("width", 860)
            self.win.setProperty("height", 600)
            from PySide6.QtCore import QObject
            link = self.win.findChild(QObject, "launcherUpdate")
            self.assertFalse(link.isVisible(), sid)
            p["app"].setUpdateVersion("3.0.1")
            pump(250)
            self.assertTrue(link.isVisible(), sid)
            self.assertIn("3.0.1", link.property("text"))
            play = rect(self.win.findChild(QObject, "playButton"))
            r = rect(link)
            self.assertTrue(r[0] >= play[2] and r[2] <= 860, (sid, r, play))

    def test_the_question_is_asked_once_per_launch_and_download_only_on_yes(self):
        from equpdater.qtui import main
        from equpdater.core import update_check as checker      # looked up now: other tests reload modules, and main sees the current one
        p = self.start()
        p["settings"].set("setup_seen", True)
        p["setup"].close()
        asked, opened = [], []
        answer = [False]
        p["dialog"].auto = lambda kind, t, b: asked.append(b) or answer[0]
        p["app"].openUrl = opened.append
        with mock.patch.object(checker, "newer_version", lambda: "3.0.1"), \
                mock.patch.object(p["general"], "promptLanguageIfNeeded", lambda: False), \
                mock.patch.object(p["app"], "downloadUpdate", lambda: opened.append(1)):
            main.check_for_launcher_update(p)
            pump(until=lambda: asked, limit=4000)
            main.check_for_launcher_update(p)
            pump(300)
            self.assertEqual((len(asked), opened), (1, []))
            answer[0] = True
            p.pop("update_asked")                          # the next launch
            main.check_for_launcher_update(p)
            pump(until=lambda: opened, limit=4000)
        self.assertEqual(opened, [1])
        self.assertIn("v3.0.1", asked[0])


if __name__ == "__main__":
    unittest.main()
