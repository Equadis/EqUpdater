"""The 3.1 look: "Find your game" as cards with one bright button, windows as tall as their content, and bubbles that stop
when the player switches the animated background off. Automated (offscreen Qt)."""

import os
import re
import unittest

from tests.test_v3_beta2_ui import ROOT, SKIN_IDS, UI, rect
from tests.test_v3_qt import HAVE_QT, pump, walk
from tests.test_v3_social_qt import find

QML = os.path.join(ROOT, "equpdater", "qtui", "qml")


def folder(path, state="complete"):
    return {"path": path, "source": "common", "state": state, "usable": state != "incomplete", "evidence": []}


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestFindYourGame(UI):
    def show(self, found, archive=False):
        s, b = self.p["setup_service"], self.p["setup"]
        s.scan = lambda: True
        b.open()
        s.scanning, s.candidates = False, found
        s.plan, b._archive = (object(), "C:\\game.zip") if archive else (None, "")
        b.changed.emit()
        pump(250)
        self.overlay = find(self.win, "setupOverlay")
        return [i for i in walk(self.overlay) if i.isVisible() and i.property("kind") == "button.primary" and i.property("text")]

    def test_exactly_one_button_is_the_bright_one(self):
        self.start()
        first = self.show([folder("E:\\Old", "incomplete"), folder("C:\\Games\\OctoWoW"), folder("D:\\OctoWoW")])
        self.assertEqual([b.property("text") for b in first], ["Use this folder"])
        self.assertEqual(len([i for i in walk(self.overlay) if i.objectName() == "useFolder" and i.isVisible()]), 2)      # not on the one without a game
        self.assertEqual([b.property("text") for b in self.show([])], ["Choose a folder…"])
        self.assertEqual([b.property("text") for b in self.show([folder("C:\\Games\\OctoWoW")], archive=True)], ["Extract to…"])

    def test_the_bright_button_uses_the_folder_on_its_card(self):
        self.start()
        used = []
        self.p["setup_service"].use = lambda path, *a, **k: used.append(path)
        button = self.show([folder("E:\\Old", "incomplete"), folder("C:\\Games\\OctoWoW")])[0]
        self.click(button, scroll=False)
        self.assertEqual(used, ["C:\\Games\\OctoWoW"])

    def test_a_window_is_as_tall_as_what_it_holds_and_never_taller_than_the_launcher(self):
        self.start()
        self.show([folder("C:\\Games\\OctoWoW")])
        panel = find(self.win, "setupPanel")
        few = panel.height()
        self.assertFalse(panel.property("scrolls"))
        self.show([folder(f"C:\\Games\\{i}") for i in range(12)])
        self.assertGreater(panel.height(), few)
        self.assertTrue(panel.property("scrolls"))
        r = rect(panel)
        self.assertGreaterEqual(r[1], 0)
        self.assertLessEqual(r[3], self.win.height())


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestBubbles(UI):
    def timers(self):
        from PySide6.QtCore import QObject
        return [t for t in self.win.findChildren(QObject, "bubbleTimer")]

    def test_they_rise_only_while_a_window_is_open_and_the_background_is_animated(self):
        p = self.start(skin="bubbles")
        p["settings_bridge"].animatedBackground = True
        p["app"].setWindowState(False, True)
        self.open_settings()
        self.assertTrue([t for t in self.timers() if t.property("running")])
        p["settings_bridge"].animatedBackground = False
        pump(100)
        self.assertFalse([t for t in self.timers() if t.property("running")])
        p["settings_bridge"].animatedBackground = True
        p["app"].setWindowState(True, False)                       # minimised
        pump(100)
        self.assertFalse([t for t in self.timers() if t.property("running")])
        p["app"].setWindowState(False, True)
        self.overlay.setProperty("shown", False)
        pump(300)                                                  # (it fades out first)
        self.assertFalse([t for t in self.timers() if t.property("running")])

    def test_only_a_skin_that_asks_for_them_has_them(self):
        p = self.start(skin="bubbles")
        self.open_settings()
        for sid in SKIN_IDS:
            p["settings_bridge"].setSkin(sid)
            pump(150)
            self.assertEqual(bool([i for i in walk(self.overlay) if i.metaObject().className().startswith("SkinBubbles")]), sid == "bubbles", sid)


class TestIcons(unittest.TestCase):
    def test_every_line_icon_named_in_the_windows_is_drawn(self):
        with open(os.path.join(QML, "EqUi", "Glyphs.qml"), encoding="utf-8") as f:
            drawn = set(re.findall(r'^\s+"([a-z-]+)":', f.read(), re.M))
        self.assertGreater(len(drawn), 40)
        for d, _s, files in os.walk(QML):
            for name in files:
                if not name.endswith(".qml"):
                    continue
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    src = f.read()
                for expr in re.findall(r'\b(?:glyph|glyphKind|icon):\s*([^\n;,]*)', src):
                    for icon in re.findall(r'(?:^|[?:]\s*)"([a-z-]+)"', expr):
                        self.assertIn(icon, drawn, f"{name}: {expr}")


if __name__ == "__main__":
    unittest.main()
