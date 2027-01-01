"""EqVoice on the Forever client: this launcher installs it and starts it once the game runs."""

import json
import os
import tempfile
import unittest
from unittest import mock

from equpdater import platforms
from equpdater.core import eqvoice, program_mod


class Host:
    def __init__(self, client):
        self.client, self.status, self.errors = client, [], []
        self._game_path = mock.Mock(get=lambda: client)
        self._status_var = mock.Mock(set=self.status.append)

    def after(self, _ms, fn, *a):
        fn(*a)

    def _log_line(self, *_a):
        pass

    def _show_error(self, _title, body):
        self.errors.append(body)


@unittest.skipUnless(platforms.WINDOWS, "EqVoice is a Windows program")
class TestForever(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.root, True)
        self.client = os.path.join(self.root, "_forever_")
        self.program = os.path.join(self.root, "EqVoice")
        toc = os.path.join(self.client, "Interface", "AddOns", "EqVoiceForever", "EqVoiceForever.toc")
        for path in (toc, os.path.join(self.program, "EqVoice.exe")):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").close()
        with open(os.path.join(self.program, "install.json"), "w", encoding="utf-8") as f:
            json.dump({"wow_dir": "", "forever_dir": self.client, "version": "1.2.0"}, f)
        patch = mock.patch.object(program_mod, "_registered_dir", return_value=self.program)
        patch.start()
        self.addCleanup(patch.stop)
        self.voice = eqvoice.EqVoice(Host(self.client), forever=True)

    def test_an_install_for_the_forever_folder_counts_and_needs_no_mods(self):
        self.voice.refresh()
        self.assertTrue(self.voice.installed)
        self.assertEqual(self.voice.mod["needs"], [])

    def test_a_newer_release_than_the_installed_one_is_an_update(self):
        for latest, expected in (("v1.3.0", True), ("v1.2.0", False), ("v1.1.0", False), (None, False)):
            with mock.patch.object(eqvoice.M, "fetch_mod_latest_version_cached", return_value=latest), \
                    mock.patch.object(eqvoice.threading, "Thread", lambda target, **_k: mock.Mock(start=target)):
                self.voice.check()
            self.assertEqual(self.voice.update, expected, latest)

    def watch(self, pid, running=False):
        with mock.patch.object(eqvoice, "_forever_game", return_value=pid), \
                mock.patch.object(eqvoice, "_running_for_forever", return_value=running):
            self.voice.watch()

    def test_a_game_gets_it_once_with_its_process_id(self):
        with mock.patch.object(platforms, "spawn_detached") as spawn:
            self.watch(4242)
            self.watch(4242)
            self.assertEqual([c[0][0][1:] for c in spawn.call_args_list], [["--game-pid", "4242"]])
            self.watch(0)
            self.watch(5000)                                            # the next game gets it again
            self.assertEqual(spawn.call_args[0][0][1:], ["--game-pid", "5000"])

    def test_no_game_or_a_copy_already_serving_it_starts_nothing(self):
        with mock.patch.object(platforms, "spawn_detached") as spawn:
            self.watch(0)
            self.watch(4242, running=True)
        spawn.assert_not_called()


if __name__ == "__main__":
    unittest.main()
