"""Fonts the player puts in the fonts folder are offered in Settings > Font."""
import unittest

from equpdater.core.settings_service import OWN_FONT, apply_font_override


class OwnFont(unittest.TestCase):
    def test_an_own_font_replaces_every_font(self):
        theme = {"fonts": {"body": {"family": "Arial", "size": 13}}, "components": {}}
        out = apply_font_override(theme, OWN_FONT + "My Font")
        self.assertEqual(out["fonts"]["body"], {"family": "My Font", "size": 13})
        self.assertEqual(theme["fonts"]["body"]["family"], "Arial")


if __name__ == "__main__":
    unittest.main()
