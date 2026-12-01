"""The server status / player count drop-down behaves like the Font and Skin selectors: the chip opens it and closes it,
a click elsewhere or Escape closes it, opening another drop-down closes it, and it stays inside the window. Real mouse and
key events (offscreen Qt), every skin, at the smallest window."""

import unittest

from tests.test_v3_beta2_ui import SKIN_IDS
from tests.test_v3_qt import HAVE_QT, TestServerChip, pump
from tests.test_v3_social_qt import find

if HAVE_QT:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestServerDropdown(TestServerChip):
    W, H = 860, 600

    def stop(self):
        try:
            super().stop()
        except RuntimeError:                                        # already stopped between skins
            pass

    def setUp(self):
        super().setUp()
        self.fixture()

    def ready(self, skin=None):
        if skin:
            self.skin = skin
        p = self.start()
        self.win.setProperty("width", self.W)
        self.win.setProperty("height", self.H)
        p["server"].start()
        pump(until=lambda: p["server"].hasData, limit=6000)
        pump(150)
        return p

    def popup(self):
        return self.win.findChild(QObject, "serverPopover")

    def opened(self):
        pop = self.popup()
        return bool(pop is not None and pop.property("visible") and pop.window() is not None and
                    self.chip().findChild(QObject, "serverPopover") is not None and self.is_open())

    def is_open(self):
        from PySide6.QtCore import QObject as O
        for o in self.chip().children():
            if o.metaObject().className().startswith("QQuickPopup") or hasattr(o, "isOpened") or "Popup" in o.metaObject().className():
                return bool(o.property("opened"))
        return False

    def click(self, item):
        pt = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
        pump(350)

    def click_at(self, x, y):
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y)))
        pump(350)

    def test_the_chip_opens_it_and_the_same_chip_closes_it(self):
        self.ready()
        chip = self.chip()
        self.click(chip)
        self.assertTrue(self.is_open())
        self.click(chip)
        self.assertFalse(self.is_open())                           # the second click closes: it does not reopen
        self.click(chip)
        self.assertTrue(self.is_open())
        self.click(chip)
        self.assertFalse(self.is_open())

    def test_a_click_outside_or_escape_closes_it(self):
        self.ready()
        self.click(self.chip())
        self.assertTrue(self.is_open())
        self.click_at(300, 200)                                    # somewhere else in the window
        self.assertFalse(self.is_open())
        self.click(self.chip())
        QTest.keyClick(self.win, Qt.Key_Escape)
        pump(300)
        self.assertFalse(self.is_open())

    def test_opening_another_dropdown_closes_it_and_the_other_way_round(self):
        from tests.test_v3_social_qt import FakeAuth
        p = self.ready()
        p["account_service"].provider = FakeAuth()
        p["account"].signIn()
        pump(until=lambda: p["account"].signedIn, limit=5000)
        pump(200)
        menu = self.win.findChild(QObject, "statusMenu")
        dot = find(self.win, "statusDotButton")
        self.click(self.chip())
        self.assertTrue(self.is_open())
        self.click(dot)                                            # the status menu opens ...
        self.assertTrue(menu.property("opened"))
        self.assertFalse(self.is_open())                           # ... and the server drop-down is closed
        self.click(self.chip())                                    # and the other way round
        self.assertTrue(self.is_open())
        self.assertFalse(menu.property("opened"))
        self.click(self.chip())
        self.assertFalse(self.is_open())

    def test_it_stays_inside_the_window_in_every_skin_at_the_smallest_size(self):
        for sid in SKIN_IDS:
            self.ready(sid)
            self.click(self.chip())
            self.assertTrue(self.is_open(), sid)
            panel = self.popup()
            top_left = panel.mapToScene(QPointF(0, 0))
            self.assertGreaterEqual(top_left.x(), 0, sid)
            self.assertGreaterEqual(top_left.y(), 0, sid)
            self.assertLessEqual(top_left.x() + panel.width(), self.win.property("width") + 0.5, sid)
            self.assertLessEqual(top_left.y() + panel.height(), self.win.property("height") + 0.5, sid)
            self.click(self.chip())
            self.assertFalse(self.is_open(), sid)
            self.assertEqual(self.qml_errors(), [], sid)
            self.stop()

    def test_the_content_and_the_link_are_unchanged(self):
        p = self.ready()
        self.click(self.chip())
        texts = [str(i.property("text")) for i in __import__("tests.test_v3_qt", fromlist=["walk"]).walk(self.popup()) if i.property("text")]
        self.assertIn("Players online", texts)
        self.assertTrue(any("Open source" in t for t in texts))
        self.assertIn("Server online", p["server"].summary)


# the inherited chip tests are not repeated here
for _name in [n for n in dir(TestServerChip) if n.startswith("test_")]:
    if _name not in TestServerDropdown.__dict__:
        setattr(TestServerDropdown, _name, None)


if __name__ == "__main__":
    unittest.main()
