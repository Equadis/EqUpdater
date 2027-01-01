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

    def test_the_link_slides_out_from_the_title_instead_of_appearing(self):
        p = self.news()
        link = self.items("openPost")[0]
        slot, full = link.parentItem(), link.width()
        self.assertEqual(slot.width(), full)
        post = next(i for i in walk(self.win.property("contentItem")) if i.objectName().startswith("post-") and i.isVisible())
        section, iid = p["news"].announcements, post.objectName()[len("post-"):]
        for end in (0, full):
            section.toggle(iid)
            seen = []
            for _ in range(12):
                pump(30)
                seen.append(slot.width())
            self.assertTrue(any(0 < w < full for w in seen), seen)
            self.assertEqual(seen[-1], end)

    def test_the_link_stays_beside_the_last_word_of_a_title_that_wraps(self):
        self.news()
        link, title = self.items("openPost")[0], self.items("postTitle")[0]
        words = "2026-12-31 Forever Client Hotfix"
        for extra in range(0, 9):                      # every place the last line can end
            title.setProperty("text", words + " and more" * extra)
            pump(400)
            top = title.mapToScene(QPointF(0, 0))
            at = link.mapToScene(QPointF(0, link.height() / 2))
            self.assertTrue(top.y() <= at.y() <= top.y() + title.height(), (title.property("text"), at.y() - top.y(), title.height()))
            self.assertLessEqual(at.x() + link.width(), top.x() + title.parentItem().width() + 1)

    def test_a_post_slides_open_and_shut_instead_of_appearing(self):
        p = self.news()
        p["app"].setProperty("motion", True) if p["app"].property("motion") is False else None
        reveal = self.items("postReveal")[0]          # the newest post starts open
        full = reveal.height()
        self.assertGreater(full, 0)
        section = p["news"].announcements
        post = next(i for i in walk(self.win.property("contentItem")) if i.objectName().startswith("post-") and i.isVisible())
        iid = post.objectName()[len("post-"):]

        def heights():
            seen = []
            section.toggle(iid)
            for _ in range(12):
                pump(30)
                seen.append(reveal.height())
            return seen
        for seen, end in ((heights(), 0), (heights(), full)):
            self.assertTrue(any(0 < h < full for h in seen), seen)       # it passed through the middle
            self.assertEqual(seen[-1], end)


if __name__ == "__main__":
    unittest.main()
