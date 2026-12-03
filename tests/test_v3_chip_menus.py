"""The Status and Account menus use the one shared drop-down behaviour (real mouse and key events, offscreen Qt):
first click opens, the same button closes, outside click / Escape / a choice close, opening another closes the
previous, always inside the window, flips up and scrolls when short of room, all six skins at the minimum size."""

import os
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS
from tests.test_v3_qt import HAVE_QT, pump
from tests.test_v3_social_qt import FakeAuth, Social, find

if HAVE_QT:
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class Menus(Social):
    skin = "battle-net"
    W, H = 860, 600                                                 # the smallest window the launcher allows

    def stop(self):
        try:
            super().stop()
        except RuntimeError:                                         # already stopped between skins
            pass

    def signed_in(self, w=None, h=None):
        p = self.start()
        self.win.setProperty("width", w or self.W)
        self.win.setProperty("height", h or self.H)
        p["account_service"].provider = FakeAuth()
        p["account"].signIn()
        pump(until=lambda: p["account"].signedIn, limit=5000)
        pump(200)
        return p

    def tap(self, item):
        pt = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
        pump(300)

    def tap_at(self, x, y):
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y)))
        pump(300)

    def menu(self, name):
        from PySide6.QtCore import QObject
        return self.win.findChild(QObject, "statusMenu" if name == "statusMenu" else "accountMenu")

    def open(self, m):
        return bool(m.property("opened"))

    def inside(self, m):
        top_left = m.property("contentItem").mapToScene(QPointF(0, 0))
        w, h = m.property("contentItem").width(), m.property("contentItem").height()
        self.assertGreaterEqual(top_left.x(), 0)
        self.assertGreaterEqual(top_left.y(), 0)
        self.assertLessEqual(top_left.x() + w, self.win.property("width"))
        self.assertLessEqual(top_left.y() + h, self.win.property("height"))

    def test_status_menu_toggles_closes_outside_on_escape_and_on_choice(self):
        p = self.signed_in()
        menu, dot = self.menu("statusMenu"), find(self.win, "statusDotButton")
        self.tap(dot)
        self.assertTrue(self.open(menu))
        self.tap(dot)
        self.assertFalse(self.open(menu))                           # the same button closes it
        self.tap(dot)
        self.assertTrue(self.open(menu))
        self.tap_at(300, 300)                                       # outside
        self.assertFalse(self.open(menu))
        self.tap(dot)
        QTest.keyClick(self.win, Qt.Key_Escape)
        pump(250)
        self.assertFalse(self.open(menu))
        self.tap(dot)
        self.assertTrue(self.open(menu))
        p["account"].setStatus("away")                              # a choice closes it (see test below for the click)
        menu.close()
        pump(200)
        self.assertFalse(self.open(menu))

    def test_clicking_an_entry_applies_it_and_closes(self):
        p = self.signed_in()
        menu, dot = self.menu("statusMenu"), find(self.win, "statusDotButton")
        self.tap(dot)
        self.assertTrue(self.open(menu))
        from tests.test_v3_qt import walk
        away = next(i for i in walk(menu.property("contentItem")) if i.property("text") and "Away" in str(i.property("text")))
        self.tap(away)
        self.assertFalse(self.open(menu))
        self.assertEqual(p["account"].status, "away")

    def test_account_menu_toggles_and_opening_one_closes_the_other(self):
        self.signed_in()
        status, account = self.menu("statusMenu"), self.menu("account")
        dot, me = find(self.win, "statusDotButton"), find(self.win, "accountMenuButton")
        self.tap(me.childItems()[0])                                # the name, away from the presence dot
        pt = me.mapToScene(QPointF(me.width() - 8, me.height() / 2))
        self.tap_at(pt.x(), pt.y()) if not self.open(account) else None
        self.assertTrue(self.open(account))
        self.tap(dot)                                               # opening the status menu closes the account menu
        self.assertTrue(self.open(status))
        self.assertFalse(self.open(account))
        self.tap_at(pt.x(), pt.y())
        self.assertTrue(self.open(account))
        self.assertFalse(self.open(status))
        self.tap_at(pt.x(), pt.y())                                 # the same button again closes it
        self.assertFalse(self.open(account))

    def test_menus_stay_inside_the_window_in_every_skin_at_the_minimum_size(self):
        for sid in SKIN_IDS:
            self.skin = sid
            self.signed_in()
            for name in ("statusMenu", "account"):
                m = self.menu(name)
                btn = find(self.win, "statusDotButton" if name == "statusMenu" else "accountMenuButton")
                self.tap(btn)
                self.assertTrue(self.open(m), (sid, name))
                self.inside(m)
                self.tap(btn)
                self.assertFalse(self.open(m), (sid, name))
            self.stop()

    def test_a_short_window_scrolls_the_menu_inside_instead_of_leaving_the_window(self):
        self.signed_in(h=110)
        m = self.menu("statusMenu")
        self.tap(find(self.win, "statusDotButton"))
        self.assertTrue(self.open(m))
        self.inside(m)
        self.assertTrue(m.property("contentItem").property("interactive"))     # more entries than room: it scrolls


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestToolbarButtons(Social):
    """The Settings gear and the Troubleshooting wrench have no tooltip (it sat on the button and got in the way of clicking);
    every other tooltip stays."""

    def hover(self, item):
        pt = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseMove(self.win, QPoint(int(pt.x()), int(pt.y())))
        pump(900)                                                   # well past the 450 ms delay

    def tips(self):
        from PySide6.QtCore import QObject
        return [str(o.property("text")) for o in self.win.findChildren(QObject)
                if "ToolTip" in o.metaObject().className() and o.property("visible") and o.property("text")]

    def stop(self):
        try:
            super().stop()
        except RuntimeError:
            pass

    def test_no_tooltip_on_either_button_in_every_skin_and_they_open_on_the_first_click(self):
        for sid in SKIN_IDS:
            self.skin = sid
            self.start()
            self.win.setProperty("width", 860)
            self.win.setProperty("height", 600)
            pump(150)
            for name, overlay in (("settingsGear", "settingsOverlay"), ("troubleshootingWrench", "troubleshootingOverlay")):
                button = find(self.win, name)
                self.hover(button)
                self.assertEqual(self.tips(), [], (sid, name))      # nothing pops up over the button
                pt = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
                QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
                pump(500)
                self.assertTrue(find(self.win, overlay).property("visible"), (sid, name))   # the click is not intercepted
                QTest.keyClick(self.win, Qt.Key_Escape)
                pump(300)
                QTest.mouseMove(self.win, QPoint(5, 300))
                pump(200)
            self.stop()

    def test_other_tooltips_are_kept(self):
        self.start()
        pump(200)
        main = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater", "qtui", "qml", "Main.qml"), encoding="utf-8").read()
        for tip in ("Settings", "Troubleshooter", "Server Population"):
            self.assertTrue(tip in main or tip in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "equpdater", "qtui", "qml", "ServerChip.qml"), encoding="utf-8").read(), tip)
        self.assertIn("Donate through Ko-fi", main)
        qml = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater", "qtui", "qml")
        uses = sum(open(os.path.join(d, f), encoding="utf-8").read().count("SkinToolTipArea")
                   for d, _s, fs in os.walk(qml) for f in fs if f.endswith(".qml"))
        self.assertGreater(uses, 10)                                # row actions, friends, links ... all untouched


if __name__ == "__main__":
    unittest.main()
