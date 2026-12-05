"""Mod installation errors: what the message says must be what happened. Real files, a real loaded DLL on Windows, a real
Defender log parser; nothing here changes Defender, runs a UAC prompt or needs the network."""

import copy
import errno
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

from equpdater import config
from equpdater.core import defender, fileops, mods
from equpdater.core.errors import describe_install_error

WIN = sys.platform == "win32"


def ev(old="", new=""):
    return "Microsoft Defender Antivirus Configuration has changed. Old value: %s New value: %s" % (old, new)


KEY = "HKLM\\SOFTWARE\\Microsoft\\Windows Defender\\Exclusions\\Paths\\%s = 0x0"


class TestDefenderLog(unittest.TestCase):
    """Whether a folder is excluded, from Defender's own configuration events: no administrator rights needed."""

    def test_added_removed_never_and_parent_folders(self):
        added = ev(new=KEY % r"D:\Octowow")
        self.assertEqual(defender.parse_events([added], r"D:\Octowow"), defender.PRESENT)
        self.assertEqual(defender.parse_events([added], r"d:\octowow\Data\Mods"), defender.PRESENT)      # a parent covers it
        self.assertEqual(defender.parse_events([added], r"D:\Other"), defender.NEVER)
        removed = ev(old=KEY % r"D:\Octowow")
        self.assertEqual(defender.parse_events([removed, added], r"D:\Octowow"), defender.REMOVED)       # newest first: removed last
        self.assertEqual(defender.parse_events([added, removed], r"D:\Octowow"), defender.PRESENT)
        self.assertEqual(defender.parse_events([], r"D:\Octowow"), defender.NEVER)
        self.assertEqual(defender.parse_events([ev(new="HKLM\\...\\Diagnostics\\Whatever = 1")], r"D:\Octowow"), defender.NEVER)

    def test_state_is_unknown_when_the_log_cannot_be_read_and_never_guessed(self):
        self.assertEqual(defender.state(r"D:\x", events=lambda: None) if WIN else defender.UNKNOWN, defender.UNKNOWN)

    @unittest.skipUnless(WIN, "reads this PC's Defender log")
    def test_the_real_log_is_readable_without_administrator_rights(self):
        self.assertIsNotNone(defender._events(), "Defender's configuration log could not be read by a standard user")


class TestApplyAndVerify(unittest.TestCase):
    """The exclusion counts as applied only when the elevated script read it back from Defender."""

    def run_with(self, payload, code=0, verify=None, started=False):
        def run(file, params, wait_s):
            out = params.split('"')[-2]                                   # the third quoted argument is the result file
            self.seen_dir = os.path.dirname(out)
            if started:
                open(out + ".started", "w").close()
            if payload is not None:
                with open(out, "w", encoding="utf-8") as f:
                    f.write(json.dumps(payload) if not isinstance(payload, str) else payload)
            return code
        with mock.patch.object(defender.platforms, "WINDOWS", True):
            return defender.apply([r"D:\Game"], run=run, verify=verify or (lambda p: defender.UNKNOWN), settle_s=0)

    def test_success_needs_the_read_back(self):
        r = self.run_with({"ok": True, "present": [r"D:\Game"], "error": ""})
        self.assertEqual((r["ok"], r["cancelled"], r["error"]), (True, False, ""))

    def test_a_command_that_ran_but_changed_nothing_is_a_failure_with_its_reason(self):
        r = self.run_with({"ok": False, "present": [], "error": "Operation not permitted: Tamper Protection"})
        self.assertFalse(r["ok"])
        self.assertIn("Tamper Protection", r["error"])

    def test_a_declined_prompt_is_cancelled_not_failed(self):
        with mock.patch.object(defender.platforms, "WINDOWS", True):
            r = defender.apply([r"D:\Game"], run=lambda f, p, w: None)
        self.assertEqual((r["ok"], r["cancelled"]), (False, True))

    def test_a_script_that_never_reported_back_is_not_success(self):
        r = self.run_with(None, code=0)
        self.assertFalse(r["ok"])
        self.assertTrue(r["unconfirmed"])                                 # not "failed": we do not know
        self.assertIn("did not run", r["error"])                          # no start marker: the command never began
        r = self.run_with(None, code=0, started=True)
        self.assertIn("did not report back", r["error"])                  # it began, then left no answer
        self.assertIn("exit code 0", r["detail"])
        self.assertFalse(self.run_with("not json at all")["ok"])

    def test_an_unreadable_answer_is_settled_by_defenders_own_log(self):
        confirmed = self.run_with(None, code=0, started=True, verify=lambda p: defender.PRESENT)
        self.assertEqual((confirmed["ok"], confirmed["unconfirmed"]), (True, False))
        self.assertIn("event log says: present", confirmed["detail"])
        for seen in (defender.NEVER, defender.REMOVED, defender.UNKNOWN):
            r = self.run_with(None, code=0, started=True, verify=lambda p, s=seen: s)
            self.assertEqual((r["ok"], r["unconfirmed"]), (False, True), seen)

    def test_a_nonzero_exit_without_an_answer_is_still_only_unconfirmed_never_success(self):
        r = self.run_with(None, code=5, started=True)
        self.assertEqual((r["ok"], r["unconfirmed"]), (False, True))

    def test_the_answer_folder_is_a_plain_per_user_folder_and_is_removed(self):
        self.run_with({"ok": True, "present": [r"D:\Game"], "error": ""})
        self.assertFalse(os.path.exists(self.seen_dir))
        self.assertNotIn("equ-av-", self.seen_dir)                        # not tempfile.mkdtemp's restricted access list
        self.assertIn(os.path.join("EqUpdater", "av"), self.seen_dir)

    def test_a_script_answer_without_a_reason_still_gets_one(self):
        r = self.run_with({"ok": False, "present": [], "error": ""})
        self.assertTrue(r["error"])

    def test_the_script_adds_reads_back_and_excludes_only_what_it_was_given(self):
        self.assertIn("Add-MpPreference -ExclusionPath $p", defender.SCRIPT)
        self.assertIn("Get-MpPreference).ExclusionPath", defender.SCRIPT)
        self.assertNotIn("DisableRealtimeMonitoring", defender.SCRIPT)             # never switches protection off
        self.assertNotIn("ExclusionProcess", defender.SCRIPT)
        self.assertNotIn("ExclusionExtension", defender.SCRIPT)

    def test_no_real_defender_is_touched_by_the_test_suite(self):
        called = []
        with mock.patch.object(defender.platforms, "WINDOWS", False):
            r = defender.apply([r"D:\Game"], run=lambda *a: called.append(a))
        self.assertEqual(called, [])
        self.assertFalse(r["ok"])


class TestPathsAreCovered(unittest.TestCase):
    def test_every_place_a_mod_install_writes_is_inside_the_game_folder_the_exclusion_covers(self):
        game = tempfile.mkdtemp(prefix="equ-game-")
        self.addCleanup(shutil.rmtree, game, True)
        written = [mods.staging_dir(game), mods._scratch_zip("dxvk", game)]
        stash = mods._stash_mod_files(game, []) if False else None
        for p in written:
            self.assertTrue(defender._covers(game, p), p)
        self.assertEqual(os.path.basename(mods.staging_dir(game)), mods.STAGING_NAME)
        mods.clean_staging(game)
        self.assertFalse(os.path.exists(os.path.join(game, mods.STAGING_NAME)))               # tidy: gone when empty

    def test_the_exclusion_asked_for_is_the_game_folder_and_nothing_broader(self):
        from equpdater.core.av_ops import AntivirusOps
        asked = []

        class H(AntivirusOps):
            _defender_sync = True
            _defender_apply = staticmethod(lambda paths: asked.append(paths) or {"ok": True})

            def __init__(self):
                self._game_path = mock.Mock(get=lambda: r"D:\Games\OctoWoW")

            def _log_line(self, *a):
                pass
        H()._allow_through_antivirus()
        self.assertEqual(asked, [[os.path.normpath(r"D:\Games\OctoWoW")]])


class TestClassification(unittest.TestCase):
    """Confirmed antivirus blocks versus everything else."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-cls-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def err(self, code, win=None):
        e = OSError(code, "x")
        if win:
            e.winerror = win
        return e

    def test_a_vanished_file_is_antivirus_only_with_defender_evidence(self):
        path = os.path.join(self.dir, "d3d9.dll.equpdater-new")
        gone = FileNotFoundError(errno.ENOENT, "gone")
        with mock.patch.object(fileops, "defender_evidence", lambda p: True):
            self.assertEqual(fileops.classify(gone, path), fileops.ANTIVIRUS)
        for none_found in (False, None):
            with mock.patch.object(fileops, "defender_evidence", lambda p, v=none_found: v):
                self.assertEqual(fileops.classify(gone, path), fileops.VANISHED)
        text = fileops.describe_cause(fileops.VANISHED, path)
        self.assertNotIn("Defender recorded", text)
        self.assertIn("not known", text)

    def test_generic_errors_are_never_called_antivirus(self):
        path = os.path.join(self.dir, "d3d9.dll")
        for e in (self.err(errno.EACCES, 5), self.err(errno.EINVAL), self.err(errno.EACCES), self.err(errno.ENOENT, 2),
                  self.err(errno.EROFS), self.err(errno.EIO), self.err(0, 87)):
            with mock.patch.object(fileops, "defender_evidence", lambda p: False):
                text = fileops.describe(e, path)
            self.assertNotIn("antivirus", text.lower(), repr(e))
            self.assertNotIn("Defender", text, repr(e))

    @unittest.skipUnless(WIN, "needs Windows to load a DLL")
    def test_a_dll_the_game_has_loaded_is_reported_as_in_use_not_as_antivirus_or_permissions(self):
        import ctypes
        dll = os.path.join(self.dir, "d3d9.dll")
        shutil.copy(os.path.join(os.environ["WINDIR"], "System32", "d3d9.dll"), dll)
        keep = ctypes.WinDLL(dll)                                              # what WoW.exe does at start-up
        self.assertEqual(fileops.in_use_error(dll), 32)
        live = sys.modules["equpdater.core.mods"]
        with self.assertRaises(OSError) as ctx:
            live._write_whole(dll, b"new bytes")                               # the last step of every single-file mod install
        self.assertEqual(ctx.exception.cause, "locked")
        text = describe_install_error(ctx.exception)
        self.assertIn("in use", text)
        self.assertNotIn("antivirus", text.lower())
        self.assertIn("d3d9.dll", text)
        d = sys.modules["equpdater.core.fileops"].RECENT_FAILURES[-1]
        self.assertEqual((d["cause"], d["winerror"], d["in_use_probe"]), ("locked", 5, 32))   # the numbers behind the sentence
        del keep

    @unittest.skipUnless(WIN, "needs Windows")
    def test_a_read_only_file_is_not_reported_as_in_use(self):
        p = os.path.join(self.dir, "a.dll")
        open(p, "wb").write(b"x")
        os.chmod(p, 0o444)
        self.assertEqual(fileops.in_use_error(p), 5)
        self.assertEqual(fileops.classify(self.err(errno.EACCES, 5), p), fileops.READ_ONLY)

    def test_a_cut_short_download_and_a_bad_archive_say_so_without_blaming_antivirus(self):
        with self.assertRaises(zipfile.BadZipFile) as ctx:
            mods._install_mod_zip({"id": "x", "name": "X", "source": {"extract_all": True}}, b"PK\x03\x04 not a zip", self.dir)
        text = describe_install_error(ctx.exception)
        self.assertIn("damaged", text)
        self.assertNotIn("antivirus", text.lower())

    def test_failed_downloads_report_the_network_cause(self):
        import urllib.error
        for e, want in ((urllib.error.URLError("[Errno 11001] getaddrinfo failed"), "network error"),
                        (urllib.error.HTTPError("https://x/y", 404, "nf", {}, None), "not found")):
            text = describe_install_error(e)
            self.assertIn(want, text)
            self.assertNotIn("antivirus", text.lower())

    def test_an_unknown_failure_is_unknown_not_antivirus(self):
        self.assertEqual(describe_install_error(RuntimeError("something odd")), "something odd")

    def test_the_old_blanket_rule_is_gone_everywhere(self):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater")
        for rel in ("core/errors.py", "core/addons.py"):
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                src = f.read()
            self.assertNotIn("(2, 13, 22)", src, rel)
            self.assertNotIn("possibly blocked by antivirus", src, rel)


class TestDiagnostics(unittest.TestCase):
    def test_a_failure_leaves_numbers_in_the_log_and_the_support_report(self):
        live = sys.modules["equpdater.core.fileops"]            # another test module may have reloaded it: use the one in use
        live.RECENT_FAILURES.clear()
        e = live.FileOpError(live.LOCKED, os.path.join("C:/Users/Someone/Game", "d3d9.dll"), PermissionError(errno.EACCES, "denied"))
        e.probes = {"in_use_probe": 32}
        live.remember(e)
        self.assertEqual(len(live.RECENT_FAILURES), 1)
        d = live.RECENT_FAILURES[0]
        self.assertEqual((d["cause"], d["file"], d["errno"]), ("locked", "d3d9.dll", errno.EACCES))
        from equpdater import diagnostics
        report = diagnostics.file_operations_report("")
        self.assertEqual(report["recent_failures"][0]["cause"], "locked")
        self.assertIn("defender_exclusion_of_game_folder", report)
        text = json.dumps(report)
        self.assertNotIn("Someone", text.replace(d["folder"], ""))               # only the folder field names a path; it is redacted by the export

    def test_the_support_zip_lists_and_contains_the_file_operations_report(self):
        from equpdater import diagnostics
        src = open(diagnostics.__file__, encoding="utf-8").read()
        self.assertEqual(src.count("file-operations.json"), 2)                   # announced in the preview, and written


class TestRetryClearsOldErrors(unittest.TestCase):
    """A failed install shows its error; trying again starts from a clean slate and a success leaves none."""

    def setUp(self):
        from equpdater.core import mods_ops
        from equpdater.core.ops_host import OpsHost
        self.d = tempfile.mkdtemp(prefix="equ-retry-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.game = os.path.join(self.d, "game")
        os.makedirs(self.game)
        self.worker_ns = OpsHost._apply_mods_worker.__globals__            # the namespace the worker really runs in
        ns = self.worker_ns["load_config"].__globals__                      # ... and the config module it really reads
        old = ns["CONFIG_FILE"]
        ns["CONFIG_FILE"] = os.path.join(self.d, "config.json")
        self.addCleanup(ns.__setitem__, "CONFIG_FILE", old)
        settings = type("S", (), {"get": lambda s, k, d=None: self.game if k == "game_dir" else d})()
        self.host = OpsHost(settings, events=lambda *a, **k: None)
        self.host._mod_pending_state = {}
        self.mod = copy.deepcopy(next(m for m in mods.MODS_REGISTRY if m["id"] == "dxvk"))
        self.mods_ops = mods_ops
        self.outcome = fileops.FileOpError(fileops.LOCKED, os.path.join(self.game, "d3d9.dll"), PermissionError(errno.EACCES, "x"))
        self.calls = []

        def install(mod, client, release=None):
            self.calls.append(1)
            if isinstance(self.outcome, BaseException):
                raise self.outcome
            with open(os.path.join(client, "d3d9.dll"), "wb") as f:
                f.write(b"dll")
            return ["d3d9.dll"]
        # patch the names in the namespace the worker really runs in (another test module may have reloaded mods_ops)
        p = mock.patch.dict(self.worker_ns, {"install_mod": install, "_fetch_release_cached": lambda mod: {"tag_name": "v9", "assets": []},
                                        "_release_version": lambda mod, rel: "v9", "files_hash": lambda *a, **k: "h"})
        p.start()
        self.addCleanup(p.stop)

    def error_of(self):
        return (self.worker_ns["load_config"]().get("mods", {}).get("dxvk") or {}).get("error")

    def test_the_error_is_the_real_cause_and_a_successful_retry_clears_it(self):
        self.host._apply_mods_worker(self.game, only_mod_id="dxvk")
        first = self.error_of()
        self.assertIsNotNone(first, "the failed install must leave its error")
        self.assertIn("in use", first)
        self.assertNotIn("antivirus", first.lower())
        self.outcome = None                                                    # the game was closed
        self.host._apply_mods_worker(self.game, only_mod_id="dxvk")
        self.assertFalse(self.error_of())
        self.assertEqual(len(self.calls), 2)                                   # it really tried again
        self.assertTrue(os.path.isfile(os.path.join(self.game, "d3d9.dll")))
        self.assertFalse(os.path.exists(os.path.join(self.game, mods.STAGING_NAME)))   # and tidied up after itself
    def test_an_error_over_intact_files_clears_on_retry(self):
        dll = os.path.join(self.game, "d3d9.dll")
        with open(dll, "wb") as f:
            f.write(b"dll")
        self.worker_ns["update_config"](lambda c: c.setdefault("mods", {}).__setitem__("dxvk", {
            "enabled": True, "managed": True, "installed_version": "v9", "installed_files": ["d3d9.dll"],
            "content_hash": "h", "error": "d3d9.dll is in use"}))
        self.host._apply_mods_worker(self.game)
        self.assertFalse(self.error_of())
        self.assertEqual(self.calls, [])                                       # nothing needed downloading

    def test_a_locked_file_that_never_changed_counts_as_kept(self):
        with open(os.path.join(self.game, "d3d9.dll"), "wb") as f:
            f.write(b"old")
        stash = mods._stash_mod_files(self.game, ["d3d9.dll"])
        with mock.patch.object(fileops, "copy_file", side_effect=PermissionError(errno.EACCES, "locked")):
            self.assertTrue(mods._restore_mod_files(self.game, stash, ["d3d9.dll"]))


if __name__ == "__main__":
    unittest.main()
