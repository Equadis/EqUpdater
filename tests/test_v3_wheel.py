"""Ctrl + wheel scrolls five times as far; Read more unfolds where it can be seen."""

import unittest

from tests import test_v3_qt as T

try:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
except ImportError:                                                     # the Base class skips without Qt
    pass


class TestScrollingAndReadMore(T.Base):
    def long_post(self):
        p = self.start()
        p["news"].start()
        self.settle_news()
        news, svc = p["news"].changelog, p["news"].service
        lv = self.lst("changelogList")
        for iid in svc.visible_ids("changelog"):
            if not svc.entry("changelog", iid)["expanded"]:
                news.toggle(iid)
            self.settle_news()
            T.pump(400)
            if svc.entry("changelog", iid)["clamp"]:
                return p, lv, iid
        self.fail("no long post in the test feed")

    def wheel(self, lv, modifiers):
        lv.setProperty("contentY", 0)
        T.pump(150)
        at = lv.mapToScene(QPointF(lv.width() / 2, lv.height() / 2))
        event = QWheelEvent(at, at, QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton, modifiers, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(self.win, event)
        T.pump(900)
        return lv.property("contentY")

    def test_ctrl_and_the_wheel_scroll_five_times_as_far(self):
        p, lv, iid = self.long_post()
        p["news"].changelog.toggleFull(iid)                             # room to scroll
        T.pump(500)
        plain = self.wheel(lv, Qt.KeyboardModifier.NoModifier)
        fast = self.wheel(lv, Qt.KeyboardModifier.ControlModifier)
        self.assertGreater(plain, 0)
        self.assertAlmostEqual(fast, 5 * plain, delta=2)

    def test_the_scrollbar_shows_while_ctrl_and_the_wheel_move_the_list(self):
        p, lv, iid = self.long_post()
        p["news"].changelog.toggleFull(iid)
        T.pump(1500)
        bar = next(o for o in T.walk(lv.parentItem()) if o.metaObject().className().startswith("SkinScrollBar") and o.isVisible())
        thumb = lambda: max(c.opacity() for c in bar.property("contentItem").childItems())
        at = lv.mapToScene(QPointF(lv.width() / 2, lv.height() / 2))
        event = QWheelEvent(at, at, QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(self.win, event)
        T.pump(350)
        self.assertGreater(thumb(), 0.9)

    def test_a_star_marks_unapplied_tweaks_on_their_tab(self):
        p = self.start()
        T.pump(300)
        tab = next(o for o in T.walk(self.win.property("contentItem"))
                   if o.metaObject().className().startswith("SkinNavTab") and o.property("text") == "Tweaks")
        mark = next(o for o in T.walk(tab) if o.objectName() == "unsavedMark")
        self.assertFalse(mark.isVisible())
        p["app"].setProperty("tab", "tweaks")
        T.pump(600)
        width = tab.width()
        p["tweaks"].setValue("farClip", 1234)
        T.pump(300)
        self.assertTrue(mark.isVisible())
        self.assertEqual(tab.width(), width)
        selected = mark.property("color").name()
        p["app"].setProperty("tab", "news")
        T.pump(400)
        self.assertEqual(mark.property("color").name(), "#eec626")
        self.assertNotEqual(selected, "#eec626")

    def test_read_more_and_show_less_move_over_several_frames_within_a_screenful(self):
        p, lv, iid = self.long_post()
        post = next(o for o in T.walk(lv.property("contentItem")) if o.objectName() == "post-" + iid)
        short = post.height()
        for opening in (True, False):
            p["news"].changelog.toggleFull(iid)
            T.pump(50)
            early = post.height()
            self.assertGreater(early, short, opening)
            self.assertLess(early, short + lv.height() + 1, opening)    # part of a screen, not the whole post at once
            T.pump(500)
            if opening:
                self.assertGreater(post.height(), short + lv.height())
        self.assertAlmostEqual(post.height(), short, delta=1)


if __name__ == "__main__":
    unittest.main()
