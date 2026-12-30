"""docs/v3/DESIGN.md, held to: explanations behind an i for pointer and keyboard, risks always on screen, quick movement that can be
switched off and costs nothing at rest, and the default font. Automated (offscreen Qt)."""

import os
import unittest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from equpdater.core import skin
from tests.test_v3_beta2_ui import ROOT, UI, rect
from tests.test_v3_qt import HAVE_QT, pump, walk
from tests.test_v3_social_qt import find


def of(root, kind):
    return [i for i in walk(root) if i.metaObject().className().startswith(kind + "_")]


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestExplanations(UI):
    def settle(self, control):
        """What the tooltips of a control say once their delay is over."""
        pump(700)
        tips = [i.property("item") for i in walk(control) if i.metaObject().className() == "QQuickLoader" and i.property("active")]
        return [t.property("text") for t in tips if t is not None and t.property("opened")]

    def test_the_small_i_answers_the_pointer_and_the_keyboard(self):
        self.start()
        self.open_settings()
        QTest.mouseMove(self.win, QPoint(2, 2))
        mark = next(i for i in of(self.overlay, "SkinInfo") if i.isVisible())
        text = mark.property("tip")
        self.assertEqual(self.settle(mark), [])
        mark.forceActiveFocus(Qt.TabFocusReason)
        self.assertEqual(self.settle(mark), [text])
        self.overlay.forceActiveFocus()
        self.assertEqual(self.settle(mark), [])
        at = mark.mapToScene(QPointF(10, 10))
        QTest.mouseMove(self.win, QPoint(int(at.x()), int(at.y())))
        self.assertEqual(self.settle(mark), [text])
        self.assertEqual(self.qml_errors(), [])

    def test_a_switch_line_turns_by_click_anywhere_and_by_space_and_explains_itself(self):
        p = self.start()
        self.open_settings()
        row = find(self.win, "clearWdbBox")
        self.assertFalse(row.property("checked"))
        self.click(row)
        self.assertTrue(p["general"].clearWdb)
        QTest.mouseMove(self.win, QPoint(2, 2))
        row.forceActiveFocus(Qt.TabFocusReason)
        self.assertEqual(self.settle(row), [row.property("info")])
        QTest.keyClick(self.win, Qt.Key_Space)
        self.assertFalse(p["general"].clearWdb)

    def test_tab_brings_the_control_into_view(self):
        self.start()
        self.win.setProperty("height", 600)
        self.open_settings()
        find(self.win, "pauseAnimationBox").forceActiveFocus(Qt.TabFocusReason)
        pump(200)
        row, view = rect(find(self.win, "pauseAnimationBox")), rect(self.flick)
        self.assertGreaterEqual(row[1], view[1])
        self.assertLessEqual(row[3], view[3])

    def test_risks_are_on_screen_not_in_a_tooltip(self):
        p = self.start()

        def shown(name):
            pump(300)
            return " ".join(str(i.property("text")) for i in walk(find(self.win, name))
                            if i.isVisible() and i.metaObject().className().startswith(("QQuickText", "SkinText")) and i.property("text"))
        p["custom"].open("mod")
        self.assertIn("A mod runs code inside the game", shown("customOverlay"))
        p["custom"].close()
        p["app"].tab = "mpq"
        pump(200)
        p["mpq"].openAdd()
        self.assertIn("Only add packs from people you trust.", shown("mpqAddDialog"))
        p["mpq"].closeAdd()
        self.open_settings()
        self.assertIn("Upload: this PC to the cloud. Download: the cloud to this PC.", shown("settingsOverlay"))

    def test_a_control_that_does_not_fit_beside_its_name_goes_under_it(self):
        self.start()
        self.open_settings()
        row = next(i for i in of(self.overlay, "SkinRow") if i.property("label") == "After starting game")
        beside = find(self.win, "afterLaunchSelect")
        self.assertFalse(row.property("under"))
        self.assertAlmostEqual(rect(beside)[2], rect(row)[2], delta=1)
        row.setProperty("width", 240)
        pump(100)
        self.assertTrue(row.property("under"))
        self.assertLessEqual(rect(beside)[3], rect(row)[3])


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestMovement(UI):
    def test_a_window_fades_and_a_second_click_turns_it_round(self):
        p = self.start()
        p["custom"].open("addon")
        pump(400)
        layer = find(self.win, "customOverlay")
        self.assertEqual(layer.property("at"), 1)
        p["custom"].close()
        pump(until=lambda: layer.property("at") < 1, limit=1000)
        self.assertFalse(layer.property("enabled"))                                     # it takes no click while it goes
        half = layer.property("at")
        p["custom"].open("addon")
        self.assertGreaterEqual(layer.property("at"), min(half, 0.01))                  # not from the start again
        pump(400)
        self.assertEqual(layer.property("at"), 1)
        p["custom"].close()
        pump(400)
        self.assertFalse(layer.isVisible())

    def test_nothing_moves_when_it_is_switched_off_or_the_system_asks_for_less(self):
        p = self.start()
        for off in ("setting", "system"):
            if off == "setting":
                p["settings_bridge"].animatedBackground = False
            else:
                p["settings_bridge"].animatedBackground = True
                p["app"].calm = True
                p["app"].animationChanged.emit()
            self.assertFalse(p["app"].motion, off)
            p["custom"].open("addon")
            pump(30)
            layer = find(self.win, "customOverlay")
            self.assertEqual(layer.property("at"), 1, off)
            p["custom"].close()
            pump(30)
            self.assertFalse(layer.isVisible(), off)

    def test_the_pill_under_the_tabs_slides_to_the_page(self):
        p = self.start()
        pump(300)
        thumb = find(self.win, "tabThumb")
        start = rect(thumb)[0]
        p["app"].tab = "mpq"
        seen = set()
        pump(until=lambda: seen.add(round(rect(thumb)[0])) or len(seen) > 2, limit=2000)
        self.assertGreater(len(seen), 2)                                                # on its way, not a jump
        pump(400)
        self.assertGreater(rect(thumb)[0], start)

    def test_a_window_at_rest_draws_nothing(self):
        p = self.start()
        p["settings_bridge"].animatedBackground = False
        for tab in ("tweaks", "addons", "news"):
            p["app"].tab = tab
            pump(200)
        self.open_settings()
        pump(700)
        frames = []
        self.win.afterRendering.connect(lambda: frames.append(1), Qt.DirectConnection)
        pump(1000)
        self.assertLessEqual(len(frames), 2)


class TestDefaultFont(unittest.TestCase):
    def tearDown(self):
        skin.choose_default_font(("Segoe UI",))

    def test_the_first_installed_one_of_the_list_wins(self):
        self.assertEqual(skin.choose_default_font(("Arial", "Open Sans", "Segoe UI")), "Segoe UI")
        self.assertEqual(skin.choose_default_font(("Noto Sans", "Open Sans")), "Open Sans")
        self.assertEqual(skin.choose_default_font(("Inter", "Segoe UI")), "Inter")
        self.assertEqual(skin.choose_default_font(("Arial",)), "Inter")                 # none of them: the last answer stands

    def test_a_skin_that_says_default_gets_it(self):
        skin.choose_default_font(("Noto Sans",))
        theme = skin.load_skin(os.path.join(ROOT, "skins", "bubbles")).theme
        self.assertEqual({f["family"] for f in theme["fonts"].values()}, {"Noto Sans"})

    def test_what_is_bundled_is_named_in_one_place(self):
        from equpdater.qtui import main
        import importlib
        import sys
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        self.addCleanup(sys.path.remove, os.path.join(ROOT, "tools"))
        build_v3 = importlib.import_module("build_v3")
        self.assertIs(main.BUNDLED_FONT_PREFIXES, skin.BUNDLED_FONT_PREFIXES)
        self.assertEqual(build_v3.BUNDLED_FONTS, skin.BUNDLED_FONT_PREFIXES + ("readme",))


if __name__ == "__main__":
    unittest.main()
