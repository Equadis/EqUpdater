"""EqVoice, installed like a mod but by its own setup program (its button: test_v3_footer). The setup is checked and run silently, never into an open
game, never from inside the game folder; its own uninstaller removes it; a release older than EqUpdater can drive is not
offered and does not hold PLAY back."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

try:
    from tests.ns import patch_all
    from tests.test_backend_behaviour import _Host
except ImportError:      # run as a script
    from ns import patch_all
    from test_backend_behaviour import _Host

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SETUP = b"MZ fake EqVoice setup"


def release(tag="v1.1.0", digest=True):
    asset = {"name": "EqVoice-Setup.exe", "size": len(SETUP),
             "browser_download_url": f"https://github.com/Equadis/EqVoice/releases/download/{tag}/EqVoice-Setup.exe"}
    if digest:
        asset["digest"] = "sha256:" + hashlib.sha256(SETUP).hexdigest()
    return {"tag_name": tag, "assets": [asset]}


class Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@unittest.skipUnless(os.name == "nt", "a Windows program")
class TestEqVoice(unittest.TestCase):

    def setUp(self):
        from tests import backend as app
        self.app = app
        self.pm = app._fetch_release_cached.__globals__["program_mod"]          # other test files reload the package
        self.mod = next(m for m in app.MODS_REGISTRY if m["id"] == "EqVoice")
        self.root = tempfile.mkdtemp(prefix="equ-eqvoice-")
        self.client = os.path.join(self.root, "Game")
        self.program = os.path.join(self.root, "Programs", "EqVoice")
        os.makedirs(self.client)
        os.makedirs(self.program)
        self.ran, self.code, self.writes_dll = [], 0, True
        for name, value in (("_run", self.fake_run), ("_registered_dir", lambda n: self.program),
                            ("client_exe_locked", lambda d: self.locked)):
            p = mock.patch.object(self.pm, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.locked = False
        self.addCleanup(shutil.rmtree, self.root, True)

    def fake_run(self, argv, timeout):
        self.ran.append(list(argv))
        self.seen = open(argv[0], "rb").read() if os.path.isfile(argv[0]) else b""
        if "--silent" in argv and self.code == 0 and self.writes_dll:
            open(os.path.join(self.client, "EqVoice.dll"), "wb").write(b"MZ dll")
        return self.code

    def install(self, rel=None):
        with patch_all(self.app, "secure_urlopen", lambda req, **kw: Resp(SETUP)), \
                mock.patch.object(self.pm, "secure_urlopen", lambda req, **kw: Resp(SETUP)):
            return self.app.install_mod(self.mod, self.client, release=rel or release())

    def record(self, version="1.1.0", wow=None):
        open(os.path.join(self.program, "EqVoice.exe"), "wb").write(b"MZ")
        with open(os.path.join(self.program, "install.json"), "w") as f:
            json.dump({"version": version, "wow_dir": wow or self.client}, f)

    def test_the_entry(self):
        self.assertNotIn("essential", self.mod)                          # its own button asks for it, "Install essential mods" does not
        self.assertIn("proximity voice chat", self.mod["description"])
        self.assertEqual(self.mod["repo_url"], "https://github.com/Equadis/EqVoice")
        order = self.app.DLL_LOAD_ORDER
        self.assertLess(order.index("ClassicAPI.dll"), order.index("EqVoice.dll"))      # its overhead icon hooks after it
        ids = {m["id"] for m in self.app.MODS_REGISTRY}
        self.assertLessEqual(set(self.mod["needs"]), ids)

    def test_an_unpublished_setup_named_by_the_variable_is_offered_and_installed_without_the_network(self):
        built = os.path.join(self.root, "EqVoice-Setup.exe")
        with open(built, "wb") as f:
            f.write(SETUP)

        def offline(*a, **k):
            raise AssertionError("asked the network")

        with mock.patch.dict(os.environ, {self.pm.TEST_SETUP_ENV: built}), patch_all(self.app, "secure_urlopen", offline), \
                patch_all(self.app, "_release_latest", offline), mock.patch.object(self.pm, "secure_urlopen", offline):
            rel = self.app._fetch_release_cached(self.mod, force=True)
            self.assertEqual(rel["tag_name"], "v1.1.0")
            self.assertEqual(self.pm.waiting_for_release(self.mod), "")
            self.assertEqual(self.app.install_mod(self.mod, self.client), ["EqVoice.dll"])
        self.assertEqual(self.seen, SETUP)
        self.assertIsNone(self.pm.test_release(self.mod))                       # without the variable there is no such thing

    def test_its_address_by_any_spelling_means_the_mod(self):
        for link in ("Equadis/EqVoice", "equadis/eqvoice/", "https://github.com/Equadis/EqVoice",
                     "https://github.com/Equadis/EqVoice.git",
                     "https://github.com/Equadis/EqVoice/releases/download/v1.1.0/EqVoice-Setup.exe"):
            self.assertEqual((self.app._fetch_release_cached.__globals__["program_mod_at"](link) or {}).get("id"), "EqVoice", link)
        for link in ("Equadis/EqUI", "https://github.com/someone/EqVoice", "EqVoice", ""):
            self.assertIsNone(self.app._fetch_release_cached.__globals__["program_mod_at"](link), link)

    def test_the_setup_runs_silently_for_this_game_from_outside_the_game_folder(self):
        self.assertEqual(self.install(), ["EqVoice.dll"])
        argv = self.ran[0]
        self.assertEqual(argv[1:], ["--silent", "--game", os.path.abspath(self.client)])
        self.assertEqual(self.seen, SETUP)
        self.assertFalse(os.path.abspath(argv[0]).lower().startswith(os.path.abspath(self.client).lower()),
                         "a folder the player may have excluded from Defender")
        self.assertFalse(os.path.exists(argv[0]), "the download is not left behind")

    def test_a_setup_without_a_published_checksum_or_with_another_one_is_not_run(self):
        with self.assertRaisesRegex(RuntimeError, "no checksum"):
            self.install(release(digest=False))
        bad = release()
        bad["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            self.install(bad)
        self.assertEqual(self.ran, [])

    def test_not_while_the_game_runs(self):
        self.locked = True
        with self.assertRaisesRegex(RuntimeError, "Close the game"):
            self.install()
        self.record()
        with self.assertRaisesRegex(OSError, "Close the game"):
            self.app.uninstall_mod(self.mod, self.client)
        self.assertEqual(self.ran, [])

    def test_a_setup_that_fails_or_leaves_nothing_says_so(self):
        self.code = 2
        with self.assertRaisesRegex(RuntimeError, "Close the game"):
            self.install()
        self.code = 9
        with self.assertRaisesRegex(RuntimeError, "code 9"):
            self.install()
        self.code, self.writes_dll = 0, False
        with self.assertRaisesRegex(RuntimeError, "EqVoice.dll is not there"):
            self.install()

    def test_a_release_with_the_old_setup_is_refused_and_said_so(self):
        with self.assertRaisesRegex(RuntimeError, "1.1.0 is not released yet"):
            self.install(release("v1.0.1"))
        self.assertEqual(self.ran, [])
        cfg = {}
        with patch_all(self.app, "load_config", lambda *a, **k: cfg), \
                patch_all(self.app, "update_config", lambda f, *a, **k: (f(cfg), cfg)[1]), \
                patch_all(self.app, "_release_latest", lambda src, raise_errors=False: release("v1.0.1")):
            self.assertIsNone(self.app._fetch_release_cached(self.mod, force=True))
        self.assertIn("not released yet", self.pm.waiting_for_release(self.mod))
        self.assertEqual(self.pm.not_released(self.mod, release("v1.2.0")), "")

    def test_removing_it_runs_its_own_uninstaller_and_takes_the_dll(self):
        self.record()
        open(os.path.join(self.client, "EqVoice.dll"), "wb").write(b"MZ")
        self.app.uninstall_mod(self.mod, self.client)
        self.assertEqual(self.ran, [[os.path.join(self.program, "EqVoice.exe"), "--uninstall", "--quiet", "--keep-folder"]])
        self.assertFalse(os.path.exists(self.program))
        self.assertFalse(os.path.exists(os.path.join(self.client, "EqVoice.dll")))

    def test_a_game_inside_the_program_folder_is_never_deleted(self):
        self.record()
        inner = os.path.join(self.program, "Game")
        os.makedirs(inner)
        with patch_all(self.pm, "installed", lambda *a: {"dir": self.program, "exe": os.path.join(self.program, "EqVoice.exe"), "version": "1.1.0"}):
            self.pm.uninstall(self.mod, inner)
        self.assertTrue(os.path.isdir(inner))

    def test_a_program_installed_for_another_game_folder_is_left_alone(self):
        self.record(wow=os.path.join(self.root, "Other"))
        open(os.path.join(self.client, "EqVoice.dll"), "wb").write(b"MZ")
        self.app.uninstall_mod(self.mod, self.client)
        self.assertEqual(self.ran, [])
        self.assertFalse(os.path.exists(os.path.join(self.client, "EqVoice.dll")))

    def test_an_installed_copy_is_named_by_its_own_record_never_by_running_a_setup(self):
        self.record("1.1.0")
        open(os.path.join(self.client, "EqVoice.dll"), "wb").write(b"MZ")
        same = lambda tag: self.app.identify_installed_release(self.mod, ["EqVoice.dll"], self.client, release(tag))  # noqa: E731
        self.assertTrue(same("v1.1.0"))
        self.assertFalse(same("v1.2.0"))
        self.assertEqual(self.ran, [])


@unittest.skipUnless(os.name == "nt", "a Windows program")
class TestEqVoiceInTheHost(_Host):

    def setUp(self):
        super().setUp()
        self.put("WoW.exe")
        self.lookups = self.m._note_lookup.__globals__["MOD_LOOKUPS"]
        self.lookups.pop("EqVoice", None)
        self.addCleanup(self.lookups.pop, "EqVoice", None)

    def test_adding_it_brings_what_it_needs_and_nothing_that_is_there(self):
        self.put("nampower.dll")
        with mock.patch.object(self.host, "_apply_mods"):
            self.host._mod_install("EqVoice")
        on = sorted(k for k, v in self.host._mod_pending_state.items() if v.get("enabled"))
        self.assertEqual(on, ["ClassicAPI", "EqVoice", "VanillaFixes"])
        self.assertEqual(self.dialogs.asked, [], "no question")

    def test_before_its_release_it_is_said_and_never_recorded_as_a_failure(self):
        old = mock.patch.object(self.host, "_apply_mods")
        with old as apply_mods, patch_all(self.m, "_release_latest", lambda src, raise_errors=False: release("v1.0.1")):
            self.host._mod_pending_state["EqVoice"] = {"enabled": True}
            self.host._apply_mods_worker(self.client, "EqVoice")
            self.assertNotIn("EqVoice", self.m.load_config().get("mods", {}))
            self.assertFalse(self.exists("dlls.txt"))
            self.host._mod_pending_state.clear()
            self.host._mod_install("EqVoice")
            apply_mods.assert_not_called()
        self.assertEqual(self.host._mod_pending_state, {})

    def test_a_failed_install_does_not_send_the_player_to_the_mods_page(self):
        self.m.update_config(lambda c: c.setdefault("mods", {}).__setitem__("EqVoice", {"error": "no"}))
        self.assertFalse(self.host._mods_have_errors())
        self.m.update_config(lambda c: c["mods"].__setitem__("dxvk", {"error": "no"}))
        self.assertTrue(self.host._mods_have_errors())

    def test_an_update_runs_the_setup_over_the_old_copy_without_removing_it_first(self):
        self.put("EqVoice.dll", content=b"old")
        self.m.update_config(lambda c: c.setdefault("mods", {}).__setitem__(
            "EqVoice", self.m.new_mod_record(managed=True, enabled=True, installed_version="1.1.0",
                                             installed_files=["EqVoice.dll"])))
        with patch_all(self.m, "_release_latest", lambda src, raise_errors=False: release("v1.2.0")), \
                patch_all(self.m, "install_mod", lambda *a, **kw: ["EqVoice.dll"]), \
                patch_all(self.m, "uninstall_mod") as gone:
            self.host._apply_mods_worker(self.client, "EqVoice")
        gone.assert_not_called()
        self.assertEqual(self.m.load_config()["mods"]["EqVoice"]["installed_version"], "v1.2.0")
        with open(os.path.join(self.client, "dlls.txt")) as f:
            self.assertEqual(f.read().split(), ["EqVoice.dll"])


if __name__ == "__main__":
    unittest.main()
