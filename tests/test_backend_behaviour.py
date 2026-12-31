"""What PLAY, the mod list and the texture packs do to a real client folder,
on the headless host the 3.0 launcher drives. (Moved from the 2.x window's
tests: the behaviour is the same, only the interface is gone.)"""

import hashlib
import io
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests import backend
from tests.ns import patch_all

PE = (b"MZ" + b"\0" * 58 + (64).to_bytes(4, "little") + b"PE\0\0"
      + (0x14c).to_bytes(2, "little") + b"\0" * 64)


class _Host(unittest.TestCase):
    """A throwaway client and configuration; ``self.dialogs`` answers."""

    def setUp(self):
        from equpdater import config
        self.m = backend
        self.tmp = tempfile.mkdtemp(prefix="equ-behaviour-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.client = os.path.join(self.tmp, "client")
        os.makedirs(os.path.join(self.client, "Data"))
        saved = config.CONFIG_FILE
        config.CONFIG_FILE = os.path.join(self.tmp, "config.json")
        self.addCleanup(setattr, config, "CONFIG_FILE", saved)
        client = self.client
        settings = type("S", (), {"get": lambda _s, k, d=None: client if k == "game_dir" else d})()
        self.dialogs = backend.AutoDialogs(yes=True)
        self.host = backend.OpsHost(settings, dialogs=self.dialogs)

    def put(self, *names, content=PE):
        for name in names:
            path = os.path.join(self.client, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(content)

    def exists(self, name):
        return os.path.exists(os.path.join(self.client, name))


class TestPlay(_Host):
    def play(self, spawn):
        P = self.m.platforms
        plan = lambda client, exe, settings=None, **k: P.LaunchPlan([exe], client, None, "windows")
        with mock.patch.object(P, "spawn_detached", spawn), \
                mock.patch.object(P, "launch_plan", plan), \
                patch_all(self.m, "enforce_autoloot", lambda c: []):
            self.host._launch_game()
        for observer in getattr(self.host, "_diag_observers", []):
            observer.stop()
        return self.host._diag_store().recent(1)[0]

    def test_play_starts_a_detached_process_and_records_it(self):
        self.put("WoW.exe")
        proc = mock.Mock(pid=4242)
        proc.poll.return_value = None
        spawn = mock.Mock(return_value=proc)
        record = self.play(spawn)
        self.assertEqual(spawn.call_count, 1)
        self.assertEqual(os.path.basename(spawn.call_args[0][0][-1]), "WoW.exe")
        self.assertEqual(record["processes"][0]["pid"], 4242)
        self.assertEqual(record["route"]["target"], "WoW.exe")

    @unittest.skipUnless(os.name == "nt", "VanillaFixes keeps Windows paths")
    def test_play_agrees_to_the_mod_list_so_vanillafixes_does_not_ask(self):
        """VanillaFixes asks when dlls.txt.cache is not exactly the listed files that exist: full paths, in order, CRLF between them."""
        self.put("WoW.exe", "VanillaFixes.exe", "nampower.dll", os.path.join("mods", "OctoLogin.dll"))
        self.put("dlls.txt", content=b"# by hand\r\nnampower.dll \r\n\r\ngone.dll\r\nmods\r\nmods/OctoLogin.dll\n")
        cache = os.path.join(self.client, "dlls.txt.cache")
        seen = []

        def spawn(*_a, **_k):
            with open(cache, "rb") as f:
                seen.append(f.read().decode("utf-8"))
            return mock.Mock(pid=1, poll=mock.Mock(return_value=None))
        self.play(spawn)
        self.assertEqual(seen, [os.path.join(self.client, "nampower.dll") + "\r\n" + os.path.join(self.client, "mods", "OctoLogin.dll")])

    def test_starting_wow_exe_itself_agrees_to_nothing(self):
        self.put("WoW.exe", "nampower.dll")
        self.put("dlls.txt", content=b"nampower.dll\n")
        self.play(mock.Mock(return_value=mock.Mock(pid=1, poll=mock.Mock(return_value=None))))
        self.assertFalse(self.exists("dlls.txt.cache"))

    def test_a_blocked_launch_says_where_it_stopped(self):
        spawn = mock.Mock(side_effect=AssertionError("must not start"))
        record = self.play(spawn)
        self.assertEqual((record["outcome"], record["blocked"]["stage"]), ("blocked", "executable"))
        self.put("WoW.exe")
        record = self.play(mock.Mock(side_effect=OSError(13, "Access is denied")))
        self.assertEqual((record["outcome"], record["blocked"]["stage"]), ("blocked", "process_creation"))
        self.assertIn("Access is denied", record["explanation"])


class TestModFiles(_Host):
    def record(self):
        self.m.update_config(lambda c: c.setdefault("mods", {}).__setitem__(
            "nampower", self.m.new_mod_record(managed=True, installed_version="v4.6.3",
                                              installed_files=["nampower.dll"])))

    def test_uninstalling_deletes_the_files_and_the_registration(self):
        self.put("WoW.exe", "nampower.dll")
        self.put("dlls.txt", content=b"nampower.dll\n")
        self.host._mod_uninstall("nampower")
        self.assertFalse(self.exists("nampower.dll"))
        self.assertFalse(self.exists("dlls.txt"))
        rec = self.m.load_config()["mods"]["nampower"]
        self.assertFalse(rec["managed"] or rec["enabled"])

    def test_declining_keeps_the_mod(self):
        self.put("WoW.exe", "nampower.dll")
        self.dialogs.yes = False
        self.host._mod_uninstall("nampower")
        self.assertTrue(self.exists("nampower.dll"))

    def test_stop_managing_keeps_the_files(self):
        self.put("WoW.exe", "nampower.dll")
        self.record()
        self.host._mod_release("nampower")
        rec = self.m.load_config()["mods"]["nampower"]
        self.assertFalse(rec["managed"])
        self.assertTrue(rec["released"])
        self.assertTrue(self.exists("nampower.dll"))
        self.assertNotIn("nampower", [x["id"] for x in self.host._found_mods()])


class TestNoDllWithoutConsent(_Host):
    """Nothing is installed unless the user said yes, and nothing is ever
    installed over a DLL already there."""

    def setUp(self):
        super().setUp()
        self.put("WoW.exe")

    def run_first_install(self):
        with mock.patch("threading.Thread") as thread:
            self.host._maybe_install_essential_mods()
        return thread

    def test_declining_installs_nothing(self):
        self.dialogs.yes = False
        thread = self.run_first_install()
        self.assertEqual(len(self.dialogs.asked), 1)
        thread.assert_not_called()
        self.assertEqual(self.host._mod_pending_state, {})

    def test_the_question_is_asked_once(self):
        self.m.update_config(lambda c: c.update(essential_mods_asked=True, auto_install_mods=False))
        thread = self.run_first_install()
        self.assertEqual(self.dialogs.asked, [])
        thread.assert_not_called()

    def test_a_discovered_dll_is_not_installed_over(self):
        mod = next(m for m in self.m.MODS_REGISTRY if m["id"] == "ClassicAPI")
        self.put(*mod["installed_files"], content=b"the user's own build")
        self.host._discover_existing_mods(self.client)
        installs = []
        with patch_all(self.m, "install_mod", lambda *a, **kw: installs.append(a) or []), \
                patch_all(self.m, "_fetch_release_cached", side_effect=RuntimeError("offline")):
            self.host._apply_mods_worker(self.client, only_mod_id=None)
        self.assertNotIn(mod, [a[0] for a in installs])
        with open(os.path.join(self.client, mod["installed_files"][0]), "rb") as f:
            self.assertEqual(f.read(), b"the user's own build")


class TestTexturePackDownload(unittest.TestCase):
    """Replacing a pack keeps the user's copy; a bad checksum changes nothing."""

    def setUp(self):
        from equpdater import mpq
        self.mpq = mpq
        self.data = tempfile.mkdtemp(prefix="equ-data-")
        self.addCleanup(shutil.rmtree, self.data, True)
        self.path = os.path.join(self.data, "patch-Z.mpq")
        with open(self.path, "wb") as f:
            f.write(b"theirs")
        self.body = b"the source's build"
        body = self.body

        class Resp(io.BytesIO):
            headers = {}

        patch = patch_all(backend, "secure_urlopen", lambda *a, **kw: Resp(body))
        patch.start()
        self.addCleanup(patch.stop)

    def get(self, sha):
        remote = self.mpq.Remote(sha, None, "https://github.com/o/r/x.mpq")
        return backend.download_mpq(remote, self.data, "patch-Z.mpq", keep_existing=True)

    def read(self):
        with open(self.path, "rb") as f:
            return f.read()

    def test_replace_keeps_their_file(self):
        sha = hashlib.sha256(self.body).hexdigest()
        self.assertEqual(self.get(sha), sha)
        kept = [n for n in os.listdir(self.data) if n.endswith(".bak")]
        self.assertEqual(len(kept), 1)
        with open(os.path.join(self.data, kept[0]), "rb") as f:
            self.assertEqual(f.read(), b"theirs")
        self.assertEqual(self.read(), self.body)

    def test_a_bad_checksum_changes_nothing(self):
        with self.assertRaises(RuntimeError):
            self.get("0" * 64)
        self.assertEqual(os.listdir(self.data), ["patch-Z.mpq"])
        self.assertEqual(self.read(), b"theirs")


class TestPlannerDecisions(unittest.TestCase):
    STATE = {"managed": True, "enabled": True, "installed_version": "1.4",
             "installed_files": ["ClassicAPI.dll"]}

    def offered(self, remote, **state):
        mod = next(m for m in backend.MODS_REGISTRY if m["id"] == "ClassicAPI")
        latest = None if remote is None else {"latest_version": remote}
        return backend.mod_plan(mod, dict(self.STATE, **state), latest).will_update

    def test_only_a_newer_release_of_a_managed_mod_is_offered(self):
        self.assertTrue(self.offered("1.5"))
        self.assertFalse(self.offered("V89", installed_version="V90"))
        self.assertFalse(self.offered("9.9", managed=False))
        self.assertFalse(self.offered(None))

    def test_addon_ownership_of_inherited_records(self):
        git = {"git": "https://github.com/o/r", "sha": "a" * 40}
        self.assertTrue(backend.addon_is_managed(git))
        self.assertFalse(backend.addon_is_managed(dict(git, managed=False)))
        self.assertFalse(backend.addon_is_managed({"git": None, "sha": None}))
        self.assertFalse(backend.addon_is_managed(None))

    def test_listed_addons_are_offered_but_not_recommended(self):
        self.assertFalse(set(backend.LISTED_ADDONS) & set(backend.RECOMMENDED_ADDONS))
        for name, url in backend.LISTED_ADDONS.items():
            self.assertEqual(backend.CURATED_ADDONS[name], url, name)


class TestUnchangedDllList(unittest.TestCase):
    """Rewriting the same list must not make VanillaFixes ask again."""

    def test_adding_a_listed_dll_keeps_the_agreement_and_a_new_one_drops_it(self):
        from tests import backend as app
        with tempfile.TemporaryDirectory() as client:
            app.add_dll(client, "nampower.dll")
            cache = os.path.join(client, "dlls.txt.cache")
            with open(cache, "w") as f:
                f.write("agreed")
            app.add_dll(client, "nampower.dll")
            self.assertTrue(os.path.exists(cache), "nothing changed, yet the agreement was dropped")
            app.add_dll(client, "ClassicAPI.dll")
            self.assertFalse(os.path.exists(cache), "a real change must be asked about again")


if __name__ == "__main__":
    unittest.main()
