"""Settings -> GAME FOLDER: the path cleaner (typed, pasted, picked, URL-encoded, UNC, Wine) and what changing it does.
Pure Python: no window."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equpdater import platforms                                   # noqa: E402
from equpdater.core.settings_service import GeneralService             # noqa: E402

clean = GeneralService.clean_game_path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestCleanPath(unittest.TestCase):
    def test_spaces_and_quotes_go(self):
        self.assertEqual(clean('  "' + os.path.join("x", "y") + '"  '), os.path.join("x", "y"))
        self.assertEqual(clean("   "), "")
        self.assertEqual(clean(None), "")

    def test_a_trailing_separator_does_not_matter(self):
        self.assertEqual(clean(os.path.join("a", "b") + os.sep), os.path.join("a", "b"))

    @unittest.skipUnless(sys.platform == "win32", "Windows path forms")
    def test_windows_forms(self):
        self.assertEqual(clean("file:///D:/Octo%20wow"), "D:\\Octo wow")
        self.assertEqual(clean("D:/Games/Octo"), "D:\\Games\\Octo")
        self.assertEqual(clean("file://srv/share/a%20b"), "\\\\srv\\share\\a b")
        self.assertEqual(clean("\\\\srv\\share\\a"), "\\\\srv\\share\\a")

    @unittest.skipIf(sys.platform == "win32", "Linux/Wine path forms")
    def test_linux_and_wine_forms(self):
        self.assertEqual(clean("file:///home/me/My%20Game"), "/home/me/My Game")
        self.assertEqual(clean("Z:\\home\\me\\game"), "/home/me/game")
        self.assertEqual(clean("z:/home/me/game"), "/home/me/game")

    def test_a_url_with_a_leading_slash_loses_nothing_on_linux_style_paths(self):
        with mock.patch.object(platforms, "WINDOWS", False):
            self.assertEqual(clean("file:///home/me/g"), os.path.normpath("/home/me/g"))


class TestChange(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.game = os.path.join(self.d, "game")
        os.makedirs(self.game)
        self.store = {"game_dir": self.game}
        store = self.store

        class S:
            def get(_s, k, d=None):
                return store.get(k, d)

            def set(_s, k, v):
                store[k] = v
        host = mock.Mock()
        self.host = host
        self.svc = GeneralService(host, S(), mock.Mock())

    def test_messages_are_short_and_nothing_changes_on_refusal(self):
        f = os.path.join(self.d, "a.txt")
        open(f, "w").close()
        self.assertEqual(self.svc.change_game_dir(""), "Choose a folder.")
        self.assertEqual(self.svc.change_game_dir(f), "That is a file, not a folder.")
        self.assertEqual(self.svc.change_game_dir(os.path.join(self.d, "nope")), "That folder does not exist.")
        self.host._game_folder_changed.assert_not_called()
        self.assertEqual(self.store["game_dir"], self.game)

    def test_the_same_folder_in_any_spelling_resets_nothing(self):
        for spelling in (self.game, self.game + os.sep, '"' + self.game + '"', "  " + self.game):
            self.assertEqual(self.svc.change_game_dir(spelling), "")
        self.host._game_folder_changed.assert_not_called()
        self.host._offer_av_exclusion.assert_not_called()

    def test_a_different_folder_switches_once(self):
        other = os.path.join(self.d, "other")
        os.makedirs(other)
        self.assertEqual(self.svc.change_game_dir(other), "")
        self.assertEqual(self.store["game_dir"], os.path.normpath(other))
        self.host._game_folder_changed.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "file:// drive URLs")
    def test_a_folder_dialog_url_is_accepted(self):
        other = os.path.join(self.d, "with space")
        os.makedirs(other)
        url = "file:///" + other.replace("\\", "/").replace(" ", "%20")
        self.assertEqual(self.svc.change_game_dir(url), "")
        self.assertEqual(os.path.normcase(self.store["game_dir"]), os.path.normcase(other))


class TestRow(unittest.TestCase):
    qml = open(os.path.join(ROOT, "equpdater", "qtui", "qml", "SettingsOverlay.qml"), encoding="utf-8").read()

    def test_the_row_is_path_folder_find_game_with_no_browse_button(self):
        q = self.qml
        self.assertNotIn('app.t("Change")', q)
        self.assertNotIn('app.t("Find")', q)
        self.assertNotIn("browseButton", q)
        order = [q.index(x) for x in ('objectName: "gameDirField"', 'objectName: "openFolderButton"',
                                      'objectName: "findGameButton"')]
        self.assertEqual(order, sorted(order))
        self.assertIn('app.t("Find game")', q)
        self.assertIn("onAccepted: root.folderError = general.changeGameDir(text)", q)
        self.assertIn("press Enter", q)


if __name__ == "__main__":
    unittest.main()
