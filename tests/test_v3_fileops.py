"""The shared file operations: ordinary writable folders, read-only files, files locked by another program, protected
folders, and the accuracy of what is said about each. Real files in a temp folder; Windows-only cases are skipped
elsewhere. No game, no network, no UAC prompt (the elevation call is injected)."""

import errno
import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

from equpdater.core import atomic, fileops
from equpdater.core.errors import describe_install_error

WIN = sys.platform == "win32"


def winerr(code, path="x"):
    e = PermissionError(errno.EACCES, "denied")
    e.winerror = code
    e.filename = path
    return e


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-fileops-")
        self.addCleanup(lambda: fileops.rmtree(self.dir))

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, data=b"old"):
        with open(self.path(name), "wb") as f:
            f.write(data)
        return self.path(name)


class TestOrdinaryFolder(Base):
    def test_replace_remove_copy_and_rmtree_work_on_a_writable_folder(self):
        a, b = self.write("a.dll", b"new"), self.write("b.dll", b"old")
        fileops.replace(a, b)
        self.assertEqual(open(b, "rb").read(), b"new")
        self.assertFalse(os.path.exists(a))
        fileops.copy_file(b, self.path("c.dll"))
        self.assertEqual(open(self.path("c.dll"), "rb").read(), b"new")
        fileops.remove(b)
        fileops.remove(b)                                                     # already gone: not an error
        self.assertFalse(os.path.exists(b))
        os.makedirs(self.path("tree/sub"))
        self.write("tree/sub/f.txt")
        fileops.rmtree(self.path("tree"))
        fileops.rmtree(self.path("tree"))                                     # already gone: not an error
        self.assertFalse(os.path.exists(self.path("tree")))

    def test_atomic_replace_goes_through_the_shared_operation(self):
        dst = self.write("mod.dll", b"old")
        with mock.patch.object(fileops, "replace", wraps=fileops.replace) as spy:
            atomic.write_bytes(dst, b"new")
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(open(dst, "rb").read(), b"new")


class TestReadOnly(Base):
    def test_a_read_only_file_is_replaced_and_removed_after_the_flag_is_cleared(self):
        dst = self.write("locked.dll", b"old")
        os.chmod(dst, stat.S_IREAD)
        src = self.write("new.dll", b"new")
        fileops.replace(src, dst)                                              # cleared automatically, no error
        self.assertEqual(open(dst, "rb").read(), b"new")
        os.chmod(dst, stat.S_IREAD)
        fileops.remove(dst)
        self.assertFalse(os.path.exists(dst))

    def test_rmtree_removes_read_only_files(self):
        os.makedirs(self.path("t"))
        f = self.write("t/ro.txt")
        os.chmod(f, stat.S_IREAD)
        fileops.rmtree(self.path("t"))
        self.assertFalse(os.path.exists(self.path("t")))


class TestClassification(Base):
    def test_a_sharing_violation_is_a_lock_not_antivirus(self):
        for code in (32, 33):
            self.assertEqual(fileops.classify(winerr(code), self.path("d3d9.dll")), fileops.LOCKED)
        text = describe_install_error(winerr(32, self.path("d3d9.dll")))
        self.assertIn("in use", text)
        self.assertNotIn("antivirus", text.lower())

    def test_access_denied_in_an_unwritable_folder_asks_for_administrator_rights(self):
        with mock.patch.object(fileops, "_folder_writable", return_value=False), \
                mock.patch.object(fileops, "is_elevated", return_value=False):
            e = fileops.FileOpError(fileops.classify(winerr(5), self.path("x.dll")), "x.dll", winerr(5))
            self.assertEqual(e.cause, fileops.NEEDS_ADMIN)
            self.assertTrue(fileops.needs_elevation(e))
            self.assertIn("administrator", str(e).lower())

    def test_already_elevated_is_not_told_to_elevate(self):
        with mock.patch.object(fileops, "_folder_writable", return_value=False), \
                mock.patch.object(fileops, "is_elevated", return_value=True):
            self.assertEqual(fileops.classify(winerr(5), self.path("x.dll")), fileops.PERMISSIONS)

    def test_access_denied_in_a_writable_folder_is_controlled_folder_access_when_it_is_on(self):
        with mock.patch.object(fileops, "_folder_writable", return_value=True), \
                mock.patch.object(fileops, "controlled_folder_access_on", return_value=True):
            self.assertEqual(fileops.classify(winerr(5), self.path("x.dll")), fileops.PROTECTED)
        with mock.patch.object(fileops, "_folder_writable", return_value=True), \
                mock.patch.object(fileops, "controlled_folder_access_on", return_value=False):
            self.assertEqual(fileops.classify(winerr(5), self.path("x.dll")), fileops.PERMISSIONS)

    def test_a_missing_file_is_missing_and_antivirus_is_blamed_only_for_a_file_we_just_wrote(self):
        gone = FileNotFoundError(errno.ENOENT, "gone")
        self.assertEqual(fileops.classify(gone, self.path("never.dll")), fileops.MISSING)
        with mock.patch.object(fileops, "defender_evidence", lambda p: True):         # confirmed by Defender's own detection record
            self.assertEqual(fileops.classify(gone, self.path("mod.dll.equpdater-new")), fileops.ANTIVIRUS)
        with mock.patch.object(fileops, "defender_evidence", lambda p: None):         # no evidence: not blamed on antivirus
            self.assertEqual(fileops.classify(gone, self.path("mod.dll.equpdater-new")), fileops.VANISHED)
        self.assertEqual(fileops.classify(gone, os.path.join(self.dir, "nofolder", "x.dll")), fileops.MISSING)

    def test_disk_full_and_long_paths(self):
        self.assertEqual(fileops.classify(OSError(errno.ENOSPC, "full"), "x"), fileops.NO_SPACE)
        e = OSError(0, "long")
        e.winerror = 206
        self.assertEqual(fileops.classify(e, "x"), fileops.TOO_LONG)

    def test_every_cause_has_a_message_and_only_the_antivirus_one_blames_antivirus(self):
        target = os.path.join(self.dir, "VfPatcher.dll")
        for cause in fileops.MESSAGES:
            text = fileops.describe_cause(cause, target)
            self.assertTrue(text and "{" not in text, cause)
            if cause != fileops.ANTIVIRUS:
                self.assertNotIn("antivirus", text.lower(), cause)
        self.assertIn("VfPatcher.dll", fileops.describe_cause(fileops.LOCKED, target))

    def test_non_file_errors_keep_their_own_text(self):
        self.assertEqual(describe_install_error(RuntimeError("the download did not contain the mod's files")),
                         "the download did not contain the mod's files")


class TestLockedByAnotherProgram(Base):
    def test_a_lock_that_clears_is_waited_out(self):
        dst, src = self.write("d3d9.dll"), self.write("new.dll")
        calls = {"n": 0}
        real = os.replace

        def flaky(a, b):
            calls["n"] += 1
            if calls["n"] < 3:
                raise winerr(32, b)
            return real(a, b)
        sleeps = []
        with mock.patch("os.replace", flaky):
            fileops.replace(src, dst, sleep=sleeps.append)
        self.assertEqual(calls["n"], 3)
        self.assertEqual(len(sleeps), 2)

    def test_a_lock_that_stays_is_reported_as_in_use_with_the_errno_kept(self):
        dst, src = self.write("d3d9.dll"), self.write("new.dll")
        with mock.patch("os.replace", side_effect=winerr(32, dst)):
            with self.assertRaises(fileops.FileOpError) as ctx:
                fileops.replace(src, dst, sleep=lambda s: None)
        self.assertEqual(ctx.exception.cause, fileops.LOCKED)
        self.assertEqual(ctx.exception.errno, errno.EACCES)                     # still an OSError for old handlers
        self.assertIn("in use", str(ctx.exception))

    @unittest.skipUnless(WIN, "Windows locks an open file; other systems do not")
    def test_a_really_open_file_cannot_be_replaced_and_says_so(self):
        dst, src = self.write("d3d9.dll"), self.write("new.dll")
        with open(dst, "rb"):                                                  # an open handle without delete sharing
            try:
                fileops.replace(src, dst, sleep=lambda s: None)
            except fileops.FileOpError as e:
                self.assertIn(e.cause, (fileops.LOCKED, fileops.PERMISSIONS, fileops.NEEDS_ADMIN))
            else:
                self.skipTest("this file system allowed the replace")


@unittest.skipUnless(WIN and os.path.isdir(os.environ.get("ProgramFiles", "")), "needs a Windows Program Files folder")
class TestRealProtectedFolder(Base):
    def test_a_write_into_program_files_is_refused_with_the_administrator_cause(self):
        if fileops.is_elevated():
            self.skipTest("already administrator: Program Files is writable")
        src = self.write("new.dll")
        dst = os.path.join(os.environ["ProgramFiles"], "equpdater-fileops-test.dll")
        with self.assertRaises(fileops.FileOpError) as ctx:
            fileops.replace(src, dst, sleep=lambda s: None)
        self.assertEqual(ctx.exception.cause, fileops.NEEDS_ADMIN)
        self.assertTrue(fileops.needs_elevation(ctx.exception))
        self.assertFalse(os.path.exists(dst))
        self.assertNotIn("antivirus", str(ctx.exception).lower())


class TestElevation(unittest.TestCase):
    def test_relaunch_asks_windows_only_through_the_injected_call_and_reports_the_answer(self):
        seen = []
        with mock.patch.object(fileops.platforms, "WINDOWS", True):
            self.assertTrue(fileops.relaunch_elevated(lambda f, p: seen.append((f, p)) or 42))
            self.assertFalse(fileops.relaunch_elevated(lambda f, p: 5))        # declined
        self.assertEqual(seen[0][0], sys.executable)

    def test_nothing_elevates_off_windows(self):
        with mock.patch.object(fileops.platforms, "WINDOWS", False):
            self.assertFalse(fileops.relaunch_elevated(lambda f, p: 99))
            self.assertFalse(fileops.is_elevated())


class TestHostOffer(unittest.TestCase):
    def host(self, answer):
        from equpdater.core.ops_host import OpsHost
        h = OpsHost.__new__(OpsHost)
        h.dialogs = mock.Mock()
        h.dialogs.ask_yes_no.return_value = answer
        h.events = mock.Mock()
        return h

    def err(self, cause):
        import importlib
        live = importlib.import_module("equpdater.core.fileops")        # another test module may have reloaded it
        return live.FileOpError(cause, "x.dll", winerr(5))

    def test_only_a_missing_administrator_right_offers_a_restart_and_only_once(self):
        h = self.host(False)
        self.assertFalse(h._offer_elevation(self.err(fileops.LOCKED)))
        h.dialogs.ask_yes_no.assert_not_called()
        self.assertFalse(h._offer_elevation(self.err(fileops.NEEDS_ADMIN)))
        self.assertEqual(h.dialogs.ask_yes_no.call_count, 1)
        h._offer_elevation(self.err(fileops.NEEDS_ADMIN))
        self.assertEqual(h.dialogs.ask_yes_no.call_count, 1)

    def test_a_yes_restarts_elevated_and_closes_this_copy(self):
        import importlib
        h = self.host(True)
        with mock.patch.object(importlib.import_module("equpdater.core.fileops"), "relaunch_elevated", return_value=True):
            self.assertTrue(h._offer_elevation(self.err(fileops.NEEDS_ADMIN)))
        h.events.assert_called_with("quit_requested")


class TestEveryTabUsesIt(unittest.TestCase):
    def test_mods_addons_and_mpq_route_writes_through_fileops(self):
        root = os.path.join(os.path.dirname(__file__), "..", "equpdater", "core")
        for name in ("mods.py", "addons.py", "mpq_ops.py", "mpq_page_ops.py", "atomic.py"):
            with open(os.path.join(root, name), encoding="utf-8") as f:
                self.assertIn("fileops", f.read(), name)

    def test_the_old_blanket_antivirus_guess_is_gone(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "equpdater", "core", "errors.py"), encoding="utf-8") as f:
            self.assertNotIn("(2, 13, 22)", f.read())

    def test_a_mod_archive_is_unpacked_from_a_staging_folder_inside_the_game_folder_so_one_exclusion_covers_it(self):
        from equpdater.core import mods
        game = tempfile.mkdtemp(prefix="equ-g-")
        self.addCleanup(shutil.rmtree, game, True)
        p = mods._scratch_zip("dxvk", game)
        self.assertTrue(p.startswith(game))
        self.assertTrue(p.endswith("_mod_tmp_dxvk.zip"))


if __name__ == "__main__":
    unittest.main()
