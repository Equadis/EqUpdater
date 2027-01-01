"""Open Sans (SIL OFL 1.1) ships in the Blizzard skin's folder as the font for computers that have none of the default ones.
Every skin uses the same default font, and a font the player picked by hand wins."""

import json
import os
import unittest

from tests.test_v3_beta2_ui import ROOT, SKIN_IDS, UI
from tests.test_v3_qt import HAVE_QT, pump

SKINS = os.path.join(ROOT, "skins")


class TestOpenSansFiles(unittest.TestCase):
    def test_the_font_files_and_their_licence_ship_with_the_skin(self):
        for rel in ("fonts/OpenSans-Regular.ttf", "fonts/OpenSans-Bold.ttf", "fonts/OpenSans-OFL.txt"):
            self.assertTrue(os.path.isfile(os.path.join(SKINS, "battle-net", rel)), rel)
        with open(os.path.join(SKINS, "battle-net", "fonts", "OpenSans-OFL.txt"), encoding="utf-8") as f:
            self.assertIn("SIL Open Font License", f.read())
        with open(os.path.join(SKINS, "battle-net", "manifest.json"), encoding="utf-8") as f:
            self.assertIn("Open Sans", json.load(f)["license"])

    def test_the_files_are_static_open_sans_regular_and_bold(self):
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            self.skipTest("fontTools is not installed")
        for name, weight in (("Regular", 400), ("Bold", 700)):
            f = TTFont(os.path.join(SKINS, "battle-net", "fonts", f"OpenSans-{name}.ttf"))
            self.assertEqual(f["name"].getDebugName(1), "Open Sans")
            self.assertEqual(f["OS/2"].usWeightClass, weight)
            self.assertNotIn("fvar", f)                                                     # static: Qt picks it by weight

    @unittest.skipUnless(HAVE_QT, "PySide6 not installed")
    def test_open_sans_is_not_added_to_the_installers_shared_fonts_folder(self):
        from equpdater.qtui import main as m
        self.assertEqual(m.BUNDLED_FONT_PREFIXES, ("opendyslexic",))                       # the fallback stays with the skin


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestOneDefaultFont(UI):
    skin = "battle-net"

    def body(self, p):
        return p["skin"].theme["fonts"]["body"]["family"]

    def test_every_skin_starts_in_the_same_font(self):
        p = self.start()
        seen = {}
        for sid in SKIN_IDS:
            p["settings_bridge"].setSkin(sid)
            pump(120)
            seen[sid] = self.body(p)
        self.assertEqual(len(set(seen.values())), 1, seen)

    def test_a_chosen_font_overrides_it_and_survives_a_skin_change(self):
        p = self.start()
        default = self.body(p)
        for choice, family in (("opendyslexic", "OpenDyslexic"), ("arial", "Arial")):
            p["general"].setFontOverride(choice)
            pump(150)
            self.assertEqual(self.body(p), family, choice)
        p["settings_bridge"].setSkin("bubbles")
        pump(150)
        self.assertEqual(self.body(p), "Arial")
        p["general"].setFontOverride("")
        pump(150)
        self.assertEqual(self.body(p), default)


if __name__ == "__main__":
    unittest.main()
