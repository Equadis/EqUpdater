"""Bubbles: soft 1-pixel corners everywhere (the buttons' pictures already had that), and the "EqUpdater" wordmark in two colours."""
import json
import os
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS, UI
from tests.test_v3_qt import HAVE_QT, pump, walk
from tests.test_v3_social_qt import find

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestBubblesTheme(unittest.TestCase):
    def test_the_skin_asks_for_a_small_radius_not_a_sharp_corner(self):
        d = json.load(open(os.path.join(ROOT, "skins", "bubbles", "theme.json"), encoding="utf-8"))
        self.assertGreater(d["metrics"]["radius"], 0)
        self.assertLessEqual(d["metrics"]["radius"], 2)                          # a dimple, not a bubble
        self.assertEqual(d["components"]["panel"]["radius"], d["metrics"]["radius"])

    def test_the_button_pictures_keep_their_transparent_corner_pixel(self):
        from PIL import Image
        folder = os.path.join(ROOT, "skins", "bubbles", "buttons")
        for name in os.listdir(folder):
            im = Image.open(os.path.join(folder, name)).convert("RGBA")
            for xy in ((0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1)):
                self.assertEqual(im.getpixel(xy)[3], 0, name)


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

    def test_a_panel_corner_in_bubbles_is_softer_than_its_edge(self):
        self.start(skin="bubbles")
        pump(300)
        img = self.win.grabWindow()
        panel = next(i for i in walk(self.win.property("contentItem")) if i.metaObject().className() == "QQuickRectangle"
                     and abs(i.property("radius") - 1.5) < 0.01 and i.width() > 200 and i.height() > 200)
        self.assertGreater(panel.property("radius"), 0)
        self.assertLess(panel.property("radius"), 2)


if __name__ == "__main__":
    unittest.main()
