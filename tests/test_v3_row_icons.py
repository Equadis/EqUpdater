"""Addons, Mods and MPQ row actions as icons, and the "modified locally" asterisk: the shared components in every
skin (icons, tooltips, slots, sizes), the row data the three pages hand them, and the Addons page end to end.
Automated (offscreen Qt, real mouse events through QTest)."""

import os
import unittest

from tests.test_v3_beta2_ui import ROOT, SKIN_IDS, UI, rect
from tests.test_v3_qt import HAVE_QT, pump, walk

if HAVE_QT:
    from PySide6.QtCore import QPoint, QPointF, QUrl
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtTest import QTest

QML = os.path.join(ROOT, "equpdater", "qtui", "qml")
PRIMARY = {"install": ("icon.download", "Install"), "reinstall": ("icon.download", "Reinstall"),
           "update": ("icon.up", "Update"), "manage": ("icon.check", "Manage"), "retry": ("icon.refresh", "Check again")}
MANAGEMENT = ["actionFolder", "actionLink", "actionUninstall", "actionRelease"]


class Components(UI):
    def make(self, rel, **props):
        comp = QQmlComponent(self.engine, QUrl.fromLocalFile(os.path.join(QML, *rel.split("/"))))
        obj = comp.create(self.engine.rootContext())
        self.assertIsNotNone(obj, comp.errorString())
        for k, v in props.items():
            obj.setProperty(k, v)
        obj.setParentItem(self.win.property("contentItem"))
        self._keep = getattr(self, "_keep", []) + [comp, obj]
        pump(60)
        return obj

    def named(self, root, name):
        return next(i for i in walk(root) if i.objectName() == name)

    def use_skin(self, p, sid):
        p["settings_bridge"].setSkin(sid)
        pump(250)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestRowActionIcons(Components):
    def test_every_primary_action_has_its_icon_and_its_name_in_every_skin(self):
        p = self.start()
        for sid in SKIN_IDS:
            self.use_skin(p, sid)
            for pid, (kind, name) in PRIMARY.items():
                comp = self.make("EqUi/SkinRowActions.qml", primary=pid)
                btn = self.named(comp, "actionPrimary")
                self.assertTrue(btn.isVisible(), (sid, pid))
                self.assertEqual((btn.property("kind"), btn.property("tip")), (kind, name), (sid, pid))
                icon = next(i for i in walk(btn) if i.property("kind") == kind and i.property("paintedWidth") is not None)
                self.assertGreater(icon.property("paintedWidth"), 0, f"{sid}: {kind} did not load")
            comp = self.make("EqUi/SkinRowActions.qml", replaceVisible=True)
            rep = self.named(comp, "actionReplace")
            self.assertEqual((rep.property("kind"), rep.property("tip")), ("icon.refresh", "Replace"), sid)

    def test_the_agreed_icons_for_the_management_actions(self):
        self.start()
        comp = self.make("EqUi/SkinRowActions.qml")
        kinds = {n: self.named(comp, n).property("kind") for n in MANAGEMENT}
        self.assertEqual(kinds, {"actionFolder": "icon.folder", "actionLink": "icon.link",
                                 "actionUninstall": "icon.remove", "actionRelease": "icon.close"})

    def test_one_size_one_spacing_and_the_slots_never_move(self):
        self.start()
        full = self.make("EqUi/SkinRowActions.qml", primary="update", replaceVisible=True)
        empty = self.make("EqUi/SkinRowActions.qml")
        self.assertEqual([rect(self.named(full, n)) for n in MANAGEMENT], [rect(self.named(empty, n)) for n in MANAGEMENT])
        self.assertEqual(full.property("width"), empty.property("width"))
        names = ["actionPrimary", "actionReplace"] + MANAGEMENT
        sized = {(self.named(full, n).property("width"), self.named(full, n).property("height")) for n in names}
        self.assertEqual(len(sized), 1)                                                       # one size
        xs = [rect(self.named(full, n))[0] for n in names]
        self.assertEqual(xs, sorted(xs))                                                      # left to right, in this order
        w = sized.pop()[0]
        self.assertEqual(len({round(xs[i + 1] - (xs[i] + w), 2) for i in range(len(xs) - 1)}), 1)   # one spacing

    def test_the_tooltip_names_the_action_on_hover(self):
        self.start()
        for pid in ("update", "install"):
            detail = "1.0 -> 1.2" if pid == "update" else ""
            comp = self.make("EqUi/SkinRowActions.qml", primary=pid, primaryDetail=detail)
            comp.setProperty("x", 40)
            comp.setProperty("y", 200)
            pump(80)
            btn = self.named(comp, "actionPrimary")
            pt = btn.mapToScene(QPointF(btn.width() / 2, btn.height() / 2))
            QTest.mouseMove(self.win, QPoint(int(pt.x()), int(pt.y())))
            pump(900)
            want = PRIMARY[pid][1] + ("\n" + detail if detail else "")
            shown = [i for i in walk(self.win.property("contentItem"))
                     if i.metaObject().className().startswith("QQuickText") and i.isVisible() and i.property("text") == want]
            self.assertTrue(shown, pid)
            QTest.mouseMove(self.win, QPoint(5, 5))
            pump(300)

    def test_the_pages_have_no_text_buttons_left_for_row_actions(self):
        for name in ("ModsPage.qml", "AddonRow.qml", "MpqPage.qml"):
            with open(os.path.join(QML, "pages", name), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("Replace…", text, name)
            self.assertNotIn('app.t("Update")', text, name)
            self.assertNotIn('app.t("Install")', text, name)
            self.assertNotIn('"icon.download"', text, name)                                    # the page does not draw its own
            self.assertNotIn("Modified locally", text, name)                                   # the words are an asterisk now
            self.assertIn("SkinRowActions {", text, name)
            self.assertIn("SkinItemName {", text, name)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestModifiedAsterisk(Components):
    def name(self, **props):
        base = {"text": "pfQuest", "modified": True, "maxWidth": 226}
        base.update(props)
        return self.make("EqUi/SkinItemName.qml", **base)

    def label(self, item, text):
        return next(i for i in walk(item) if i is not item and i.property("text") == text
                    and i.objectName() != "modifiedMark" and i.isVisible())

    def test_the_asterisk_follows_the_name_in_the_warning_colour_in_every_skin(self):
        p = self.start()
        for sid in SKIN_IDS:
            self.use_skin(p, sid)
            item = self.name()
            star = self.named(item, "modifiedMark")
            label = self.label(item, "pfQuest")
            self.assertTrue(star.isVisible(), sid)
            self.assertEqual(star.property("text"), "*")
            self.assertAlmostEqual(rect(star)[0], rect(label)[2] + 1, delta=1.5, msg=sid)    # directly after the name
            self.assertNotEqual(star.property("color"), label.property("color"), sid)       # the name keeps its own colour
            tip = next(i for i in walk(star) if i.property("tip") is not None)
            self.assertEqual(tip.property("tip"), "Modified locally")

    def test_no_asterisk_when_the_item_is_not_modified(self):
        self.start()
        self.assertFalse(self.named(self.name(modified=False), "modifiedMark").isVisible())

    def test_the_asterisk_goes_when_the_item_stops_being_modified(self):
        self.start()
        item = self.name()
        self.assertTrue(self.named(item, "modifiedMark").isVisible())
        item.setProperty("modified", False)
        pump(60)
        self.assertFalse(self.named(item, "modifiedMark").isVisible())

    def test_a_long_name_is_cut_short_but_the_asterisk_stays_visible(self):
        self.start()
        long_name = "An Extremely Long Addon Name That Cannot Possibly Fit In The Column Reserved For Names"
        item = self.name(text=long_name, maxWidth=226)
        item2 = self.name(text='<font color="#33ff99">' + long_name + "</font>", rich=True, maxWidth=226)   # a coloured (addon) title too
        rich = next(i for i in walk(item2) if i is not item2 and long_name in str(i.property("text")) and i.isVisible())
        self.assertTrue(rich.property("truncated"))
        self.assertTrue(self.named(item2, "modifiedMark").isVisible())
        star = self.named(item, "modifiedMark")
        label = self.label(item, long_name)
        self.assertLessEqual(item.property("width"), 440)                                     # the row less its icons
        self.assertLess(label.property("width"), item.property("naturalWidth"))              # the name is truncated
        self.assertTrue(label.property("truncated"))                                          # ... and really drawn with an ellipsis
        self.assertTrue(star.isVisible())
        self.assertLessEqual(rect(star)[2], rect(item)[2] + 0.5)                              # the asterisk is inside the item's box
        self.assertGreaterEqual(rect(star)[0], rect(label)[2])                                # ... and never covered by the name

    def test_rich_text_titles_keep_their_colours(self):
        self.start()
        item = self.name(text='<font color="#33ff99">pfUI</font>', rich=True)
        label = next(i for i in walk(item) if i is not item and "pfUI" in str(i.property("text")) and i.isVisible())
        self.assertIn("#33ff99", label.property("text"))


class TestRowData(unittest.TestCase):
    """What the three services hand the rows."""

    def test_addons_rows(self):
        from equpdater.core import addons_service as S
        from equpdater.core.addons_ops import AddonsOps
        states = AddonsOps._ADDON_STATES
        base = {"folder": "pfQuest", "git": "https://github.com/x/pfQuest.git", "toc": {"Title": "pfQuest", "Interface": "11200"},
                "installed_sha": "a" * 40, "remote_sha": "b" * 40}

        def row(status, installed=True, **extra):
            rec = dict(base, status=status, **extra)
            svc = S.AddonsService.__new__(S.AddonsService)
            addons = {"pfQuest": rec} if installed else {}
            return S.AddonsService._row(svc, rec, "MANAGED", addons, set(addons), states)
        modified = row("modified")
        self.assertTrue(modified["modified"])
        self.assertEqual((modified["statusKind"], modified["statusText"]), ("none", ""))      # no "Modified locally" words
        self.assertTrue(modified["offersReplace"])                                            # Replace is still offered
        self.assertFalse(row("upToDate")["modified"])                                         # the mark goes when it is clean
        self.assertEqual(row("updateAvailable")["primary"], "update")
        self.assertEqual(row("unmanaged")["primary"], "manage")
        self.assertEqual(row("available", installed=False)["primary"], "install")
        self.assertEqual(row("upToDate")["primary"], "")
        self.assertEqual(row("upToDate", check_failed="down")["primary"], "retry")
        local_newer = row("localNewer")
        self.assertEqual(local_newer["statusKind"], "info")                                   # other states are still read as text
        self.assertTrue(local_newer["statusText"])

    def test_mods_icon_actions(self):
        from equpdater.core.mods_service import icon_actions
        from equpdater.states import Status

        def act(mode):
            return {"mode": mode, "text": "x"}
        self.assertEqual(icon_actions(Status.UPDATE_AVAILABLE, act("act"), True, False), ("update", False, ""))
        self.assertEqual(icon_actions(Status.MISSING_FILES, act("act"), False, False), ("reinstall", False, ""))
        self.assertEqual(icon_actions(Status.UNMANAGED, act("adopt"), True, False), ("manage", False, ""))
        self.assertEqual(icon_actions(Status.UNVERIFIABLE, act("retry"), True, False), ("retry", False, ""))
        self.assertEqual(icon_actions(Status.VERSION_UNKNOWN, act("recover"), True, False), ("", True, ""))
        self.assertEqual(icon_actions(Status.MODIFIED, act("info"), True, False), ("", True, ""))   # no word: an asterisk instead
        self.assertEqual(icon_actions(Status.LOCAL_NEWER, act("info"), True, False), ("", True, "x"))
        self.assertEqual(icon_actions(Status.DIFFERENT_SOURCE, act("info"), True, False), ("", False, "x"))
        self.assertEqual(icon_actions(None, None, False, False), ("install", False, ""))
        self.assertEqual(icon_actions(None, None, True, False), ("", False, ""))

    def test_mpq_rows(self):
        from equpdater.core import mpq_service as S
        from equpdater.core.mpq_page_ops import MpqPageOps
        states = MpqPageOps._MPQ_STATES
        src = {"kind": "catalogue", "name": "x"}
        row = {"file": "patch-A.mpq", "entry": {"name": "Pack", "description": "d"}, "source": src, "update": False,
               "state": "modified"}
        out = S.installed_row(row, states, None, "")
        self.assertTrue(out["modified"])
        self.assertEqual(out["stateText"], "")                                                 # no "Modified locally" words
        self.assertTrue(out["offersReplace"])
        out = S.installed_row(dict(row, state="sourceDiffers"), states, None, "")
        self.assertFalse(out["modified"])
        self.assertTrue(out["stateText"])                                                      # other states keep their words
        self.assertEqual(S.installed_row(dict(row, state=None, update=True), states, None, "")["action"], "update")
        self.assertFalse(S.available_row({"file": "patch-B.mpq", "name": "B", "description": "d"}, None, "")["modified"])


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestAddonsPageEndToEnd(Components):
    LONG = "An Extremely Long Addon Name That Cannot Possibly Fit In The Column Reserved For Names"

    def mark_some_modified(self, p):
        """Make the first installed fake addons 'modified', one with a very long name; return their folders."""
        svc = p["addons"].service
        recs = sorted(svc.host._addons_status["addons"].values(), key=lambda r: r["folder"].lower())[:3]   # the top rows
        for rec in recs:
            rec["status"] = "modified"
        recs[0]["toc"]["Title"] = self.LONG
        svc.rebuild()
        pump(600)
        return [r["folder"] for r in recs]

    def visible_marks(self, root):
        return [i for i in walk(root) if i.objectName() == "modifiedMark" and i.isVisible()
                and 100 < i.mapToScene(QPointF(0, 0)).y() < 640]

    def test_rows_show_icons_and_an_asterisk_and_nothing_overlaps_in_every_skin(self):
        os.environ["EQU3_FAKE_ADDONS"] = "60"
        self.addCleanup(os.environ.pop, "EQU3_FAKE_ADDONS", None)
        p = self.start()
        p["app"].tab = "addons"
        pump(until=lambda: p["addons"].model.rowCount() > 0, limit=6000)
        pump(400)
        self.mark_some_modified(p)
        for sid in SKIN_IDS:
            self.use_skin(p, sid)
            pump(300)
            root = self.win.property("contentItem")
            shown = [i for i in walk(root) if i.objectName() == "actionFolder" and i.isVisible()]
            self.assertGreater(len(shown), 2, sid)
            texts = [str(i.property("text")) for i in walk(root) if i.isVisible() and i.property("text")]
            self.assertNotIn("Modified locally", texts, sid)
            for word in ("Replace…", "Update", "Manage", "Install"):
                self.assertNotIn(word, texts, f"{sid}: a text button '{word}'")
            marks = self.visible_marks(root)
            self.assertEqual(len(marks), 3, sid)                                              # three modified rows, three asterisks
            for m in marks:
                self.assertEqual(m.property("text"), "*")
                row_icons = [b for b in shown if abs(rect(b)[1] - rect(m)[1]) < 25]
                self.assertTrue(row_icons, sid)
                for btn in row_icons:                                                         # never under an action icon
                    self.assertLess(rect(m)[2], rect(btn)[0], sid)
            self.assertTrue(any("*" in str(i.property("text")) for i in marks))
        self.assertEqual(self.qml_errors(), [])

    def test_the_long_names_asterisk_is_still_there_and_the_name_is_cut(self):
        os.environ["EQU3_FAKE_ADDONS"] = "60"
        self.addCleanup(os.environ.pop, "EQU3_FAKE_ADDONS", None)
        p = self.start()
        p["app"].tab = "addons"
        pump(until=lambda: p["addons"].model.rowCount() > 0, limit=6000)
        pump(400)
        self.mark_some_modified(p)
        root = self.win.property("contentItem")
        names = [i for i in walk(root) if self.LONG in str(i.property("text") or "") and i.isVisible()
                 and i.parentItem() is not None and i.parentItem().property("naturalWidth") is not None]
        self.assertTrue(names)
        name = names[0]
        item = name.parentItem()
        self.assertLessEqual(item.property("width"), 440)                                     # the row less its icons
        self.assertLess(name.property("width"), item.property("naturalWidth"))                # cut with an ellipsis ...
        self.assertTrue(name.property("truncated"))
        self.assertLessEqual(rect(name)[2], rect(item)[2])                                    # ... inside its own box, off the description
        star = next(i for i in walk(item) if i.objectName() == "modifiedMark")
        self.assertTrue(star.isVisible())                                                     # ... and the asterisk is not
        self.assertLessEqual(rect(star)[2], rect(item)[2] + 0.5)

    def test_the_asterisk_goes_when_the_addon_is_no_longer_modified(self):
        os.environ["EQU3_FAKE_ADDONS"] = "60"
        self.addCleanup(os.environ.pop, "EQU3_FAKE_ADDONS", None)
        p = self.start()
        p["app"].tab = "addons"
        pump(until=lambda: p["addons"].model.rowCount() > 0, limit=6000)
        pump(400)
        folders = self.mark_some_modified(p)
        root = self.win.property("contentItem")
        self.assertEqual(len(self.visible_marks(root)), 3)
        for f in folders:
            p["addons"].service.host._addons_status["addons"][f]["status"] = "upToDate"
        p["addons"].service.rebuild()
        pump(600)
        self.assertEqual(self.visible_marks(root), [])


if __name__ == "__main__":
    unittest.main()
