"""The PLAY arrow's drop-down toggles like the Skin and Font selectors: closed -> open, open -> closed (and it STAYS closed), a press
anywhere else, Escape or choosing an option closes it. It used to close and immediately re-open on the second click on the arrow
(the popup closed on the press, then the click saw it closed and opened it). Real mouse and key events, offscreen Qt."""
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS
from tests.test_v3_qt import HAVE_QT, Base, TestPlayPipeline, pump
from tests.test_v3_social_qt import find

if HAVE_QT:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestPlayMenuToggles(Base):
    setup_game = TestPlayPipeline.setup_game                                  # (without running that class's own tests again)

    def stop(self):
        try:
            super().stop()
        except RuntimeError:
            pass

    def ready(self, skin=None):
        if skin:
            self.skin = skin
        p, game = self.setup_game()
        self.win.setProperty("width", 1000)
        self.win.setProperty("height", 700)
        pump(200)
        return p

    def arrow(self):
        return find(self.win, "playArrow")

    def press(self, item, dx=0.5, dy=0.5, wait=350):
        pt = item.mapToScene(QPointF(item.width() * dx, item.height() * dy))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
        pump(wait)

    def is_open(self):
        pop = self.win.findChild(QObject, "playMenu")
        return bool(pop is not None and pop.property("opened"))

    def test_the_arrow_opens_it_and_the_same_arrow_closes_it_and_it_stays_closed(self):
        self.ready()
        self.assertFalse(self.is_open())
        self.press(self.arrow())
        self.assertTrue(self.is_open(), "the first click opens it")
        self.press(self.arrow())
        self.assertFalse(self.is_open(), "the second click closes it ...")
        pump(600)
        self.assertFalse(self.is_open(), "... and it does not re-open")
        self.press(self.arrow())
        self.assertTrue(self.is_open(), "a third click opens it again")

    def test_a_click_elsewhere_or_escape_closes_it(self):
        p = self.ready()
        self.press(self.arrow())
        self.assertTrue(self.is_open())
        self.press(find(self.win, "footerArea"), dx=0.55, dy=0.1)               # empty footer space
        self.assertFalse(self.is_open(), "a press anywhere else closes it")
        self.press(self.arrow())
        self.assertTrue(self.is_open())
        QTest.keyClick(self.win, Qt.Key_Escape)
        pump(300)
        self.assertFalse(self.is_open(), "Escape closes it")

    def test_choosing_an_option_closes_it(self):
        p = self.ready()
        self.press(self.arrow())
        self.assertTrue(self.is_open())
        pop = self.win.findChild(QObject, "playMenu")
        pop.chosen.emit("VanillaFixes.exe")                                   # what a click on a row does
        pump(300)
        self.assertFalse(self.is_open())

    def test_it_toggles_the_same_way_in_every_skin(self):
        for sid in SKIN_IDS:
            with self.subTest(skin=sid):
                try:
                    self.stop()
                except Exception:
                    pass
                self.ready(sid)
                self.press(self.arrow())
                self.assertTrue(self.is_open())
                self.press(self.arrow())
                pump(500)
                self.assertFalse(self.is_open())


if __name__ == "__main__":
    unittest.main()
