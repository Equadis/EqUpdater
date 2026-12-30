"""WoW: Forever's Tweaks: only Config.wtf, only what the player changed, and Reset puts their own settings back."""

import os
import tempfile
import unittest
from unittest import mock

from equpdater import config
from equpdater.core import clients, forever, forever_tweaks as F

BEFORE = 'SET farclip "7000"\r\nSET groundEffectDist "200"\r\nSET realmList "example"\r\n'


class Now:
    """Runs a task at once."""
    def submit(self, _name, work, on_done=None, on_error=None):
        try:
            result = work()
        except Exception as e:                                          # noqa: BLE001
            on_error(e)
        else:
            on_done(result)
        return True


class TestForeverTweaks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = os.path.join(tmp.name, "_forever_")
        self.wtf = F.path_of(self.game)
        os.makedirs(os.path.dirname(self.wtf))
        with open(self.wtf, "w", encoding="utf-8", newline="") as f:
            f.write(BEFORE)
        for name, value in (("CONFIG_FILE", "config.json"), ("BACKUP_DIR", "backups")):
            patch = mock.patch.object(config, name, os.path.join(tmp.name, value))
            patch.start()
            self.addCleanup(patch.stop)
        running = mock.patch.object(forever, "in_use", return_value=False)
        self.running = running.start()
        self.addCleanup(running.stop)
        self.service = F.ForeverTweaksService({"game_dir": self.game}, Now())
        self.service.refresh()

    def text(self):
        with open(self.wtf, encoding="utf-8", newline="") as f:
            return f.read()

    def test_the_page_shows_what_the_file_says(self):
        self.assertEqual(self.service.values["groundEffectDist"], 200)
        self.assertTrue(self.service.values["ffxGlow"])
        self.assertFalse(self.service.dirty())

    def test_apply_writes_only_what_changed_and_reset_puts_it_back(self):
        self.service.set_value("groundEffectDist", 9999)
        self.service.set_value("ffxGlow", False)
        self.service.set_value("maxFPS", 120)
        self.service.apply()
        self.assertFalse(self.service.message_error, self.service.message)
        self.assertEqual(self.text(), 'SET farclip "7000"\r\nSET groundEffectDist "320"\r\nSET realmList "example"\r\n'
                         'SET useMaxFPS "1"\r\nSET maxFPS "120"\r\nSET ffxGlow "0"\r\n')
        self.assertFalse(self.service.dirty())
        self.service.reset()
        self.assertEqual(self.text(), BEFORE)
        with open(os.path.join(config.BACKUP_DIR, "Config.wtf"), encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), BEFORE)

    def test_nothing_is_written_while_the_game_runs(self):
        self.running.return_value = True
        self.service.set_value("ffxGlow", False)
        self.service.apply()
        self.assertEqual(self.service.message, F.RUNNING)
        self.assertEqual(self.text(), BEFORE)

    def test_forever_has_the_page_and_nothing_that_patches_the_program(self):
        self.assertEqual(clients.FOREVER.features, frozenset({"tweaks"}))
        self.assertIsInstance(clients.FOREVER.ops.tweaks_service({}, Now()), F.ForeverTweaksService)


if __name__ == "__main__":
    unittest.main()
