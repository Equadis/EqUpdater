"""3.0 final polish: header alignment, status tick, flags, link cues, tooltips, back arrow, button widths, troubleshooting size,
footer icons, one reload icon, tooltip copy, and the 3.0 version. Offscreen Qt, no game, no network."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests import test_v3_troubleshooting as TT                       # noqa: E402  (module import: its classes are not collected twice)
from tests.test_v3_beta2_ui import ROOT, SKIN_IDS, rect                 # noqa: E402
from tests.test_v3_qt import HAVE_QT, pump, walk                        # noqa: E402
from tests.test_v3_social_qt import find                                # noqa: E402

if HAVE_QT:
    from PySide6.QtCore import QMetaObject, QObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

QML = os.path.join(ROOT, "equpdater", "qtui", "qml")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


@unittest.skipUnless(HAVE_QT, "needs PySide6")
class TestHeaderAndFooter(TT.T):
    def test_the_controls_sit_on_their_own_row_below_the_windows_top_and_the_title_sits_centred_beside_both_rows(self):
        p = self.start()
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QFontMetricsF
        for width in (1060, 1300):
            self.win.setProperty("width", width)
            pump(250)
            nav, gear, wrench, chip, title = (find(self.win, n) for n in
                                              ("navRow", "settingsGear", "troubleshootingWrench", "accountChip", "wordmarkEq"))
            for o in (gear, wrench, chip):
                self.assertGreaterEqual(rect(o)[1], 12, o.objectName())                  # a gap under the window's top edge
                self.assertLess(rect(o)[3], rect(nav)[1], o.objectName())                # above the tabs, at any width
            ink = QFontMetricsF(title.property("font")).tightBoundingRect("EqUpdater")
            top = title.mapToScene(QPointF(0, title.property("baselineOffset"))).y() + ink.y()
            span = rect(nav)[3] - rect(gear)[1]
            self.assertAlmostEqual(ink.height(), 0.64 * span, delta=2)
            self.assertAlmostEqual(top + ink.height() / 2, rect(gear)[1] + span / 2, delta=2)
            side = find(self.win, "socialSidebar") or find(self.win, "friendsPane")
            if side is not None:
                self.assertAlmostEqual(rect(gear)[2], rect(side)[2], delta=2)
        self.assertEqual(self.qml_errors(), [])

    def test_a_narrow_window_moves_the_controls_above_the_tabs_and_nothing_overlaps(self):
        self.start()
        for sid in SKIN_IDS:
            self.start()["settings_bridge"].setSkin(sid)
            self.win.setProperty("width", 860)
            pump(250)
            nav, gear, wrench, chip = (find(self.win, n) for n in ("navRow", "settingsGear", "troubleshootingWrench", "accountChip"))
            n = rect(nav)
            for o in (gear, wrench, chip):
                r = rect(o)
                self.assertTrue(r[2] <= n[0] + 1 or r[0] >= n[2] - 1 or r[3] <= n[1] + 1 or r[1] >= n[3] - 1, (sid, o.objectName(), r, n))
            self.assertLess(rect(gear)[1], rect(nav)[1] + 1, sid)
        self.assertEqual(self.qml_errors(), [])

    def test_footer_links_are_as_tall_as_play_and_every_icon_has_its_tooltip(self):
        self.start()
        pump(200)
        for kind in ("discord", "support"):
            it = find(self.win, "footerLink_" + kind)
            self.assertIsNotNone(it, kind)
            self.assertEqual((it.width(), it.height()), (find(self.win, "playButton").height(),) * 2)
        main = read("equpdater", "qtui", "qml", "Main.qml")
        for tip in ('app.t("Settings")', 'app.t("Troubleshooter")', 'tip: modelData.label'):
            self.assertIn(tip, main)
        self.assertIn('label: app.t("Donate through Ko-fi")', main)
        self.assertIn('app.t("Server Population")', read("equpdater", "qtui", "qml", "ServerChip.qml"))
        chip = find(self.win, "serverChip")
        if chip is not None and chip.property("visible"):
            link = rect(find(self.win, "footerLink_discord"))
            self.assertAlmostEqual((rect(chip)[1] + rect(chip)[3]) / 2, (link[1] + link[3]) / 2, delta=0.5)     # level with Discord/Ko-fi

    def test_the_version_reads_v3_0_3(self):
        p = self.start()
        pump(100)
        from equpdater.version3 import APP_VERSION_V3
        self.assertEqual(APP_VERSION_V3, "3.1.0")
        self.assertEqual(find(self.win, "versionLabel").property("text"), "v3.1.0")


@unittest.skipUnless(HAVE_QT, "needs PySide6")
class TestMenusAndTips(TT.T):
    def signed_in(self):
        p = self.start()
        p["account"].signedIn = True if hasattr(p["account"], "signedIn") else None
        return p

    def test_the_status_menu_tick_is_on_the_far_right_and_the_dot_on_the_left(self):
        src = read("equpdater", "qtui", "qml", "EqUi", "SkinActionMenu.qml")
        self.assertIn('objectName: "menuTick"', src)
        self.assertIn("anchors { right: parent.right; rightMargin: 12", src)
        self.assertNotIn('"✓ "', src)                                      # no tick inside the label any more
        self.assertIn("x: 12; width: 10; height: 10; radius: 5", src)      # the dot stays on the left

    def test_a_tooltip_is_one_outline_with_no_seam_and_stays_in_the_window(self):
        tip = read("equpdater", "qtui", "qml", "EqUi", "SkinTip.qml")
        self.assertIn("Canvas", tip)
        self.assertNotIn("tipPointer", tip)                                # no second shape laid over the first
        self.assertIn("c.closePath()", tip)
        self.assertIn("ov.width - width - margin", tip)                    # shifts at the edges, the pointer keeps aiming
        self.assertIn("above = spaceAbove >= height + gap", tip)           # above or below the control, never over it

    def test_multi_line_tooltips_measure_their_widest_line(self):
        tip = read("equpdater", "qtui", "qml", "EqUi", "SkinTip.qml")
        self.assertIn("metrics.boundingRect.width", tip)

    def test_auto_loot_and_fov_tips_have_line_breaks(self):
        from equpdater.core import tweaks
        items = {i[0]: i for i in tweaks.TWEAKS_ITEMS if i[0]}
        loot, fov = items["alwaysAutoLoot"][5], items["fieldOfView"][5]
        self.assertEqual(loot.count("\n"), 2)
        self.assertTrue(loot.split("\n")[0].startswith("On:") and loot.split("\n")[1].startswith("Off:")
                        and loot.split("\n")[2].startswith("This wins"))
        self.assertIn("\n", fov)
        self.assertTrue(fov.split("\n")[0].lower().startswith("how wide"))      # what FOV is
        self.assertTrue(fov.split("\n")[-1].startswith("[4:3 = 90]"))           # the recommended values on their own line
        from equpdater import i18n
        for code, table in i18n.TRANSLATIONS.items():
            for k in (loot, fov):
                self.assertEqual(table[k].count("\n"), k.count("\n"), code)

    def test_links_are_underlined(self):
        self.assertIn('font.underline: root.kind === "button.link"', read("equpdater", "qtui", "qml", "EqUi", "SkinButton.qml"))
        self.assertIn("font.underline: app.statusPage", read("equpdater", "qtui", "qml", "Main.qml"))
        self.assertIn("font.underline: true", read("equpdater", "qtui", "qml", "AccountChip.qml"))


@unittest.skipUnless(HAVE_QT, "needs PySide6")
class TestBackAndTroubleshooting(TT.T):
    def test_the_back_arrow_mirrors_the_x_and_there_is_no_back_word(self):
        self.start()
        self.open_trouble()
        self.click_at(find(self.win, "trouble_session"))
        back, close = find(self.win, "troubleBack"), find(self.win, "closeButton")
        self.assertTrue(back.property("visible"))
        b, c, box = rect(back), rect(close), rect(find(self.win, "troubleshootingBox"))
        self.assertAlmostEqual(b[1], c[1], delta=1)                                   # same row
        self.assertAlmostEqual(b[0] - box[0], box[2] - c[2], delta=1.5)               # same distance from its own side
        texts = [i.property("text") for i in walk(find(self.win, "troubleshootingOverlay")) if isinstance(i.property("text"), str)]
        self.assertNotIn("Back", texts)
        for name in os.listdir(QML):
            if name.endswith(".qml"):
                self.assertNotIn('text: app.t("Back")', read("equpdater", "qtui", "qml", name), name)

    def test_the_overview_is_only_as_wide_as_its_buttons_and_descriptions_need_in_every_skin(self):
        p = self.start()
        for sid in SKIN_IDS:
            p["settings_bridge"].setSkin(sid)
            pump(150)
            self.open_trouble()
            box = find(self.win, "troubleshootingBox")
            widths = {find(self.win, "trouble_" + a).width() for a in TT.ACTIONS}
            self.assertEqual(len(widths), 1, (sid, widths))                          # one group: one width
            self.assertLess(box.width(), 720, sid)                                    # far below the tools' 920
            right = max(rect(find(self.win, "troubleDesc_" + a))[2] for a in TT.ACTIONS)
            self.assertLessEqual(right, rect(box)[2] + 1, sid)                       # the descriptions fit inside
            QMetaObject.invokeMethod(self.win, "closeTroubleshooting") if False else self.key(Qt.Key_Escape)
        self.assertEqual(self.qml_errors(), [])


class TestAssets(unittest.TestCase):
    def test_the_flags(self):
        from PIL import Image
        gb = Image.open(os.path.join(QML, "flags", "gb.png")).convert("RGB")
        self.assertEqual(gb.size, (48, 32))
        middle = gb.getpixel((24, 16))                                                # the UK flag alone: St George's cross runs
        for point in ((3, 16), (44, 16), (24, 3), (24, 29)):                          # edge to edge, with no second flag in a corner
            self.assertTrue(all(abs(a - b) < 12 for a, b in zip(gb.getpixel(point), middle)), (point, gb.getpixel(point)))
        es = Image.open(os.path.join(QML, "flags", "es.png")).convert("RGB")
        band = [es.getpixel((x, 16)) for x in range(28, 44, 4)]
        self.assertTrue(all(p[0] > 220 and p[1] > 160 and p[2] < 40 for p in band))        # the plain yellow band is kept ...
        crest = {es.getpixel((x, y)) for x in range(14, 22) for y in range(10, 22)}
        self.assertGreater(len(crest), 6)                                             # ... and the crest stands on it

    def test_one_reload_arrow_in_every_skin(self):
        from PIL import Image
        for sid in SKIN_IDS:
            im = Image.open(os.path.join(ROOT, "skins", sid, "icons", "refresh.png")).convert("RGBA")
            self.assertEqual(im.size, (64, 64))
            self.assertGreater(sum(1 for px in im.getdata() if px[3] > 128), 300, sid)      # a drawn arrow, not blank
        setup = read("equpdater", "qtui", "qml", "SetupOverlay.qml")
        self.assertNotIn("⟳", setup)                                                  # "Look again" uses the same icon
        self.assertIn('glyph: "refresh"', setup)

    def test_skin_clutter_is_gone(self):
        s = read("equpdater", "qtui", "qml", "SettingsOverlay.qml")
        self.assertNotIn("restoreSkinButton", s)
        self.assertNotIn('app.t("Skin default")', s)
        self.assertNotIn("Restore default skin", s)

    def test_buttons_have_no_fixed_oversized_width(self):
        t = read("equpdater", "qtui", "qml", "TroubleshootingOverlay.qml")
        self.assertNotIn("width: 236", t)
        self.assertNotIn("Math.max(280, implicitWidth)", t)
        self.assertIn("fitContent: true", read("equpdater", "qtui", "qml", "SettingsOverlay.qml"))


class TestRowsAndSpin(unittest.TestCase):
    def test_a_row_grows_with_its_problem_text_instead_of_a_fixed_22_px(self):
        for name in ("AddonRow.qml", "ModsPage.qml"):
            src = read("equpdater", "qtui", "qml", "pages", name)
            self.assertIn("id: problemText", src, name)
            self.assertIn("problemText.implicitHeight", src, name)
            self.assertNotIn('model.problem !== "" ? 22 : 0', src, name)

    def test_a_refresh_arrow_turns_once_round_when_clicked_and_while_busy(self):
        src = read("equpdater", "qtui", "qml", "EqUi", "SkinIconButton.qml")
        self.assertIn('from: 0; to: 360', src)
        self.assertIn('root.kind === "icon.refresh"', src)
        self.assertIn("if (root.busy) start()", src)


if __name__ == "__main__":
    unittest.main()
