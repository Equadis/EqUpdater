"""Regression checks for user-visible EqUpdater branding assets."""

import hashlib
import os
import unittest

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED_ICON_SHA256 = "605efe13b379d9c722e0ce0b630b40988e9f4e285b2d3d36c8ee20d3676c839c"
EXPECTED_ICO_SIZES = {
    (16, 16), (20, 20), (24, 24), (32, 32), (40, 40),
    (48, 48), (64, 64), (96, 96), (128, 128), (256, 256),
}


class TestBrandingAssets(unittest.TestCase):
    def test_canonical_icon_is_the_supplied_octopus_wrench_asset(self):
        path = os.path.join(ROOT, "icon.png")
        with open(path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(digest, EXPECTED_ICON_SHA256)

    def test_windows_icon_has_all_required_sizes(self):
        path = os.path.join(ROOT, "icon.ico")
        with Image.open(path) as im:
            self.assertEqual(set(im.ico.sizes()), EXPECTED_ICO_SIZES)

    def test_fonts_ship_with_the_app(self):
        """Every choice works on a fresh PC: the faces are in the source tree,
        and the v3 build packs that folder."""
        fonts = os.path.join(ROOT, "fonts")
        for name in ("FrizQuadrata-Regular.ttf", "OpenDyslexic-Regular.otf",
                     "OpenDyslexic-Bold.otf", "OpenDyslexic-OFL.txt"):
            self.assertTrue(os.path.isfile(os.path.join(fonts, name)), name)
        with open(os.path.join(ROOT, "tools", "build_v3.py"), encoding="utf-8") as f:
            self.assertIn('"fonts"', f.read())

if __name__ == "__main__":
    unittest.main()
