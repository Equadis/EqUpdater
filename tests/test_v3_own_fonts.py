"""Fonts the player puts in the fonts folder are offered in Settings > Font."""
import os
import tempfile
import unittest
from unittest import mock

from equpdater.core.settings_service import OWN_FONT, apply_font_override


class OwnFont(unittest.TestCase):
    def test_an_own_font_replaces_every_font(self):
        theme = {"fonts": {"body": {"family": "Arial", "size": 13}}, "components": {}}
        out = apply_font_override(theme, OWN_FONT + "My Font")
        self.assertEqual(out["fonts"]["body"], {"family": "My Font", "size": 13})
        self.assertEqual(theme["fonts"]["body"]["family"], "Arial")

    def test_files_eqUpdater_downloaded_are_not_listed_as_the_players_own(self):
        from equpdater.core import fontstore
        from equpdater.qtui.ops_bridge import GeneralBridge
        data = tempfile.mkdtemp()
        folder = fontstore.fonts_dir(data)
        os.makedirs(folder)
        for n in ("ObjectSansHeavy.otf", "friz-quadrata-regular.ttf", "Mine.ttf"):
            open(os.path.join(folder, n), "wb").close()
        bridge = mock.Mock(_font_files={})
        bridge.service.data_dir.return_value = data
        with mock.patch.object(fontstore, "register", lambda paths: [os.path.basename(paths[0])]):
            self.assertEqual(GeneralBridge._own_fonts(bridge), ["Mine.ttf"])


if __name__ == "__main__":
    unittest.main()
