import json
import os
import tempfile
import unittest

from equpdater.core import settings


class TestNewInstallDefaults(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name

    def test_a_new_install_animates_and_shares_on_discord(self):
        s = settings.open_settings(self.d, legacy={})
        self.assertEqual((s.get("animated_background"), s.get("pause_when_unfocused"), s.get("discord_share")),
                         (True, False, True))

    def test_an_existing_install_keeps_what_it_has(self):
        for stored in ({"discord_share": False, "animated_background": False}, {"animated_background": False}):
            with open(os.path.join(self.d, "settings.json"), "w") as f:
                json.dump(dict(stored, imported_from_2x=True, _schema=1), f)
            s = settings.open_settings(self.d, legacy={})
            self.assertFalse(s.get("discord_share"))
            self.assertFalse(s.get("animated_background"))


if __name__ == "__main__":
    unittest.main()
