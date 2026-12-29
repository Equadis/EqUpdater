"""Linux: what the programs EqUpdater starts receive, restarting an AppImage, and game files spelled in another case.

The platform flags are switched and process creation is mocked, so this runs on Windows too; ``StrictCase`` gives a
Windows machine Linux's file names."""

import hashlib
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from tests.strictcase import StrictCase
from tests.test_platforms import On, modules

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

MOUNT = os.path.abspath(os.path.join(tempfile.gettempdir(), ".mount_EqUpda"))
BUNDLE = os.path.join(MOUNT, "usr", "bin", "_internal")


def packaged_env(**extra) -> dict:
    """EqUpdater's own environment inside the AppImage. AppRun puts usr/lib on LD_LIBRARY_PATH, PyInstaller's
    bootloader saves that as _ORIG and puts its folder first, and its PySide6 hook names the bundled Qt."""
    lib = os.path.join(MOUNT, "usr", "lib")
    return {"HOME": "/home/me", "PATH": "/usr/bin", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
            "APPIMAGE": "/home/me/EqUpdater.AppImage", "APPDIR": MOUNT, "ARGV0": "EqUpdater", "OWD": "/home/me",
            "LD_LIBRARY_PATH": os.pathsep.join((BUNDLE, lib)), "LD_LIBRARY_PATH_ORIG": lib,
            "QT_PLUGIN_PATH": os.path.join(BUNDLE, "PySide6", "Qt", "plugins"),
            "QML2_IMPORT_PATH": os.path.join(BUNDLE, "PySide6", "Qt", "qml"),
            "QT_QUICK_CONTROLS_STYLE": "Basic",
            "_PYI_ARCHIVE_FILE": os.path.join(MOUNT, "usr", "bin", "EqUpdater3"),
            "_PYI_APPLICATION_HOME_DIR": BUNDLE, "_PYI_PARENT_PROCESS_LEVEL": "1", **extra}


CLEAN = {"HOME": "/home/me", "PATH": "/usr/bin", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus"}


class Packaged(On):
    """Linux, running from inside the AppImage."""

    def __init__(self, **extra):
        super().__init__("linux")
        self.env = packaged_env(**extra)

    def __enter__(self):
        platforms = super().__enter__()
        for p in (mock.patch.object(sys, "_MEIPASS", BUNDLE, create=True),
                  mock.patch.object(sys, "frozen", True, create=True),
                  mock.patch.dict(os.environ, self.env)):
            p.start()
            self.patches.append(p)
        return platforms


class TestNothingFromThePackageReachesOtherPrograms(unittest.TestCase):
    def test_a_program_gets_the_players_environment_back(self):
        with Packaged() as platforms:
            self.assertEqual(platforms.child_env(packaged_env()), CLEAN)

    def test_the_players_own_library_and_plugin_folders_are_kept(self):
        lib = os.path.join(MOUNT, "usr", "lib")
        mine = os.path.abspath("/opt/mine/lib")
        env = packaged_env(LD_LIBRARY_PATH_ORIG=os.pathsep.join((lib, mine)),
                           QT_PLUGIN_PATH=os.pathsep.join((os.path.join(BUNDLE, "plugins"), mine)))
        with Packaged() as platforms:
            got = platforms.child_env(env)
        self.assertEqual(got, dict(CLEAN, LD_LIBRARY_PATH=mine, QT_PLUGIN_PATH=mine))

    def test_an_unrelated_appdir_variable_takes_nothing_with_it(self):
        home = os.path.abspath("/home/me")
        env = {"APPDIR": home, "WINEPREFIX": os.path.join(home, "pfx")}
        with On("linux") as platforms:
            self.assertEqual(platforms.child_env(env), {"WINEPREFIX": os.path.join(home, "pfx")})

    def test_wine_is_planned_with_the_clean_environment(self):
        with Packaged() as platforms, mock.patch.dict(os.environ, packaged_env(), clear=True):
            plan = platforms.launch_plan("/g", "/g/WoW.exe", {}, which=lambda n: "/usr/bin/" + n)
        self.assertEqual(plan.argv, ["/usr/bin/wine", "/g/WoW.exe"])
        self.assertEqual(plan.env, CLEAN)

    def test_the_sign_in_store_runs_secret_tool_with_the_clean_environment(self):
        from equpdater.core import credstore
        seen = []

        def run(cmd, **kw):
            seen.append(kw.get("env"))
            return mock.Mock(returncode=0, stdout=b"x")
        store = credstore.SecretToolStore(run=run)
        with Packaged(), mock.patch.dict(os.environ, packaged_env(), clear=True), \
                mock.patch.object(credstore, "platforms", modules()[1], create=True):
            store.set("s", "a", "x")
            store.get("s", "a")
            store.delete("s", "a")
        self.assertEqual(seen, [CLEAN] * 3)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestTheInterface(unittest.TestCase):
    def started(self, action):
        """The one program ``action`` starts on Linux inside the AppImage: (command, environment)."""
        calls = []
        with Packaged() as platforms, mock.patch.dict(os.environ, packaged_env(), clear=True), \
                mock.patch("equpdater.platforms", platforms), \
                mock.patch.object(platforms.subprocess, "Popen",
                                  lambda cmd, **kw: calls.append((cmd, kw.get("env"))) or mock.Mock()):
            action()
        self.assertEqual(len(calls), 1)
        return calls[0]

    def test_a_link_opens_in_the_players_browser_with_the_clean_environment(self):
        from PySide6.QtCore import QUrl
        from equpdater.qtui import desktop
        with mock.patch.object(desktop, "QDesktopServices") as qt:
            cmd, env = self.started(lambda: desktop.open_url(QUrl("https://octowow.st/a?b=c%20d")))
        self.assertEqual(cmd, ["xdg-open", "https://octowow.st/a?b=c%20d"])
        self.assertEqual(env, CLEAN)
        qt.openUrl.assert_not_called()

    def test_restarting_starts_the_appimage_not_the_program_on_its_mount(self):
        from equpdater.qtui import main as qmain
        with mock.patch.object(qmain, "QGuiApplication", mock.Mock()), \
                mock.patch.object(os.path, "isfile", lambda p: True):
            cmd, env = self.started(qmain.restart_app)
        self.assertEqual(cmd, ["/home/me/EqUpdater.AppImage"])
        self.assertEqual(env, CLEAN)


class TestOtherSpellings(unittest.TestCase):
    """A client with ``data``, ``wow.exe`` or ``DLLS.txt``. Wine opens an exactly spelled file first, so a second
    ``Data`` or ``dlls.txt`` beside the player's would hide it from the game."""

    def setUp(self):
        self.app, self.platforms = modules()
        self.dir = tempfile.mkdtemp(prefix="equ-spelling-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for p in (mock.patch.object(self.platforms, "WINDOWS", False), StrictCase(self.dir)):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)

    def write(self, rel, data=b"x"):
        path = os.path.join(self.dir, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def read(self, rel):
        with open(os.path.join(self.dir, *rel.split("/")), "rb") as f:
            return f.read()

    def test_the_game_folder_is_recognised(self):
        from equpdater.core import install
        self.write("wow.exe", b"MZ" + bytes(install.MIN_EXE_BYTES))
        for n in range(install.MIN_MPQ_FILES):
            self.write(f"data/patch-{n}.MPQ")
        self.assertEqual(install.inspect_folder(self.dir).state, "complete")

    def test_a_mod_is_added_to_the_players_own_list(self):
        self.write("DLLS.txt", b"mine.dll\n")
        self.app.add_dll(self.dir, "nampower.dll")
        self.assertEqual(self.read("DLLS.txt").split(), [b"nampower.dll", b"mine.dll"])
        self.assertEqual([n for n in os.listdir(self.dir) if n.lower() == "dlls.txt"], ["DLLS.txt"])

    def test_the_client_check_finds_the_files_that_are_there(self):
        from equpdater.core import clientupdate as cu
        body = b"archive bytes"
        self.write("data/Patch.MPQ", body)
        manifest = cu.Manifest("v", 1 << 20, hashlib.sha1(body).digest(), [cu.Entry("Data/patch.mpq", len(body), 0)])
        self.assertEqual(cu.check(self.dir, manifest).files, {})

    def test_the_game_version_is_read(self):
        exe = bytearray(0x00437c10)
        exe[0x00437bfc:0x00437c00], exe[0x00437c04:0x00437c0a] = b"5875", b"1.12.1"
        self.write("wow.exe", bytes(exe))
        self.assertEqual(self.app.get_client_version(self.dir), "1.12.1 (5875)")

    def test_the_troubleshooter_reads_the_mod_list(self):
        self.write("Dlls.txt", b"nampower.dll\n")
        self.write("nampower.dll")
        rows = {r["file"]: r for r in self.app.diagnostics.launch_components(self.dir, "VanillaFixes.exe")}
        self.assertTrue(rows["dlls.txt"]["present"])
        self.assertTrue(rows["nampower.dll"]["listed_in_dlls_txt"])


if __name__ == "__main__":
    unittest.main()
