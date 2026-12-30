"""The Blizzard skin's own font is Open Sans (SIL OFL 1.1, bundled in the skin); no other skin changed, and a font the
player picked by hand still wins."""

import json
import os
import unittest

from tests.test_v3_beta2_ui import ROOT, SKIN_IDS, UI
from tests.test_v3_qt import HAVE_QT, pump

SKINS = os.path.join(ROOT, "skins")


def theme(skin):
    with open(os.path.join(SKINS, skin, "theme.json"), encoding="utf-8") as f:
        return json.load(f)


class TestOpenSansFiles(unittest.TestCase):
    def test_the_font_files_and_their_licence_ship_with_the_skin(self):
        t = theme("battle-net")
        self.assertEqual(t["fontFiles"], ["fonts/OpenSans-Regular.ttf", "fonts/OpenSans-Bold.ttf"])
        for rel in t["fontFiles"] + ["fonts/OpenSans-OFL.txt"]:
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

    def test_every_font_of_the_blizzard_theme_is_open_sans_and_no_other_skin_changed(self):
        fonts = theme("battle-net")["fonts"]
        self.assertEqual({f["family"] for f in fonts.values()}, {"Open Sans"})
        for sid in SKIN_IDS:
            if sid != "battle-net":
                families = {f["family"] for f in theme(sid)["fonts"].values()}
                self.assertNotIn("Open Sans", families, sid)
                self.assertNotIn("fontFiles", theme(sid), sid)

    @unittest.skipUnless(HAVE_QT, "PySide6 not installed")
    def test_open_sans_is_not_added_to_the_installers_shared_fonts_folder(self):
        from equpdater.qtui import main as m
        self.assertEqual(m.BUNDLED_FONT_PREFIXES, ("opendyslexic",))                       # the skin carries its own font


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestBlizzardDefaultFont(UI):
    skin = "battle-net"

    def body(self, p):
        return p["skin"].theme["fonts"]["body"]["family"]

    def test_default_is_open_sans_and_the_font_loads(self):
        from PySide6.QtGui import QFontDatabase
        p = self.start()
        pump(150)
        self.assertEqual(p["settings"].get("font_override", ""), "")
        self.assertEqual(self.body(p), "Open Sans")
        self.assertIn("Open Sans", QFontDatabase.families())                               # the bundled file registered
        self.assertEqual(p["skin"].nativeFont, "Open Sans")                                # what "Skin default" previews

    def test_a_chosen_font_overrides_it_and_choosing_default_returns_to_open_sans(self):
        p = self.start()
        for choice, family in (("arial", "Arial"), ("opendyslexic", "OpenDyslexic"), ("", "Open Sans")):
            p["general"].setFontOverride(choice)
            pump(150)
            self.assertEqual(self.body(p), family, choice)
        self.assertEqual(p["skin"].nativeFont, "Open Sans")

    def test_other_skins_keep_their_own_default_fonts(self):
        p = self.start()
        before = {}
        for sid in SKIN_IDS:
            p["settings_bridge"].setSkin(sid)
            pump(120)
            before[sid] = self.body(p)
        self.assertEqual(before["battle-net"], "Open Sans")
        from equpdater.core import skin
        for sid in SKIN_IDS:
            family = theme(sid)["fonts"]["body"]["family"]
            self.assertEqual(before[sid], skin.choose_default_font(()) if family == "default" else family, sid)
        for sid in ("bubbles", "minimal-dark", "minimal-light"):
            self.assertEqual(theme(sid)["fonts"]["body"]["family"], "default", sid)

    def test_a_manual_choice_survives_a_skin_change(self):
        p = self.start()
        p["general"].setFontOverride("arial")
        p["settings_bridge"].setSkin("bubbles")
        pump(150)
        p["settings_bridge"].setSkin("battle-net")
        pump(150)
        self.assertEqual(self.body(p), "Arial")


if __name__ == "__main__":
    unittest.main()
