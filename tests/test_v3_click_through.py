"""With a window open, nothing behind it can be clicked; the window itself still works."""

import unittest

from tests import test_v3_qt as T

try:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest
except ImportError:                                                     # the Base class skips without Qt
    pass


class TestNothingBehindAWindowReacts(T.Base):
    def item(self, name):
        return next(o for o in T.walk(self.win.property("contentItem")) if o.objectName() == name and o.isVisible())

    def click(self, item):
        QTest.mouseClick(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
        T.pump(600)

    def test_clicks_over_the_tabs_and_header_buttons_stay_in_the_window(self):
        p = self.start()
        self.settle_news()
        self.win.setProperty("width", 1000)
        T.pump(400)
        mods = next(o for o in T.walk(self.win.property("contentItem"))
                    if o.metaObject().className().startswith("SkinNavTab") and o.property("text") == "Mods")
        wrench = self.item("troubleshootingWrench")
        open_windows = lambda: [o for o in T.walk(self.win.property("contentItem"))
                                if o.objectName() == "closeButton" and o.isVisible()]
        p["app"].debugAction.emit("settings")
        T.pump(900)
        self.click(mods)                                                # the tab lies under the window itself
        self.assertEqual(p["app"].property("tab"), "news")
        self.assertTrue(open_windows())
        self.click(wrench)                                              # beside it: this closes the window, and no more
        self.assertFalse(open_windows())
        self.assertFalse(p["diag"].isOpen)
        p["app"].debugAction.emit("settings")
        T.pump(900)
        self.click(self.item("closeButton"))                            # the window's own controls still answer
        self.assertFalse(open_windows())
        self.click(mods)                                                # and with it gone, the tab does too
        self.assertEqual(p["app"].property("tab"), "mods")


if __name__ == "__main__":
    unittest.main()
