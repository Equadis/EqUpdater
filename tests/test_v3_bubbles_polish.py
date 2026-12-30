"""Bubbles: round shapes, the bright yellow, bubbles behind the windows, and the "EqUpdater" wordmark in two colours."""
import os
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS, UI
from tests.test_v3_qt import HAVE_QT, pump, walk
from tests.test_v3_social_qt import find

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestBubblesTheme(unittest.TestCase):
    def test_the_skin_has_round_shapes_and_bubbles_behind_its_windows(self):
        from equpdater.core import skin as S
        t = S.discover(os.path.join(ROOT, "skins"))["bubbles"].theme
        self.assertGreaterEqual(t["components"]["button"]["radius"], 100)                # a pill whatever its height
        self.assertGreaterEqual(t["components"]["panel"]["radius"], 12)
        self.assertTrue(t["background"]["bubbles"])
        self.assertEqual(t["components"]["button.primary"]["colors"]["normal"], "#ffd23f")      # the installer's yellow


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestWordmark(UI):
    def test_eq_is_the_title_colour_and_updater_the_yellow_in_every_skin(self):
        for sid in SKIN_IDS:
            self.start(skin=sid)
            eq, up = find(self.win, "wordmarkEq"), find(self.win, "wordmarkUpdater")
            self.assertEqual((eq.property("text"), up.property("text")), ("Eq", "Updater"), sid)
            self.assertNotEqual(eq.property("color").name().lower(), up.property("color").name().lower(), sid)
            self.assertIn(up.property("color").name().lower(), ("#c99a3d", "#9a6f14"), sid)
            self.assertEqual(eq.mapToScene(eq.boundingRect().topRight()).x() <= up.mapToScene(up.boundingRect().topLeft()).x() + 1, True, sid)
            self.stop()
            for k in ("win", "engine", "p", "app"):
                self.__dict__.pop(k, None)

    def test_a_panel_is_drawn_with_round_corners(self):
        self.start(skin="bubbles")
        pump(300)
        panels = [i for i in walk(self.win.property("contentItem")) if i.metaObject().className().startswith("QQuickRectangle")
                  and i.width() > 200 and i.height() > 200 and i.property("radius") >= 12]
        self.assertTrue(panels)


if __name__ == "__main__":
    unittest.main()
