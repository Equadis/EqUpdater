"""The support ZIP's Linux report: each known cause is named, and nothing private leaves."""

import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from tests.test_linux_support import Packaged, packaged_env

PERMS = "7f00-7f01 r-xp 00000000 08:01 {n}   {path}\n"


class TestLinuxReport(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-linuxdiag-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.client = os.path.join(self.dir, "OctoWoW")
        os.makedirs(self.client)
        self.write("maps", "")
        self.write("mounts", "")

    def write(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(text)

    def report(self, env=None, launcher=None, output="", which=lambda name: "/usr/bin/" + name):
        from equpdater import linuxdiag
        with Packaged() as platforms, mock.patch.object(linuxdiag, "platforms", platforms), \
                mock.patch.object(shutil, "which", which), \
                mock.patch.object(platforms, "launch_problems", lambda plan, which: []):
            return linuxdiag.report(self.client, launcher, output, env or packaged_env(), self.dir,
                                    os.path.join(self.dir, "os-release"))

    def test_a_working_setup_has_no_findings(self):
        self.write("maps", PERMS.format(n=1, path="/usr/lib/libglib-2.0.so.0")
                   + PERMS.format(n=2, path="/usr/lib/gio/modules/libgvfsdbus.so")
                   + "7f02-7f03 rw-p 00000000 00:00 0 \n")
        self.write("os-release", 'NAME=Arch\nPRETTY_NAME="Arch Linux"\nID=arch\nHOME_URL="https://x"\n')
        got = self.report()
        self.assertEqual(got["findings"], [])
        self.assertEqual(got["system"]["pretty_name"], "Arch Linux")
        self.assertEqual(got["system_libraries_in_use"], ["/usr/lib/libglib-2.0.so.0"])
        self.assertEqual(got["gio_modules_loaded"], ["/usr/lib/gio/modules/libgvfsdbus.so"])
        self.assertIn("LD_LIBRARY_PATH", got["environment"])
        self.assertEqual(got["given_to_the_game"], {})

    def test_a_bundled_glib_is_named(self):
        from equpdater import linuxdiag
        bundle = "/tmp/.mount_EqUpda/usr/bin/_internal"
        libraries = [bundle + "/libglib-2.0.so.0", bundle + "/libQt6Core.so.6", "/usr/lib/libstdc++.so.6"]
        with Packaged() as platforms, mock.patch.object(linuxdiag, "platforms", platforms), \
                mock.patch.object(sys, "_MEIPASS", bundle):
            found = linuxdiag.package_findings({}, libraries)
        self.assertEqual(len(found), 1)
        self.assertIn("libglib-2.0.so.0 was loaded from EqUpdater's package", found[0])

    def test_foreign_modules_and_preloads_are_named(self):
        found = self.report(packaged_env(GIO_EXTRA_MODULES="/snap/x/gio", LD_PRELOAD="/x.so"))["findings"]
        self.assertEqual([f.split(" is set")[0] for f in found], ["LD_PRELOAD", "GIO_EXTRA_MODULES"])

    def test_no_runner_is_named(self):
        found = self.report(which=lambda name: None)["findings"]
        self.assertEqual(len(found), 1)
        self.assertIn("no wine or umu-run", found[0])

    def test_the_runners_own_complaint_is_picked_out(self):
        got = self.report(output="fixme:x\nwine: /tmp/a/libssl.so.3: version `OPENSSL_3.2.0' not found\n")
        self.assertEqual(got["runner_problems"], ["wine: /tmp/a/libssl.so.3: version `OPENSSL_3.2.0' not found"])
        self.assertEqual(len(got["findings"]), 1)

    def test_the_filesystem_of_the_game_folder(self):
        from equpdater import linuxdiag
        mounts = ("/dev/a / ext4 rw,relatime 0 0\n"
                  "/dev/b /run/media/me/My\\040Games ntfs3 ro,noexec,uid=1000 0 0\n")
        self.assertEqual(linuxdiag.mount_of("/run/media/me/My Games/OctoWoW", mounts),
                         {"type": "ntfs3", "read_only": True, "noexec": True})
        self.assertEqual(linuxdiag.mount_of("/home/me", mounts),
                         {"type": "ext4", "read_only": False, "noexec": False})

    def test_the_support_zip_has_it_with_the_crash_reports_and_without_private_data(self):
        from equpdater import diagnostics, linuxdiag
        from equpdater.core import crashlog
        logs = os.path.join(self.dir, "logs")
        os.makedirs(logs)
        for n in range(4):
            with open(os.path.join(logs, f"crash-2026010{n}-120000-native.txt"), "w") as f:
                f.write(f"crash {n} in /home/alice/x token=SECRET1\n")
        env = packaged_env(LD_PRELOAD="/home/alice/hook.so", QT_PLUGIN_PATH="/run/media/alice/qt",
                           API_KEY="SECRET2", WINEPREFIX="/home/alice/pfx", EQU3_DATA_DIR=self.dir)
        store = diagnostics.Store(os.path.join(self.dir, "store"))
        dest = os.path.join(self.dir, "out.zip")
        with Packaged() as platforms, mock.patch.dict(os.environ, env), \
                mock.patch.object(diagnostics, "platforms", platforms), \
                mock.patch.object(linuxdiag, "platforms", platforms), \
                mock.patch.object(crashlog, "logs_dir", lambda: logs):
            planned = [name for name, _why in diagnostics.plan_bundle({"id": "a"}, None, store)[0]]
            diagnostics.export_bundle(dest, {"id": "a", "client_root": self.client}, None, store, home="/home/alice")
        with zipfile.ZipFile(dest) as z:
            members = {n: z.read(n).decode("utf-8") for n in z.namelist()}
        crashes = [n for n in members if n.startswith("equpdater-crashes/")]
        self.assertEqual(crashes, ["equpdater-crashes/crash-20260102-120000-native.txt",
                                   "equpdater-crashes/crash-20260103-120000-native.txt"])
        self.assertLessEqual({"linux.json", *crashes}, set(planned))
        report = json.loads(members["linux.json"])
        self.assertIn("LD_PRELOAD is set: it is loaded into EqUpdater and the game.", report["findings"])
        self.assertEqual(report["environment"]["WINEPREFIX"], "<home>/pfx")
        joined = "\n".join(members.values())
        for gone in ("alice", "SECRET1", "SECRET2"):
            self.assertNotIn(gone, joined)

    def test_windows_reports_have_no_linux_part(self):
        from equpdater import diagnostics
        store = diagnostics.Store(os.path.join(self.dir, "store"))
        with mock.patch.object(diagnostics.platforms, "LINUX", False):
            planned = [name for name, _why in diagnostics.plan_bundle({"id": "a"}, None, store)[0]]
        self.assertNotIn("linux.json", planned)


if __name__ == "__main__":
    unittest.main()
