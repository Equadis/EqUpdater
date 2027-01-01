"""Opening the Addons page shows what is on disk at once; the online check of every source follows it."""

import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from equpdater import config
from equpdater.core import addons_ops, ops_host


class TestAddonsShowBeforeTheOnlineCheck(unittest.TestCase):
    def test_the_folders_are_listed_while_the_catalogue_is_still_loading(self):
        tmp = tempfile.mkdtemp(prefix="equ-first-paint-")
        self.addCleanup(shutil.rmtree, tmp, True)
        folder = os.path.join(tmp, "client", "Interface", "AddOns", "Bagnon")
        os.makedirs(folder)
        with open(os.path.join(folder, "Bagnon.toc"), "w", encoding="utf-8") as f:
            f.write("## Title: Bagnon\n")
        client = os.path.join(tmp, "client")
        open(os.path.join(client, "WoW.exe"), "wb").close()
        saved = config.CONFIG_FILE
        config.CONFIG_FILE = os.path.join(tmp, "config.json")
        self.addCleanup(setattr, config, "CONFIG_FILE", saved)
        settings = type("S", (), {"get": lambda _s, k, d=None: client if k == "game_dir" else d})()
        host = ops_host.OpsHost(settings)
        host.after = lambda ms, fn=None, *a: ms == 0 and fn(*a)
        release, finished = threading.Event(), threading.Event()
        self.addCleanup(release.set)

        def slow_catalogue(force=False):
            release.wait(20)
            return []
        shown = []
        with mock.patch.object(addons_ops, "fetch_addons_catalog", slow_catalogue), \
             mock.patch.object(host, "_render_addons", lambda *a, **k: shown.append(sorted(host._addons_status["addons"]))), \
             mock.patch.object(host, "_identify_addons_once", finished.set), \
             mock.patch.object(host, "_addon_dir_conflict_prompt", lambda c: False):
            host._addons_verify(force=True)
            end = time.time() + 10
            while ["Bagnon"] not in shown and time.time() < end:
                time.sleep(0.01)
            self.assertIn(["Bagnon"], shown, "listed before the catalogue answered")
            self.assertEqual(host._addons_status["state"], "verifying")
            release.set()
            self.assertTrue(finished.wait(20))
        self.assertEqual(host._addons_status["state"], "done")


if __name__ == "__main__":
    unittest.main()
