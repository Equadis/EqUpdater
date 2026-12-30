"""The News columns: the refresh arrow finishes its turn, and an open post's link sits by its title."""

import unittest

from equpdater.qtui import bridge
from tests.test_v3_beta2_ui import UI
from tests.test_v3_qt import HAVE_QT, pump, walk

if HAVE_QT:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestNewsHeader(UI):
    def items(self, name):
        return [i for i in walk(self.win.property("contentItem")) if i.objectName() == name and i.isVisible()]

    def news(self):
        p = self.start()
        p["news"].start()
        pump(until=lambda: p["tasks"].active_count() == 0, limit=8000)
        pump(300)
        return p

    def test_the_refresh_button_stays_the_same_one_while_it_loads(self):
        p = self.news()
        button = self.items("newsPanel")[0]
        button = next(i for i in walk(button) if i.property("glyph") == "refresh" and i.isVisible() and i.property("bare"))
        spin = button.findChild(QObject, "iconSpin")
        gone = []
        button.destroyed.connect(lambda *_: gone.append(True))
        button.setProperty("busy", True)
        p["news"].announcements.stateChanged.emit()   # the section reports a change while it loads
        pump(150)
        self.assertEqual(gone, [])
        self.assertTrue(spin.property("running"))

    def test_the_link_by_the_title_opens_the_post_and_leaves_it_open(self):
        p = self.news()
        opened = []
        real = bridge.desktop.open_url
        bridge.desktop.open_url = lambda url: opened.append(url)
        self.addCleanup(setattr, bridge.desktop, "open_url", real)
        link = self.items("openPost")[0]
        at = link.mapToScene(QPointF(link.width() / 2, link.height() / 2))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(at.x()), int(at.y())))
        pump(200)
        self.assertEqual(len(opened), 1)
        self.assertTrue(link.isVisible())            # still there: the click did not close the post


if __name__ == "__main__":
    unittest.main()
