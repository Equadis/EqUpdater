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


SPY = b"""import QtQuick
Rectangle {
    id: spy
    property string log: ""
    color: "transparent"
    TapHandler { acceptedButtons: Qt.AllButtons; onPressedChanged: if (pressed) spy.log += "press "; onTapped: spy.log += "tap "; onDoubleTapped: spy.log += "double " }
    HoverHandler { onHoveredChanged: if (hovered) spy.log += "hover " }
    WheelHandler { onWheel: spy.log += "wheel " }
}"""

NONE = Qt.KeyboardModifier.NoModifier if T.HAVE_QT else None


class TestEveryWindowKeepsThePointer(TestNothingBehindAWindowReacts):
    """A sheet that notes every press, hover and wheel turn lies over the whole launcher, straight behind the windows and menus. Whatever is
    pressed on top of it, it must notice nothing. (Qt offers a press to the tap handlers *behind* a button as well, whatever lies between.)"""

    test_clicks_over_the_tabs_and_header_buttons_stay_in_the_window = None

    def begin(self, width=1000, friends=0):
        p = self.start()
        self.settle_news()
        self.win.setProperty("width", width)
        for n in range(friends):
            p["social_service"].add_friend(f"Friend{n:02}")
        T.pump(500)
        return p

    def spy(self):
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        part = QQmlComponent(self.engine)
        part.setData(SPY, T.QUrl())
        item = part.create()
        self.assertIsNotNone(item, part.errorString())
        content = self.win.property("contentItem")
        QQmlEngine.setObjectOwnership(item, QQmlEngine.ObjectOwnership.CppOwnership)
        item.setParentItem(content)
        item.setWidth(content.width())
        item.setHeight(content.height())
        item.setZ(89)                                                   # above every page, header and footer; the windows start at 90
        self._spy, self._part = item, part                              # (the sheet goes when its component does)
        return item

    def middle(self, item):
        return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()

    def parts(self, top):
        """The middle of everything in ``top`` that can be clicked, and a spot in its corner."""
        corner = top.mapToScene(QPointF(8, 8)).toPoint()
        out = {(corner.x(), corner.y()): corner}
        for i in T.walk(top):
            if i.isVisible() and i.isEnabled() and any("TapHandler" in h.metaObject().className() for h in i.children()) \
                    or i.metaObject().className().startswith("QQuickMouseArea") and i.isVisible():
                pt = self.middle(i)
                if 0 < pt.x() < self.win.width() and 0 < pt.y() < self.win.height():
                    out[(pt.x(), pt.y())] = pt
        return list(out.values())

    def rake(self, top, where, wheel=True):
        """Point at, scroll over, press and double-press every part of ``top``; each press is dragged away, so nothing is carried out."""
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtCore import QPoint
        spy, points = self._spy, self.parts(top)
        self.assertTrue(points, where)
        QTest.mouseMove(self.win, points[0])
        T.pump(60)
        spy.setProperty("log", "")
        for pt in points:
            QTest.mouseMove(self.win, pt)
            T.pump(4)
            if wheel:
                at = QPointF(pt)
                T.QCoreApplication.sendEvent(self.win, QWheelEvent(at, self.win.mapToGlobal(at), QPoint(0, 0), QPoint(0, -120), Qt.MouseButton.NoButton,
                                                                  NONE, Qt.ScrollPhase.NoScrollPhase, False))
            for button in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
                QTest.mousePress(self.win, button, NONE, pt)
                T.pump(2)
                seen = spy.property("log")
                self.assertEqual(seen, "", f"{where}: {seen}reached what is behind it at {pt.x()}, {pt.y()}")
                QTest.mouseMove(self.win, pt + QPoint(40, 40))
                QTest.mouseMove(self.win, points[0] + QPoint(1, 1))
                QTest.mouseRelease(self.win, button, NONE, points[0] + QPoint(1, 1))
            if not (top.isVisible() and top.isEnabled()):
                return                                                  # that press closed it, which is its right
        return len(points)

    def window(self, name):
        return next(i for i in T.walk(self.win.property("contentItem"))
                    if i.property("rise") is not None and i.isVisible() and (not name or i.objectName() == name))

    def test_every_window(self):
        from equpdater.core import clientupdate as cu, cloudsync as cs
        p = self.begin(friends=2)
        self.spy()
        fid = p["friend_book"].all()[0].id
        cloud = p["cloud_service"]

        def show_cloud():
            cloud.items = [cs.Item("mods:dxvk", "mods", "DXVK", "install", "x", "")]
            cloud.chosen, cloud.finished, cloud.open = {"mods:dxvk"}, False, True
            cloud.on_change()

        def hide_cloud():
            cloud.open = False
            cloud.on_change()

        def ask(kind, open_=True, action=""):
            b = p["dialog"]
            b._kind, b._title, b._body, b._action, b._open = kind, "Uninstall EqVoice?", "Text.", action, open_
            b.changed.emit()

        def language(on):
            p["general"]._lang_open = on
            p["general"].languageChanged.emit()

        def update():
            s = p["client_update"].service
            s.state, s.message, s.report = "available", "3 files", cu.Report("v", {"WoW.exe": "suspect"})
            p["client_update"].open()
        for name, show, hide in (
                ("settings", lambda: p["app"].debugAction.emit("settings"),
                 lambda: T.QMetaObject.invokeMethod(self.item("settingsOverlay"), "close")),
                ("troubleshooting", lambda: p["diag"].openView("overview"), p["diag"].close),
                ("add a mod", lambda: p["custom"].open("mod"), p["custom"].close),
                ("client update", update, p["client_update"].close),
                ("cloud sync", show_cloud, hide_cloud),
                ("language", lambda: language(True), lambda: language(False)),
                ("sign in", p["account"].openLogin, p["account"].closeLogin),
                ("add friend", p["social"].openAdd, p["social"].closeAdd),
                ("rename friend", lambda: p["social"].openRename(fid), p["social"].closeRename),
                *((f"question {k}", lambda k=k: ask(k), lambda k=k: ask(k, False))
                  for k in ("yes_no", "ok_cancel", "yes_no_cancel", "info", "error"))):
            with self.subTest(name):
                show()
                T.pump(500)
                self.rake(self.window(""), name)
                hide()
                T.pump(400)

    def test_every_menu(self):
        p = self.begin(friends=2)
        for name in ("menu", "server"):                                 # PLAY's arrow, and the server count
            with self.subTest(name):
                p["app"].debugAction.emit(name)
                T.pump(500)
                spy = self.spy()
                pop = next(i for i in T.walk(self.win.contentItem()) if i.metaObject().className().startswith("QQuickPopupItem") and i.isVisible())
                self.rake(pop, name)
                spy.setParentItem(None)
                QTest.keyClick(self.win, Qt.Key.Key_Escape)
                T.pump(300)
        self.assertEqual(p["app"].property("tab"), "news")

    def test_a_button_of_a_question_over_a_friend_does_not_open_the_chat(self):
        """The reported case: Yes in "Uninstall EqVoice?" lay over a friend, and one click answered it and opened that friend's chat."""
        from PySide6.QtQml import QQmlProperty
        p = self.begin(width=860, friends=24)
        for kind, name, answer in (("yes_no", "dialogYes", True), ("yes_no", "dialogNo", False), ("info", "", True), ("error", "", True)):
            with self.subTest(kind + name):
                got, over = [], []

                def act():
                    button = next(i for i in T.walk(self.window("dialogHost")) if i.isVisible() and i.metaObject().className().startswith("SkinButton")
                                  and (i.objectName() == name if name else i.property("text") == "OK"))
                    row = next(i for i in T.walk(self.win.property("contentItem")) if i.objectName() == "friendRow" and i.isVisible())
                    # the list is pushed to where a row lies behind the button
                    at = self.middle(button)
                    side = self.item("socialSidebar")
                    QQmlProperty(side, "anchors.rightMargin").write(self.win.width() - side.x() - side.width() - at.x() + self.middle(row).x())
                    T.pump(60)
                    rows = [i for i in T.walk(side) if i.objectName() == "friendRow" and i.isVisible()
                            and i.contains(i.mapFromScene(QPointF(at)))]
                    over.extend(rows)
                    QTest.mouseMove(self.win, at)
                    QTest.mouseClick(self.win, Qt.MouseButton.LeftButton, NONE, at)
                    QTest.mousePress(self.win, Qt.MouseButton.LeftButton, NONE, at)      # and the second half of a double click
                    QTest.mouseRelease(self.win, Qt.MouseButton.LeftButton, NONE, at)
                T.QTimer.singleShot(700, act)
                got.append(p["dialog"].ask(kind, "Uninstall EqVoice?", "The program is removed."))
                T.pump(400)
                self.assertTrue(over, "no friend lay behind the button, so this proved nothing")
                self.assertEqual(got, [answer])
                self.assertFalse(p["chat"].property("open"))

    def test_a_button_in_a_heading_does_not_fold_the_group(self):
        p = self.begin()
        p["app"].tab = "mods"
        T.pump(600)
        asked = []
        host = p["host"]
        host._game_path.get = lambda: self.data
        host._found_mods = lambda: [{"id": "x"}]
        host._manage_all_found = lambda: asked.append(1)
        host._render_mod_rows()
        T.pump(600)
        found = [i for i in T.walk(self.win.property("contentItem")) if i.isVisible() and str(i.property("text") or "").startswith("Manage all")]
        heads = lambda: [i.property("open") for i in T.walk(self.win.property("contentItem"))
                         if i.metaObject().className().startswith("SkinSectionHead") and i.isVisible()]
        before = heads()
        self.click(found[0])
        self.assertEqual((asked, heads()), ([1], before))


if __name__ == "__main__":
    unittest.main()
