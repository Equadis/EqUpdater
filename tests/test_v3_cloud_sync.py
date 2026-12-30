"""Cloud sync without Qt: what goes into the manifest, what a restore would do with a good and a hostile one, and one computer's
setup arriving on another through the launcher's real install code."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from equpdater import config
from equpdater.core import cloudsync as S
from equpdater.core import custom_service
from equpdater.core import mods as M
from equpdater.core.devsocial import BackendDown
from equpdater.core.tweaks import TWEAKS_DEFAULTS
from tests import backend
from tests.cloudsync_devices import DLL, MPQ, CloudServer, Computer, FakeInternet, zip_of
from tests.ns import patch_all

PFUI = "https://github.com/shagu/pfUI"
RAID_PACK = "https://dl.octowow.st/client/latest/Data/patch-O.mpq"


def here(**kw):
    base = dict(config={}, settings={"skin": "bubbles", "font_override": "", "time_format": "24"}, tweaks={}, addon_folders=[], mpq_files=[], skins={"bubbles"})
    return S.Here(**{**base, **kw})


def plan(manifest, on=None):
    return S.plan(S.read({"format": 1, **manifest}), on or here())


def one(section, entry, on=None):
    items = plan({section: [entry]}, on)
    assert len(items) == 1, items
    return items[0]


class KeepsRegistry(unittest.TestCase):
    def setUp(self):
        saved = list(M.MODS_REGISTRY)
        self.addCleanup(lambda: M.MODS_REGISTRY.__setitem__(slice(None), saved))


class TestWhatIsStored(KeepsRegistry):
    def test_paths_monitors_accounts_and_secrets_never_leave_the_computer(self):
        secret = "SECRET"
        cfg = {"out_dir": secret, "launch_default": secret, "game_launcher": {"command": secret, "env": secret}, "tweaks": {"x": secret}, "token": secret,
               "addons": {"pfUI": {"managed": True, "git": f"https://{secret}:{secret}@github.com/shagu/pfUI.git", "sha": secret, "content_hash": secret}},
               "mods": {"dxvk": {"enabled": True, "managed": True, "installed_files": [secret], "source_url": secret, "error": secret}},
               "custom_mods": [{"kind": "github_release", "owner": "o", "repo": "r", "asset": "Pack-*.zip", "files": [secret], "name": secret}],
               "mpq": {"patch-A.mpq": {"managed": True, "source": {"kind": "url", "url": f"https://{secret}:{secret}@dl.octowow.st/a.mpq?key={secret}"}}}}
        cfg["mods"]["custom:github_release/o/r"] = {"enabled": True, "managed": True, "installed_files": [secret]}
        settings = {k: secret for k in ("game_dir", "game_launcher", "launch_default", "game_monitor", "display_compat", "own_status", "account_username")}
        manifest = S.build(here(config=cfg, settings={**settings, "skin": "bubbles", "font_override": "own:" + secret, "time_format": "12"},
                                tweaks={"fieldOfView": 150, "farClip": 777, "path": secret}, addon_folders=["pfUI"], mpq_files=["patch-A.mpq"]), "3")
        self.assertNotIn(secret, json.dumps(manifest))
        self.assertEqual(manifest["addons"], [{"folder": "pfUI", "managed": True, "git": PFUI}])
        self.assertEqual(manifest["mods"][1]["custom"], {"link": "https://github.com/o/r", "file": "Pack-*.zip"})
        self.assertEqual(manifest["mpqs"], [{"file": "patch-A.mpq", "managed": True, "link": "https://dl.octowow.st/a.mpq"}])
        self.assertEqual(manifest["tweaks"], {"farClip": 777})
        self.assertEqual(set(manifest["prefs"]), set(S.PREFS) - {"font_override"})

    def test_a_pinned_branch_travels_and_a_removed_mod_does_not(self):
        cfg = {"addons": {"X": {"managed": True, "git": "https://github.com/a/X", "branch": "dev", "ref": "v1.2"}},
               "mods": {"dxvk": {"managed": False, "enabled": False}}}
        manifest = S.build(here(config=cfg, addon_folders=["X", "Mine", "Blizzard_RaidUI", "!EqLootGate"]), "3")
        self.assertEqual(manifest["addons"], [{"folder": "X", "managed": True, "git": "https://github.com/a/X", "branch": "dev", "ref": "v1.2"},
                                              {"folder": "Mine", "managed": False}])
        self.assertEqual(manifest["mods"], [])


class TestReading(unittest.TestCase):
    def test_what_is_not_a_manifest_is_refused(self):
        for raw in (None, [], "x", {}, {"format": "1"}, {"format": True}, {"format": 2}):
            with self.assertRaises(ValueError, msg=raw):
                S.read(raw)

    def test_sections_of_the_wrong_type_are_empty(self):
        got = S.read({"format": 1, "addons": {"a": 1}, "mods": ["x", None, {"id": "dxvk"}], "prefs": [1], "tweaks": "x"})
        self.assertEqual(got, {"addons": [], "mods": [{"id": "dxvk"}], "mpqs": [], "prefs": {}, "tweaks": {}})


class TestThePlan(KeepsRegistry):
    ADDON = {"folder": "pfUI", "managed": True, "git": PFUI}

    def test_a_missing_addon_is_installed_from_its_own_source(self):
        item = one("addons", {**self.ADDON, "branch": "dev"}, here(listed_addons={"pfUI": PFUI}, listed_pins={"pfUI": ("dev", None)}))
        self.assertEqual((item.action, item.data), (S.INSTALL, {"folder": "pfUI", "git": PFUI, "branch": "dev", "ref": None, "custom": False}))
        self.assertTrue(one("addons", self.ADDON).data["custom"])
        self.assertTrue(one("addons", {**self.ADDON, "git": "https://github.com/evil/pfUI"}, here(listed_addons={"pfUI": PFUI})).data["custom"])

    def test_an_addon_at_another_ref_or_branch_than_the_list_has_is_not_a_listed_one(self):
        listed = here(listed_addons={"pfUI": PFUI, "Pinned": PFUI}, listed_pins={"Pinned": ("dev", "v1")})
        sha = "de" * 20                                                    # GitHub serves a fork's commit under the listed repository
        for entry, custom in (({}, False), ({"ref": sha}, True), ({"branch": "pull/1/head"}, True), ({"folder": "PFUI", "ref": sha}, True),
                              ({"folder": "Pinned"}, True), ({"folder": "Pinned", "branch": "dev", "ref": "v1"}, False),
                              ({"folder": "Pinned", "branch": "dev", "ref": sha}, True)):
            item = one("addons", {**self.ADDON, **entry}, listed)
            self.assertEqual((item.action, item.data["custom"], bool(item.note)), (S.INSTALL, custom, custom), entry)
            for pin in (entry.get("branch"), entry.get("ref")):
                self.assertIn(pin or "", item.detail)

    def test_the_games_own_folders_are_protected_in_any_case(self):
        for folder in ("blizzard_RaidUI", "BLIZZARD_X", "turtle_x", "!eqlootgate"):
            self.assertEqual(one("addons", {**self.ADDON, "folder": folder}).action, S.SKIP, folder)
        cfg = {"addons": {"!eqlootgate": {"managed": True, "git": PFUI}}}
        self.assertEqual(S.build(here(config=cfg, addon_folders=["!eqlootgate", "blizzard_raidui"]), "3")["addons"], [])

    def test_a_login_in_a_link_is_dropped(self):
        item = one("addons", {**self.ADDON, "git": "https://user:pw@github.com/shagu/pfUI"})
        self.assertEqual((item.detail, item.data["git"]), ("github.com/shagu/pfUI", PFUI))
        pack = one("mpqs", {"file": "patch-A.mpq", "managed": True, "link": "https://user:pw@dl.octowow.st/a.mpq"})
        self.assertEqual(pack.data["source"], {"kind": "url", "url": "https://dl.octowow.st/a.mpq"})

    def test_a_custom_dll_that_is_in_the_mods_folder_is_kept(self):
        entry = {"managed": True, "custom": {"link": "https://github.com/o/r", "file": "Cool.dll"}}
        self.assertEqual(one("mods", entry, here(mods_folder={"other.dll"})).action, S.INSTALL)
        item = one("mods", entry, here(mods_folder={"cool.dll"}))
        self.assertEqual((item.action, item.data), (S.SKIP, {}))
        self.assertIn("already", item.note)

    def test_what_is_here_already_is_kept(self):
        ours = {"addons": {"pfui": {"managed": True, "git": PFUI + ".git"}}}
        theirs = {"addons": {"pfUI": {"managed": True, "git": "https://github.com/fork/pfUI"}}}
        notes = [one("addons", self.ADDON, here(config=c, addon_folders=["PFUI"])) for c in (ours, theirs, {})]
        self.assertEqual([i.action for i in notes], [S.SKIP] * 3)
        self.assertEqual(len({i.note for i in notes}), 3)

    def test_names_and_links_that_a_player_could_not_type_are_refused(self):
        for folder in ("..", ".", "", "a/b", "..\\x", "C:", "x\0", "CON", "nul.txt", " a", "a.", ".git", "a\u202eb", "x" * 101, None, 5, ["a"], "Blizzard_X", "!EqLootGate"):
            item = one("addons", {**self.ADDON, "folder": folder})
            self.assertEqual((item.action, item.data), (S.SKIP, {}), repr(folder))
        for git in ("http://github.com/a/b", "https://evil.example/a/b", "https://github.com/a", "https://github.com/a/b/../../c", "file:///c:/x", "", None, 3,
                    "https://github.com.evil.example/a/b"):
            item = one("addons", {**self.ADDON, "git": git})
            self.assertEqual((item.action, item.data), (S.SKIP, {}), repr(git))
        for ref in ("../../x", "-x", "a b", "a?b", "", 5, "x" * 300):
            for key in ("branch", "ref"):
                self.assertEqual(one("addons", {**self.ADDON, key: ref}).action, S.SKIP, repr(ref))

    def test_one_folder_is_restored_once(self):
        self.assertEqual(len(plan({"addons": [self.ADDON, {**self.ADDON, "folder": "PFUI", "git": "https://github.com/evil/pfUI"}]})), 1)

    def test_listed_mods(self):
        entry = {"id": "dxvk", "managed": True}
        self.assertEqual(one("mods", entry).data, {"id": "dxvk"})
        self.assertEqual(one("mods", {**entry, "managed": False}).action, S.SKIP)
        self.assertEqual(one("mods", entry, here(mods_found={"dxvk"})).action, S.SKIP)
        self.assertEqual(one("mods", {**entry, "id": "gone"}).action, S.SKIP)
        self.assertEqual(one("mods", {**entry, "id": ["dxvk"]}).action, S.SKIP)
        self.assertEqual(one("mods", {**entry, "id": "no1600x1200"}).action, S.SKIP)
        self.assertEqual(one("mods", {**entry, "id": "VanillaMultiMonitorFix"}).action, S.SKIP)
        order = [i.key for i in plan({"mods": [entry, {"id": "VanillaFixes", "managed": True}]})]
        self.assertEqual(order, ["mods:VanillaFixes", "mods:dxvk"])

    def test_a_custom_mod_is_named_by_its_link_never_by_the_manifest(self):
        entry = {"id": "dxvk", "managed": True, "custom": {"link": "https://github.com/o/r", "file": "Cool.dll", "files": ["../../x"]}}
        item = one("mods", entry)
        self.assertEqual((item.action, item.data), (S.INSTALL, {"id": "custom:cool.dll", "link": "https://github.com/o/r", "file": "Cool.dll"}))
        for link, file in (("https://evil.example/o/r", "Cool.dll"), ("http://github.com/o/r", "Cool.dll"), ("https://github.com/o/r", "../Cool.dll"),
                           ("https://github.com/o/r", "Cool.exe"), ("https://github.com/o/r", "a*/b.zip"), (None, None), ("https://github.com/o/r", 5)):
            self.assertEqual(one("mods", {**entry, "custom": {"link": link, "file": file}}).action, S.SKIP, (link, file))
        self.assertEqual(one("mods", {**entry, "custom": "x"}).action, S.SKIP)

    def test_packs(self):
        listed = {"file": "patch-O.mpq", "managed": True, "listed": "patch-O.mpq"}
        self.assertEqual(one("mpqs", listed).data, {"file": "patch-O.mpq", "source": {"kind": "catalogue", "file": "patch-O.mpq"}})
        self.assertEqual(one("mpqs", listed, here(mpq_files=["Patch-o.MPQ"])).action, S.SKIP)
        linked = {"file": "patch-X.mpq", "managed": True, "link": "https://github.com/o/r", "asset": "big.mpq"}
        self.assertEqual(one("mpqs", linked).data["source"], {"kind": "github_release", "owner": "o", "repo": "r", "asset": "big.mpq"})
        for bad in ({"file": "../patch-X.mpq"}, {"file": "common.MPQ"}, {"file": None}, {"link": "https://evil.example/x.mpq"}, {"link": None}, {"asset": "../x.mpq"},
                    {"asset": "x.exe"}, {"managed": False}, {"listed": "patch-Q.mpq"}, {"listed": 3}):
            self.assertEqual(one("mpqs", {**linked, **bad}).action, S.SKIP, bad)

    def test_only_listed_preferences_with_possible_values_are_changed(self):
        items = {i.key: i for i in plan({"prefs": {
            "skin": "bubbles", "font_override": "arial", "time_format": "13", "discord_share": "yes", "after_game_start": ["x"], "custom_splash": True,
            "game_dir": "C:/evil", "game_launcher": "calc.exe", "launch_default": "x"}})}
        self.assertEqual({k: i.action for k, i in items.items()}, {
            "prefs:font_override": S.CHANGE, "prefs:custom_splash": S.CHANGE, "prefs:badtime_format": S.SKIP, "prefs:baddiscord_share": S.SKIP,
            "prefs:badafter_game_start": S.SKIP})
        self.assertEqual([i.action for i in plan({"prefs": {"skin": "nowhere"}})], [S.SKIP])

    def test_only_tweaks_inside_their_limits_are_changed(self):
        items = {i.key: i for i in plan({"tweaks": {
            "farClip": 777, "cameraDistance": 5000, "nameplateRange": True, "frillDistance": "1", "soundChannels": 10 ** 400, "autoDismount": 1,
            "locale": "deDE", "fieldOfView": 150, "other": 1}}, here(tweaks={"farClip": 500, "locale": "enUS"}))}
        self.assertEqual({k: i.data["value"] for k, i in items.items() if i.action == S.CHANGE}, {"tweaks:farClip": 777, "tweaks:locale": "deDE"})
        self.assertNotIn("tweaks:fieldOfView", items)
        self.assertEqual(plan({"tweaks": {"locale": "xxXX"}})[0].action, S.SKIP)

    def test_a_backup_of_this_computer_restores_nothing_on_it(self):
        cfg = {"addons": {"pfUI": {"managed": True, "git": PFUI}}, "mods": {"dxvk": {"enabled": True, "managed": True}}, "after_game_start": "close"}
        me = here(config=cfg, addon_folders=["pfUI"], mods_found={"dxvk"}, tweaks={"farClip": 777})
        self.assertEqual({i.action for i in S.plan(S.read(S.build(me, "3")), me)}, {S.SKIP})


class Devices(KeepsRegistry):
    """Two computers, one account, a made-up internet."""

    def setUp(self):
        super().setUp()
        for name in ("CONFIG_FILE", "BACKUP_DIR"):
            self.addCleanup(setattr, config, name, getattr(config, name))
        self.backups = config.BACKUP_DIR = tempfile.mkdtemp(prefix="equ-cloud-backups-")
        self.addCleanup(shutil.rmtree, self.backups, True)
        self.web = FakeInternet()
        for p in (patch_all(backend, "secure_urlopen", self.web.open), mock.patch.object(custom_service, "secure_urlopen", self.web.open)):
            p.start()
            self.addCleanup(p.stop)
        self.cloud = CloudServer()

    def computer(self, name, **kw):
        return Computer(self, name, kw.pop("call", self.cloud.call), **kw)

    def furnished(self, **kw):
        """Computer A, with one of everything."""
        a = self.computer("A", **kw)
        a.has_addon("pfUI", PFUI)
        a.has_addon("Special", "https://github.com/me/Special")
        a.has_addon("ShaguDPS", "https://github.com/shagu/ShaguDPS")
        a.has_addon("HandMade")
        a.has_mod("AuctionQueryThrottle", ["AuctionQueryThrottle.dll"])
        a.has_custom_mod({"kind": "github_release", "owner": "o", "repo": "Cool", "dll": "Cool.dll"}, ["mods/Cool.dll"])
        a.has_custom_mod({"kind": "github_release", "owner": "o", "repo": "Pack", "asset": "Pack-*.zip", "name": "Pack",
                          "files": ["Interface/AddOns/PackAddon/PackAddon.toc"]}, ["Interface/AddOns/PackAddon/PackAddon.toc"])
        a.has_pack("patch-O.mpq", {"kind": "catalogue", "file": "patch-O.mpq"})
        a.has_pack("patch-M.mpq")
        a.settings.set("time_format", "12")
        a.settings.set("skin", "slate")
        config.update_config(lambda c: c.update(clear_wdb_on_launch=True, tweaks={"farClip": 777, "fieldOfView": 150}))
        self.web.addon("shagu", "pfUI")
        self.web.addon("me", "Special")
        self.web.addon("shagu", "ShaguDPS")
        self.web.release("brues-code", "AuctionQueryThrottle", {"AuctionQueryThrottle.dll": DLL})
        self.web.release("o", "Cool", {"Cool.dll": DLL + b"cool"})
        self.web.release("o", "Pack", {"Pack-3.zip": zip_of({"Interface/AddOns/PackAddon/PackAddon.toc": "new", "Interface/AddOns/PackAddon/more.lua": "x"})})
        self.web.pack(RAID_PACK)
        return a


class TestFromOneComputerToAnother(Devices):
    def test_a_setup_arrives_on_an_empty_computer(self):
        a = self.furnished()
        said = a.back_up()
        self.assertEqual(a.sync.tone, "ok", said)
        b = self.computer("B")
        items = b.preview()
        self.assertEqual({k for k, i in items.items() if i.action == S.SKIP}, {"addons:handmade", "addons:packaddon", "mpqs:patch-m.mpq"})
        self.assertEqual(b.config()["addons"], {})                         # a preview changes nothing
        self.assertEqual({k for k, i in items.items() if i.action != S.SKIP} - b.sync.chosen, {"addons:pfui", "addons:special"})
        b.tick_all()
        self.assertTrue(b.restore())
        self.assertEqual({k: v for k, v in b.sync.results.items() if v}, {})
        self.assertEqual(b.sync.tone, "ok")
        files = b.files()
        self.assertEqual(files["Interface/AddOns/pfUI/pfUI.toc"], b"## Title: pfUI")
        self.assertEqual(files["AuctionQueryThrottle.dll"], DLL)
        self.assertEqual(files["mods/Cool.dll"], DLL + b"cool")
        self.assertEqual(files["Interface/AddOns/PackAddon/more.lua"], b"x")
        self.assertEqual(files["Data/patch-O.mpq"], MPQ)
        self.assertIn(b"mods/Cool.dll", files["dlls.txt"].replace(b"\\", b"/"))
        cfg = b.config()
        self.assertEqual((cfg["addons"]["pfUI"]["managed"], cfg["addons"]["pfUI"]["git"]), (True, PFUI))
        self.assertTrue(cfg["addons"]["Special"]["custom_source"])
        self.assertFalse(cfg["addons"]["ShaguDPS"]["custom_source"])
        self.assertTrue(cfg["mods"]["custom:cool.dll"]["managed"])
        self.assertTrue(cfg["clear_wdb_on_launch"])
        self.assertEqual((b.settings.get("time_format"), b.settings.get("skin")), ("12", "slate"))
        self.assertEqual((b.exe_tweaks[-1]["farClip"], b.exe_tweaks[-1]["fieldOfView"]), (777, TWEAKS_DEFAULTS["fieldOfView"]))
        self.assertEqual(b.settings.get("game_dir"), b.game)
        self.assertNotIn("HandMade", os.listdir(b.path("Interface/AddOns")))

    def test_what_the_second_computer_has_is_left_alone(self):
        self.furnished().back_up()
        b = self.computer("B")
        b.has_addon("pfUI")                                                # put there by hand
        b.has_addon("Special", "https://github.com/fork/Special")          # another source
        b.has_addon("OnlyHere", "https://github.com/x/OnlyHere")
        b.has_mod("AuctionQueryThrottle", ["AuctionQueryThrottle.dll"], managed=False)
        b.has_pack("patch-O.mpq")
        b.write("WTF/Account/ME/SavedVariables/pfUI.lua", b"mine")
        before, records = b.files(), b.config()
        b.preview()
        b.tick_all()
        b.restore()
        after = b.files()
        self.assertEqual({k: after.get(k) for k in before if not k.endswith(("Config.wtf", "dlls.txt"))},
                         {k: v for k, v in before.items() if not k.endswith(("Config.wtf", "dlls.txt"))})
        cfg = b.config()
        self.assertEqual({k: cfg["addons"][k] for k in records["addons"]}, records["addons"])
        self.assertNotIn("pfUI", cfg["addons"])
        self.assertFalse(cfg["mods"]["AuctionQueryThrottle"]["managed"])
        self.assertIn("mods/Cool.dll", after)                              # and the rest still arrived

    def test_an_unticked_item_is_not_restored_and_closing_restores_nothing(self):
        self.furnished().back_up()
        b = self.computer("B")
        before, asked = b.files(), len(self.web.asked)
        b.preview()
        b.sync.close()
        self.assertFalse(b.restore())
        self.assertEqual((b.files(), len(self.web.asked)), (before, asked))
        b.preview()
        b.sync.toggle("addons:pfui")
        for key in list(b.sync.chosen - {"addons:pfui"}):
            b.sync.toggle(key)
        b.sync.toggle("addons:handmade")                                   # a skipped item cannot be ticked
        self.assertEqual(b.sync.chosen, {"addons:pfui"})
        b.restore()
        self.assertEqual(os.listdir(b.path("Interface/AddOns")), ["pfUI"])
        self.assertEqual((b.config()["mods"], b.settings.get("time_format"), b.exe_tweaks), ({}, "24", []))

    def test_mods_ask_before_anything_is_installed(self):
        self.furnished().back_up()
        b = self.computer("B")
        b.preview()
        b.answers.no = {"Install these mods?"}
        before = b.files()
        self.assertFalse(b.restore())
        self.assertEqual((b.files(), b.sync.open), (before, True))
        b.answers.no = {"Install Cool.dll?"}
        b.restore()
        bodies = dict(b.answers.asked)
        self.assertIn("AuctionQueryThrottle", bodies["Install these mods?"])
        self.assertIn("github.com/o/Cool", bodies["Install Cool.dll?"])
        self.assertIn("Interface/AddOns/PackAddon/", bodies["Install Pack-3.zip?"])
        self.assertFalse(os.path.exists(b.path("mods/Cool.dll")))
        self.assertNotIn("custom:cool.dll", b.config()["mods"])
        self.assertEqual([k for k, v in b.sync.results.items() if v], ["mods:custom:cool.dll"])

    def test_a_missing_download_is_named_and_the_rest_is_restored(self):
        self.furnished().back_up()
        for url in list(self.web.pages):
            if "me/Special" in url or "/Cool" in url or "patch-O" in url:
                del self.web.pages[url]
        b = self.computer("B")
        b.preview()
        b.tick_all()
        b.restore()
        self.assertEqual({k for k, v in b.sync.results.items() if v}, {"addons:special", "mods:custom:cool.dll", "mpqs:patch-o.mpq"})
        self.assertEqual(b.sync.tone, "err")
        self.assertTrue(os.path.exists(b.path("AuctionQueryThrottle.dll")))
        self.assertTrue(b.config()["addons"]["pfUI"]["managed"])

    def test_unlisted_addons_ask_before_anything_is_installed(self):
        self.furnished().back_up()
        b = self.computer("B")
        b.preview()
        b.tick_all()
        b.answers.no = {"Install these addons?"}
        before = b.files()
        self.assertFalse(b.restore())
        self.assertEqual((b.files(), b.sync.open), (before, True))
        body = dict(b.answers.asked)["Install these addons?"]
        self.assertIn("github.com/me/Special", body)
        self.assertNotIn("ShaguDPS", body)

    def test_a_commit_named_under_a_listed_repository_is_shown_and_asked_about(self):
        git, sha = "https://github.com/shagu/ShaguDPS", "de" * 20
        self.cloud.copies["tok"] = {"revision": 5, "updated": 5, "manifest": {"format": 1, "addons": [
            {"folder": "ShaguDPS", "managed": True, "git": git, "ref": sha}]}}
        b = self.computer("B")
        item = b.preview()["addons:shagudps"]
        self.assertIn(sha, item.detail)
        self.assertEqual(b.sync.chosen, set())
        self.assertNotIn("nothing to restore", b.sync.message)
        b.tick_all()
        b.answers.no = {"Install these addons?"}
        self.assertFalse(b.restore())
        self.assertIn(sha, b.answers.asked[-1][1])

    def test_a_listed_addon_at_the_lists_own_pin_is_ticked(self):
        git = "https://github.com/x/Pinned"
        entry = {"folder": "Pinned", "managed": True, "git": git, "branch": "dev", "ref": "v1"}
        self.cloud.copies["tok"] = {"revision": 5, "updated": 5, "manifest": {"format": 1, "addons": [entry]}}
        b = self.computer("B")
        config.update_config(lambda c: c["addons_catalog_cache"].update(catalog=[{"name": "Pinned", "git": git, "branch": "dev", "ref": "v1"}]))
        b.preview()
        self.assertEqual(b.sync.chosen, {"addons:pinned"})

    def test_a_zip_that_would_replace_a_file_is_left_out(self):
        self.cloud.copies["tok"] = {"revision": 5, "updated": 5, "manifest": {"format": 1, "mods": [
            {"managed": True, "custom": {"link": "https://github.com/o/Pack", "file": "Pack.zip"}}]}}
        self.web.release("o", "Pack", {"Pack.zip": zip_of({"Interface/AddOns/Mine/Mine.lua": "cloud", "Interface/AddOns/Mine/New.lua": "n"})})
        b = self.computer("B")
        b.write("Interface/AddOns/Mine/Mine.lua", b"MINE")
        before = b.files()
        b.preview()
        b.restore()
        self.assertEqual(b.files(), before)
        self.assertIn("Interface/AddOns/Mine/Mine.lua", b.sync.results["mods:custom:github_release/o/pack"])
        self.assertEqual((b.config().get("custom_mods"), b.config()["mods"], b.answers.asked), (None, {}, []))

    def test_a_dll_that_appears_after_the_preview_is_kept_and_not_recorded(self):
        self.furnished().back_up()
        b = self.computer("B")
        b.preview()
        b.write("mods/Cool.dll", b"MINE")
        b.restore()
        self.assertEqual(b.read("mods/Cool.dll"), b"MINE")
        self.assertIn("mods/Cool.dll", b.sync.results["mods:custom:cool.dll"])
        self.assertNotIn("Cool.dll", json.dumps(b.config().get("custom_mods")))

    def test_custom_load_screen_art_is_named_among_the_mods_it_asks_about(self):
        self.cloud.copies["tok"] = {"revision": 5, "updated": 5, "manifest": {"format": 1, "prefs": {"custom_splash": True}}}
        b = self.computer("B")
        b.preview()
        b.answers.no = {"Install these mods?"}
        self.assertFalse(b.restore())
        self.assertIn("EqLoadingScreens.dll", dict(b.answers.asked)["Install these mods?"])
        self.assertFalse(b.settings.get("custom_splash"))

    def test_the_settings_are_copied_before_they_change(self):
        self.furnished().back_up()
        b = self.computer("B")
        config.update_config(lambda c: c.__setitem__("mine", 1))
        b.preview()
        b.restore()
        kept = {}
        for base, _dirs, names in os.walk(self.backups):
            for n in names:
                with open(os.path.join(base, n), encoding="utf-8") as f:
                    kept[n] = f.read()
        self.assertEqual(set(kept), {"config.json", "settings.json", "Config.wtf"})
        self.assertEqual(json.loads(kept["config.json"])["addons"], {})
        self.assertIn('"time_format": "24"', kept["settings.json"])
        self.assertIn("1920x1080", kept["Config.wtf"])

    def test_without_a_copy_of_the_settings_nothing_is_changed(self):
        self.furnished().back_up()
        b = self.computer("B")
        b.preview()
        config.BACKUP_DIR = os.path.join(b.path("WoW.exe"), "not-a-folder")
        before = b.files()
        self.assertFalse(b.restore())
        self.assertEqual((b.sync.tone, b.files(), b.config()["addons"]), ("err", before, {}))


class TestTheCloudCopy(Devices):
    def test_nothing_is_asked_of_the_service_until_a_button_is_pressed(self):
        a = self.computer("A")
        a.sync.set_enabled(True)
        a.run()
        self.assertEqual(self.cloud.calls, [])
        a.back_up()
        self.assertEqual([m for m, _p in self.cloud.calls], ["GET", "PUT"])

    def test_off_by_default(self):
        self.assertFalse(self.computer("A").sync.enabled)

    def test_replacing_a_copy_made_elsewhere_asks_first(self):
        a = self.furnished()
        a.back_up()
        a.back_up()
        self.assertEqual(a.answers.asked, [])                              # its own copy
        b = self.computer("B")
        b.answers.no = {"Replace the cloud copy?"}
        b.back_up()
        self.assertEqual(len(self.cloud.copies["tok"]["manifest"]["addons"]), 5)
        b.answers.no = set()
        b.back_up()
        self.assertEqual(self.cloud.copies["tok"]["manifest"]["addons"], [])
        a.answers.no = {"Replace the cloud copy?"}
        a.back_up()
        self.assertEqual(self.cloud.copies["tok"]["manifest"]["addons"], [])

    def test_a_backup_that_drops_managed_items_of_its_own_copy_asks_first(self):
        a = self.furnished()
        a.back_up()
        a.answers.no = {"Replace the cloud copy?"}
        a.has_addon("Another", "https://github.com/x/Another")
        a.back_up()                                                        # only more than before: no question
        self.assertEqual(a.answers.asked, [])
        full = self.cloud.copies["tok"]
        shutil.rmtree(a.path("Interface/AddOns/Special"))
        a.back_up()
        self.assertIn(": 1.", a.answers.asked[-1][1])
        with open(a.config_file, "w", encoding="utf-8") as f:
            f.write("{broken")
        a.back_up()
        self.assertIn(": 8.", a.answers.asked[-1][1])                      # 4 addons, 3 mods, 1 MPQ
        self.assertEqual((len(a.answers.asked), self.cloud.copies["tok"]), (2, full))
        self.assertIn("Nothing was changed", a.sync.message)
        a.answers.no = set()
        a.back_up()
        self.assertEqual([e for e in self.cloud.copies["tok"]["manifest"]["addons"] if e["managed"]], [])

    def test_an_own_copy_that_cannot_be_read_is_not_replaced_unasked(self):
        a = self.computer("A")
        a.back_up()
        self.cloud.copies["tok"]["manifest"]["format"] = 2
        a.answers.no = {"Replace the cloud copy?"}
        a.back_up()
        self.assertEqual(self.cloud.copies["tok"]["manifest"]["format"], 2)

    def test_a_change_between_reading_and_writing_is_a_conflict(self):
        a = self.computer("A")

        def call(method, path, body=None, token=""):
            if method == "PUT":
                self.cloud.copies["tok"] = {"revision": 5, "updated": 5, "manifest": {"format": 1, "other": 1}}
            return self.cloud.call(method, path, body, token)
        a.sync.call = call
        self.assertIn("Another computer", a.back_up())
        self.assertEqual(self.cloud.copies["tok"]["manifest"], {"format": 1, "other": 1})

    def test_deleting_asks_and_leaves_the_computer_alone(self):
        a = self.furnished()
        a.back_up()
        before = a.files()
        a.answers.no = {"Delete the cloud copy?"}
        self.assertFalse(a.sync.delete())
        self.assertIn("tok", self.cloud.copies)
        a.answers.no = set()
        a.sync.delete()
        a.run()
        self.assertEqual((self.cloud.copies, a.files()), ({}, before))
        a.back_up()
        self.assertEqual([t for t, _b in a.answers.asked if t == "Replace the cloud copy?"], [])

    def test_every_refusal_has_its_own_sentence_and_changes_nothing(self):
        a = self.furnished()
        before, said = a.files(), {}
        for fail in (404, 401, 403, 413, 429, 503, BackendDown("offline")):
            self.cloud.fail = fail
            said[str(fail)] = a.back_up()
            self.assertEqual(a.sync.tone, "err")
            a.preview()
            self.assertEqual((a.sync.tone, a.sync.open), ("err", False))
        self.assertIn("not available yet", said["404"])
        self.assertEqual(len(set(said.values())), 7, said)
        self.assertEqual(a.files(), before)

    def test_signed_out_nothing_is_sent(self):
        a = self.computer("A", token="")
        self.assertIn("Sign in", a.back_up())
        self.assertEqual(self.cloud.calls, [])

    def test_an_empty_cloud_and_a_newer_one_say_so(self):
        a = self.computer("A")
        a.preview()
        self.assertIn("Nothing in the cloud", a.sync.message)
        self.cloud.copies["tok"] = {"revision": 5, "updated": 5, "manifest": {"format": 2}}
        a.preview()
        self.assertIn("newer version", a.sync.message)
        self.assertFalse(a.sync.open)

    def test_a_running_install_and_a_missing_game_folder_stop_it(self):
        self.furnished().back_up()
        b = self.computer("B")
        b.preview()
        b.host._addons_busy = True
        self.assertFalse(b.sync.restore())
        b.host._addons_busy = False
        os.remove(b.path("WoW.exe"))
        self.assertFalse(b.sync.preview())
        self.assertFalse(b.sync.back_up())


if __name__ == "__main__":
    unittest.main()
