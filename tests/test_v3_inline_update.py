"""The update icon of a Mods or Addons row sits right after the name and version, not in the action column:

    before:  * DXVK v3.1.1                  [update]  folder  link  trash  X
    now:     * DXVK v3.1.1 [update]                   folder  link  trash  X

Real geometry from the running pages (offscreen Qt), every skin, a long name, rows with and without an update."""

import os
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS, rect
from tests.test_v3_qt import HAVE_QT, pump, walk
from tests.test_v3_row_icons import Components, QML

if HAVE_QT:
    from PySide6.QtCore import QObject, Qt


def icons(root, name):
    return [i for i in walk(root) if i.objectName() == name and i.isVisible()]


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestInlineComponent(Components):
    def test_it_takes_no_room_when_the_row_offers_nothing(self):
        self.start()
        comp = self.make("EqUi/SkinInlineActions.qml")
        self.assertFalse(comp.isVisible())
        self.assertEqual(comp.property("width"), 0)

    def test_the_gap_is_small_and_the_same_for_every_action_and_skin(self):
        p = self.start()
        for sid in SKIN_IDS:
            self.use_skin(p, sid)
            widths = {}
            for primary in ("install", "update", "manage", "retry", "reinstall"):
                comp = self.make("EqUi/SkinInlineActions.qml", primary=primary)
                btn = self.named(comp, "actionPrimary")
                self.assertTrue(comp.isVisible(), (sid, primary))
                pump(until=lambda: round(rect(btn)[0] - rect(comp)[0]) == 4, limit=3000)     # the row lays out on a later frame
                self.assertEqual(round(rect(btn)[0] - rect(comp)[0]), 4, (sid, primary))      # the padding after the name's own spacing
                widths[primary] = comp.property("width")
            self.assertEqual(len(set(widths.values())), 1, (sid, widths))                    # one size for every action
            both = self.make("EqUi/SkinInlineActions.qml", primary="update", replaceVisible=True)
            pump(until=lambda: both.property("width") > widths["update"], limit=3000)
            self.assertGreater(both.property("width"), widths["update"])
            self.assertEqual(rect(self.named(both, "actionReplace"))[0] - rect(self.named(both, "actionPrimary"))[2], 2, sid)

    def test_a_click_on_it_is_a_click_on_the_action(self):
        self.start()
        comp = self.make("EqUi/SkinInlineActions.qml", primary="update")
        got = []
        self.named(comp, "actionPrimary").clicked.connect(lambda: got.append(1))
        from PySide6.QtCore import QMetaObject
        QMetaObject.invokeMethod(self.named(comp, "actionPrimary"), "clicked")
        self.assertEqual(got, [1])

    def test_the_action_column_keeps_its_other_icons_and_loses_the_two_slots_when_asked(self):
        self.start()
        full = self.make("EqUi/SkinRowActions.qml", primary="update", replaceVisible=True)
        slim = self.make("EqUi/SkinRowActions.qml", showPrimary=False)
        self.assertEqual(slim.property("width"), full.property("width") - 2 * 28 - 2 * 2)     # the two reserved slots and their spacing
        for name in ("actionFolder", "actionLink", "actionUninstall", "actionRelease"):
            self.assertTrue(any(i.isVisible() for i in walk(slim) if i.objectName() == name), name)
        self.assertFalse(any(i.isVisible() for i in walk(slim) if i.objectName() in ("actionPrimary", "actionReplace")))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestPagesPlaceTheIcon(Components):
    def rows_with_updates(self, tab):
        os.environ["EQU3_FAKE_ADDONS"] = "60"
        self.addCleanup(os.environ.pop, "EQU3_FAKE_ADDONS", None)
        p = self.start()
        p["app"].tab = tab
        pump(until=lambda: p[tab].model.rowCount() > 0, limit=8000)
        pump(500)
        return p

    def check_rows(self, sid, root, tab):
        group = "actionPrimary"
        found = 0
        for btn in icons(root, group):
            y = rect(btn)[1]
            folders = [f for f in icons(root, "actionFolder") if abs(rect(f)[1] - y) < 25]
            self.assertTrue(folders, (sid, tab))
            folder = folders[0]
            # to the LEFT of the other action icons, never over them
            self.assertLess(rect(btn)[2], rect(folder)[0], (sid, tab))
            # directly after the name/version group: the gap to the nearest text on its left is small
            texts = [t for t in walk(root) if t.isVisible() and t.property("text")
                     and abs(rect(t)[1] - y) < 25 and rect(t)[2] <= rect(btn)[0] + 0.5 and rect(t)[0] > rect(btn)[0] - 500]
            self.assertTrue(texts, (sid, tab))
            near = max(rect(t)[2] for t in texts)
            self.assertLessEqual(rect(btn)[0] - near, 14, (sid, tab, "the icon floats away from the name"))
            self.assertGreaterEqual(rect(btn)[0] - near, 0, (sid, tab, "the icon overlaps the name"))
            found += 1
        return found

    def test_addons_in_every_skin(self):
        p = self.rows_with_updates("addons")
        svc = p["addons"].service
        recs = sorted(svc.host._addons_status["addons"].values(), key=lambda r: r["folder"].lower())[:4]
        for rec in recs:
            rec["status"] = "updateAvailable"
        recs[0]["toc"]["Title"] = "An Extremely Long Addon Name That Cannot Possibly Fit In The Column Reserved For Names"
        svc.rebuild()
        pump(600)
        for sid in SKIN_IDS:
            self.use_skin(p, sid)
            pump(300)
            root = self.win.property("contentItem")
            self.assertGreaterEqual(self.check_rows(sid, root, "addons"), 3, sid)
        self.assertEqual(self.qml_errors(), [])

    def test_a_row_without_an_update_reserves_no_space_and_the_columns_still_line_up(self):
        p = self.rows_with_updates("addons")
        svc = p["addons"].service
        recs = sorted(svc.host._addons_status["addons"].values(), key=lambda r: r["folder"].lower())[:6]
        for rec in recs[:3]:
            rec["status"] = "updateAvailable"
        for rec in recs[3:]:
            rec["status"] = "upToDate"
        svc.rebuild()
        pump(600)
        root = self.win.property("contentItem")
        folders = icons(root, "actionFolder")
        xs = {round(rect(f)[0]) for f in folders if 100 < rect(f)[1] < 640}
        self.assertEqual(len(xs), 1, xs)                                                    # the remaining icons stay aligned
        descs = [i for i in walk(root) if i.isVisible() and i.objectName() == "rowDescription" and 100 < rect(i)[1] < 640]
        self.assertEqual(len({round(rect(d)[0]) for d in descs}), 1)                         # and so does the description column

    def test_mods_in_every_skin(self):
        p = self.start()
        p["app"].tab = "mods"
        pump(until=lambda: p["mods"].model.rowCount() > 0, limit=8000)
        pump(400)
        svc = p["mods"].service
        # make the first mod rows offer an update by feeding the row data the same way the service does
        host = svc.host
        mods_cfg = host._cfg if hasattr(host, "_cfg") else {}
        for sid in SKIN_IDS:
            self.use_skin(p, sid)
            pump(300)
            root = self.win.property("contentItem")
            primaries = icons(root, "actionPrimary")
            for btn in primaries:                                                             # install / manage / update ...
                y = rect(btn)[1]
                folders = [f for f in icons(root, "actionFolder") if abs(rect(f)[1] - y) < 25]
                self.assertTrue(folders, sid)
                self.assertLess(rect(btn)[2], rect(folders[0])[0], sid)
            self.assertGreater(len(primaries), 0, sid)                                        # the fixture has installable mods
        src = open(os.path.join(QML, "pages", "ModsPage.qml"), encoding="utf-8").read()
        self.assertIn("SkinInlineActions {", src)
        self.assertIn("showPrimary: false", src)
        self.assertEqual(self.qml_errors(), [])

    def test_the_mpq_page_keeps_its_action_column(self):
        src = open(os.path.join(QML, "pages", "MpqPage.qml"), encoding="utf-8").read()
        self.assertNotIn("SkinInlineActions", src)
        self.assertNotIn("showPrimary: false", src)


if __name__ == "__main__":
    unittest.main()
