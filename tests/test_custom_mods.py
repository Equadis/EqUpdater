"""Custom mods: one .dll from a GitHub, Codeberg or OctoWoW Git release,
installed to mods/<file>.dll and registered in dlls.txt, kept in the config
and put into MODS_REGISTRY so the ordinary mod code installs, updates and
removes it."""

import os
import shutil
import sys
import tempfile
import unittest

try:
    from tests.ns import patch_all
except ImportError:      # run as a script
    from ns import patch_all
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DLL = b"MZ fake custom mod"


def zip_bytes(files: dict) -> bytes:
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


#: A mod with no DLL: an addon and a sound, in the archive's own top folder.
ADDON_ZIP = {"CoolMod-2.0/Interface/AddOns/CoolMod/CoolMod.toc": b"## Title",
             "CoolMod-2.0/Interface/AddOns/CoolMod/CoolMod.lua": b"-- lua",
             "CoolMod-2.0/Sound/cool.wav": b"RIFF"}


class Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def release(*names, tag="v2.0"):
    return {"tag_name": tag, "assets": [
        {"name": n, "size": 1024,
         "browser_download_url": f"https://github.com/someone/CoolMod/"
                                 f"releases/download/{tag}/{n}"}
        for n in names]}


class TestParseLink(unittest.TestCase):

    def setUp(self):
        from tests import backend as app
        self.app = app

    def parse(self, url):
        return self.app.parse_mod_release_link(url)

    def test_repository_and_releases_page(self):
        for url in ("https://github.com/someone/CoolMod",
                    "https://github.com/someone/CoolMod/releases",
                    "https://github.com/someone/CoolMod/releases/latest"):
            self.assertEqual(self.parse(url),
                             {"kind": "github_release", "owner": "someone",
                              "repo": "CoolMod", "asset": None})

    def test_a_release_download_names_the_dll(self):
        src = self.parse("https://github.com/someone/CoolMod/releases/"
                         "download/v2.0/Cool%20Mod.dll")
        self.assertEqual(src["asset"], "Cool Mod.dll")

    def test_codeberg_and_octowow_git(self):
        self.assertEqual(self.parse("https://codeberg.org/a/b")["kind"],
                         "codeberg_release")
        src = self.parse("https://octowow.st/git/a/b")
        self.assertEqual((src["kind"], src["forge"]),
                         ("gitea_release", "octowow.st/git"))

    def test_refused(self):
        for url in ("", "http://github.com/a/b", "https://example.com/a/b",
                    "https://github.com/a/b/blob/main/x.dll",
                    "https://github.com/a/b/releases/download/v1/x.exe",
                    "https://github.com/a/b/releases/download/v1/x.tar.gz"):
            with self.assertRaises(ValueError, msg=url):
                self.parse(url)

    def test_release_dlls(self):
        self.assertEqual(self.app.release_dlls(
            release("b.dll", "notes.txt", "A.DLL", "src.zip")), ["A.DLL", "b.dll"])
        self.assertEqual(self.app.release_dlls(None), [])


class CustomModBase(unittest.TestCase):

    def setUp(self):
        from tests import backend as app
        self.app = app
        self.cfg = {}
        load = lambda *a, **k: self.cfg

        def update(mutator, *a, **k):
            mutator(self.cfg)
            return self.cfg
        self.patches = [patch_all(app, "load_config", load),
                        patch_all(app, "update_config", update)]
        for p in self.patches:
            p.start()
        self.client = tempfile.mkdtemp(prefix="equ-custom-mod-")
        self.src = {"kind": "github_release", "owner": "someone",
                    "repo": "CoolMod", "asset": None}

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.app.load_custom_mods({})
        shutil.rmtree(self.client, ignore_errors=True)

    def dlls(self):
        with open(os.path.join(self.client, "dlls.txt")) as f:
            return f.read().splitlines()


class TestZipPlan(unittest.TestCase):

    def setUp(self):
        from tests import backend as app
        self.app = app

    def test_the_archives_own_top_folder_is_dropped(self):
        plan = self.app.mod_zip_plan(list(ADDON_ZIP) + ["CoolMod-2.0/"])
        self.assertEqual([d for _, d in plan],
                         ["Interface/AddOns/CoolMod/CoolMod.toc",
                          "Interface/AddOns/CoolMod/CoolMod.lua",
                          "Sound/cool.wav"])

    def test_game_folders_are_kept_as_they_are(self):
        plan = self.app.mod_zip_plan(["Interface/AddOns/A/A.toc",
                                      "Interface/AddOns/A/A.lua"])
        self.assertEqual(plan[0][1], "Interface/AddOns/A/A.toc")
        plan = self.app.mod_zip_plan(["comfyatmos.dll", "comfyatmos.ini"])
        self.assertEqual([d for _, d in plan], ["comfyatmos.dll", "comfyatmos.ini"])

    def test_refused(self):
        for names in (["../evil.dll"], ["a/../../evil.dll"], ["/abs.dll"],
                      ["C:/Windows/x.dll"], ["Mod/WoW.exe"], ["run.bat"], []):
            with self.assertRaises(ValueError, msg=names):
                self.app.mod_zip_plan(names)

    def test_the_dll_it_loads(self):
        dll = self.app.mod_zip_dll
        self.assertEqual(dll(["comfyatmos.dll", "Interface/AddOns/C/C.toc"]),
                         "comfyatmos.dll")
        self.assertEqual(dll(["mods/x.dll"]), "mods/x.dll")
        self.assertIsNone(dll(["Interface/AddOns/C/C.toc"]))     # none: fine
        self.assertIsNone(dll(["a.dll", "b.dll"]))           # which? not ours
        self.assertIsNone(dll(["Interface/AddOns/C/lib.dll"]))   # not loadable

    def test_release_files_dlls_first(self):
        self.assertEqual(self.app.release_mod_files(release(
            "Mod-1.0.zip", "b.dll", "notes.txt", "patch-Z.MPQ", "A.DLL")),
            ["A.DLL", "b.dll", "Mod-1.0.zip", "patch-Z.MPQ"])

    def test_the_pattern_finds_the_next_release(self):
        import fnmatch
        pat = self.app.custom_asset_pattern("CoolMod-2.0.zip")
        self.assertTrue(fnmatch.fnmatch("CoolMod-2.1.zip", pat))
        self.assertTrue(fnmatch.fnmatch("CoolMod-10.0.zip", pat))
        self.assertFalse(fnmatch.fnmatch("Other-2.1.zip", pat))
        self.assertEqual(self.app.custom_asset_pattern("[x]1.zip"), "[[]x]*.zip")


class TestRegistry(CustomModBase):

    def test_added_mod_is_an_ordinary_registry_entry(self):
        mid = self.app.add_custom_mod(self.src, "CoolMod.dll")
        mod = next(m for m in self.app.MODS_REGISTRY if m["id"] == mid)
        self.assertTrue(mod["custom"])
        self.assertFalse(mod["essential"])
        self.assertEqual(mod["name"], "CoolMod")
        self.assertEqual(mod["register_dll"], "mods/CoolMod.dll")
        self.assertEqual(mod["installed_files"], ["mods/CoolMod.dll"])
        self.assertEqual(mod["repo_url"], "https://github.com/someone/CoolMod")
        self.assertEqual(self.cfg["custom_mods"], [
            {"kind": "github_release", "owner": "someone", "repo": "CoolMod",
             "dll": "CoolMod.dll"}])

    def test_loaded_again_from_the_config(self):
        self.app.add_custom_mod(self.src, "CoolMod.dll")
        self.app.load_custom_mods({})
        self.assertFalse(any(m.get("custom") for m in self.app.MODS_REGISTRY))
        self.assertEqual(self.app.load_custom_mods(self.cfg),
                         ["custom:coolmod.dll"])
        self.assertEqual(self.app.load_custom_mods(self.cfg),
                         ["custom:coolmod.dll"])          # not twice
        self.assertEqual(sum(1 for m in self.app.MODS_REGISTRY
                             if m.get("custom")), 1)

    def test_names_already_used_are_refused(self):
        # The same file on disk (OctoLogin is mods/OctoLogin.dll), or a
        # listed file that is not loaded through dlls.txt: VanillaFixes'
        # loader, DXVK's DirectX proxy.
        for dll in ("octologin.dll", "VfPatcher.dll", "d3d9.dll"):
            self.assertIsNotNone(self.app.custom_mod_conflict(dll), dll)
        self.app.add_custom_mod(self.src, "CoolMod.dll")
        with self.assertRaises(ValueError):
            self.app.add_custom_mod(self.src, "coolmod.DLL")
        for dll in ("../x.dll", "a/b.dll", "x.exe", "", ".dll"):
            self.assertIsNotNone(self.app.custom_mod_conflict(dll), dll)

    def test_the_same_repository_twice_says_so(self):
        self.app.add_custom_mod(self.src, "CoolMod.dll")
        same = dict(self.src, owner="SomeOne", repo="coolmod")   # any case
        self.assertEqual(self.app.custom_mod_conflict("CoolMod.dll", same),
                         "That mod is already in the Mods list.")
        fork = dict(self.src, owner="another")
        self.assertEqual(self.app.custom_mod_conflict("CoolMod.dll", fork),
                         "A mod with that file name is already in the "
                         "Mods list.")    # both would be mods/CoolMod.dll

    def test_a_fork_of_a_listed_mod_can_be_added(self):
        """A user could not add github.com/brues-code/UnitXP_SP3: its DLL has
        the listed Codeberg build's file name, and the name alone was the
        test. The fork goes to mods/UnitXP_SP3.dll, a different file."""
        fork = {"kind": "github_release", "owner": "brues-code",
                "repo": "UnitXP_SP3", "asset": None}
        self.assertIsNone(self.app.custom_mod_conflict("UnitXP_SP3.dll", fork))
        mid = self.app.add_custom_mod(fork, "UnitXP_SP3.dll")
        self.assertEqual(mid, "custom:unitxp_sp3.dll")
        entry = next(m for m in self.app.MODS_REGISTRY if m["id"] == mid)
        self.assertEqual(entry["installed_files"], ["mods/UnitXP_SP3.dll"])
        self.assertEqual(entry["repo_url"],
                         "https://github.com/brues-code/UnitXP_SP3")
        # The listed build keeps its own identity and file.
        listed = next(m for m in self.app.MODS_REGISTRY
                      if m["id"] == "UnitXP_SP3")
        self.assertEqual(listed["installed_files"], ["UnitXP_SP3.dll"])
        # Two builds of one mod: each knows the other.
        self.assertEqual(self.app.mod_twins("UnitXP_SP3"), [mid])
        self.assertEqual(self.app.mod_twins(mid), ["UnitXP_SP3"])
        self.assertEqual(self.app.mod_twins("ClassicAPI"), [])
        self.assertEqual(self.app.mod_twins("dxvk"), [])     # not in dlls.txt
        # Still there after a restart.
        self.assertIn(mid, self.app.load_custom_mods(self.cfg))

    def test_forget(self):
        mid = self.app.add_custom_mod(self.src, "CoolMod.dll")
        self.cfg["mods"] = {mid: {"enabled": True}, "ClassicAPI": {}}
        self.cfg["mod_release_cache"] = {mid: {}}
        self.app.forget_custom_mod(mid)
        self.assertEqual(self.cfg["custom_mods"], [])
        self.assertEqual(self.cfg["mods"], {"ClassicAPI": {}})
        self.assertEqual(self.cfg["mod_release_cache"], {})
        self.assertFalse(any(m["id"] == mid for m in self.app.MODS_REGISTRY))


class TestInstall(CustomModBase):

    def mod(self, src=None, dll="CoolMod.dll"):
        mid = self.app.add_custom_mod(src or self.src, dll)
        return next(m for m in self.app.MODS_REGISTRY if m["id"] == mid)

    def test_installs_only_the_chosen_dll_into_mods(self):
        urls = []

        def fetch(req, **kw):
            urls.append(req.full_url)
            return Resp(DLL)
        with patch_all(self.app, "secure_urlopen", fetch):
            written = self.app.install_mod(
                self.mod(), self.client,
                release("Other.dll", "CoolMod.dll", "CoolMod-src.zip"))
        self.assertEqual(written, ["mods/CoolMod.dll"])
        self.assertEqual(urls, ["https://github.com/someone/CoolMod/releases/"
                                "download/v2.0/CoolMod.dll"])
        with open(os.path.join(self.client, "mods", "CoolMod.dll"), "rb") as f:
            self.assertEqual(f.read(), DLL)

    def test_a_name_with_wildcards_is_matched_exactly(self):
        with patch_all(self.app, "secure_urlopen",
                               lambda req, **kw: Resp(DLL)):
            written = self.app.install_mod(
                self.mod(dll="Mod[1].dll"), self.client,
                release("Mod1.dll", "Mod[1].dll"))
        self.assertEqual(written, ["mods/Mod[1].dll"])

    def test_codeberg_and_octowow_git_honour_the_mods_folder(self):
        for src in ({"kind": "codeberg_release", "owner": "a", "repo": "b"},
                    {"kind": "gitea_release", "owner": "a", "repo": "b",
                     "forge": "octowow.st/git"}):
            self.app.load_custom_mods({})
            self.cfg.clear()
            with patch_all(self.app, "secure_urlopen",
                                   lambda req, **kw: Resp(DLL)):
                written = self.app.install_mod(
                    self.mod(src), self.client, release("CoolMod.dll"))
            self.assertEqual(written, ["mods/CoolMod.dll"], src["kind"])

    def test_latest_release_for_each_host(self):
        calls = []
        with patch_all(self.app, "_github_latest",
                               lambda *a, **k: calls.append("gh") or {}), \
                patch_all(self.app, "_codeberg_latest",
                                  lambda *a, **k: calls.append("cb") or {}), \
                patch_all(self.app, "_gitea_latest",
                                  lambda api, *a, **k: calls.append(api) or {}):
            self.app._release_latest({"kind": "github_release", "owner": "a",
                                      "repo": "b"})
            self.app._release_latest({"kind": "codeberg_release", "owner": "a",
                                      "repo": "b"})
            self.app._release_latest({"kind": "gitea_release", "owner": "a",
                                      "repo": "b", "forge": "octowow.st/git"})
        self.assertEqual(calls[:2], ["gh", "cb"])
        self.assertIn("octowow.st", calls[2])

    def test_registered_after_the_known_mods_and_removed_cleanly(self):
        mod = self.mod()
        with open(os.path.join(self.client, "dlls.txt"), "w") as f:
            f.write("mods/OctoLogin.dll\nVanillaHelpers.dll\n")
        self.app.add_dll(self.client, mod["register_dll"])
        self.assertEqual(self.dlls(), ["VanillaHelpers.dll", "mods/OctoLogin.dll",
                                       "mods/CoolMod.dll"])
        os.makedirs(os.path.join(self.client, "mods"))
        with open(os.path.join(self.client, "mods", "CoolMod.dll"), "wb") as f:
            f.write(DLL)
        self.app.uninstall_mod(mod, self.client)
        self.app.remove_dll(self.client, mod["register_dll"])
        self.assertFalse(os.path.exists(
            os.path.join(self.client, "mods", "CoolMod.dll")))
        self.assertEqual(self.dlls(), ["VanillaHelpers.dll", "mods/OctoLogin.dll"])


class TestModWithoutDll(CustomModBase):
    """A custom mod need not have a DLL: a ZIP of other files, or an MPQ."""

    FILES = ["Interface/AddOns/CoolMod/CoolMod.toc",
             "Interface/AddOns/CoolMod/CoolMod.lua", "Sound/cool.wav"]

    def add(self, files=None, asset="CoolMod-2.0.zip", dll=None):
        mid = self.app.add_custom_asset_mod(self.src, asset,
                                            files or self.FILES, dll)
        return next(m for m in self.app.MODS_REGISTRY if m["id"] == mid)

    def install(self, mod, names=("CoolMod-2.0.zip",), files=ADDON_ZIP):
        with patch_all(self.app, "secure_urlopen",
                               lambda req, **kw: Resp(zip_bytes(files))):
            return self.app.install_mod(mod, self.client, release(*names))

    def test_added_tracked_and_loaded_again(self):
        mod = self.add()
        self.assertEqual(mod["id"], "custom:github_release/someone/coolmod")
        self.assertIsNone(mod["register_dll"])
        self.assertEqual(mod["installed_files"], self.FILES)
        self.assertEqual(mod["name"], "CoolMod")
        self.assertEqual(self.cfg["custom_mods"][0]["asset"], "CoolMod-*.*.zip")
        self.app.load_custom_mods({})
        self.assertEqual(self.app.load_custom_mods(self.cfg), [mod["id"]])
        with self.assertRaises(ValueError):
            self.add()                                     # not twice
        self.app.forget_custom_mod(mod["id"])
        self.assertEqual(self.cfg["custom_mods"], [])

    def test_unpacked_into_the_game_folder_and_updated(self):
        mod = self.add()
        self.assertEqual(self.install(mod), self.FILES)
        with open(os.path.join(self.client, *self.FILES[1].split("/")), "rb") as f:
            self.assertEqual(f.read(), b"-- lua")
        # The next release has another name; the pattern finds it.
        self.assertEqual(self.install(mod, ("Notes.txt", "CoolMod-2.1.zip")),
                         self.FILES)

    def test_removed_with_its_emptied_folders(self):
        mod = self.add()
        self.cfg["mods"] = {mod["id"]: {"installed_files": self.install(mod)}}
        keep = os.path.join(self.client, "Interface", "AddOns", "Keep")
        os.makedirs(keep)
        self.app.uninstall_mod(mod, self.client)
        self.assertFalse(os.path.exists(os.path.join(
            self.client, "Interface", "AddOns", "CoolMod")))
        self.assertFalse(os.path.exists(os.path.join(self.client, "Sound",
                                                     "cool.wav")))
        self.assertTrue(os.path.isdir(keep))               # not ours: kept

    def test_a_zip_with_a_dll_registers_it(self):
        files = {"comfyatmos.dll": DLL, "comfyatmos.ini": b"[x]",
                 "Interface/AddOns/ComfyAtmosphere/C.toc": b"## Title"}
        mod = self.add(list(files), "comfyatmosphere.zip", "comfyatmos.dll")
        self.assertEqual(mod["register_dll"], "comfyatmos.dll")
        self.assertEqual(self.app.mod_dll_name(mod), "comfyatmos.dll")
        self.assertEqual(sorted(self.install(mod, ("comfyatmosphere.zip",), files)),
                         sorted(files))

    def test_other_mods_files_and_the_games_data_are_refused(self):
        with self.assertRaises(ValueError):                 # OctoLogin's
            self.add(["mods/OctoLogin.dll"], "x.zip")
        mod = self.add()
        os.makedirs(os.path.join(self.client, "Data"))
        open(os.path.join(self.client, "Data", "patch.MPQ"), "wb").close()
        with self.assertRaises(RuntimeError):
            self.install(mod, files={"Data/patch.MPQ": b"evil"})

    def test_an_mpq_goes_to_data(self):
        mod = self.add(["Data/patch-Z.mpq"], "patch-Z.mpq")
        with patch_all(self.app, "secure_urlopen",
                               lambda req, **kw: Resp(b"MPQ")):
            written = self.app.install_mod(mod, self.client,
                                           release("patch-Z.mpq"))
        self.assertEqual(written, ["Data/patch-Z.mpq"])
        self.assertTrue(os.path.exists(
            os.path.join(self.client, "Data", "patch-Z.mpq")))

    def test_dll_mods_are_as_they_were(self):
        mid = self.app.add_custom_mod(self.src, "CoolMod.dll")
        self.assertEqual(mid, "custom:coolmod.dll")
        self.assertEqual(self.cfg["custom_mods"][-1],
                         {"kind": "github_release", "owner": "someone",
                          "repo": "CoolMod", "dll": "CoolMod.dll"})


if __name__ == "__main__":
    unittest.main()
