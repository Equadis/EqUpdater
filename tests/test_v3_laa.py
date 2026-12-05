"""The 4GB Memory Patch (core/laa.py and its use in tweaks.patch_exe / the launch / Game Diagnostics).

Everything runs on small synthetic 32-bit program images in temporary folders: no real WoW.exe is read or written, no game
is started."""
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equpdater.core import laa, tweaks                                      # noqa: E402
from tests.test_v3_core import _fake_wow                                    # noqa: E402

FLAG = 0x126


def flag_of(path):
    with open(path, "rb") as f:
        f.seek(FLAG)
        return bool(struct.unpack("<H", f.read(2))[0] & laa.LAA)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.exe = os.path.join(self.d, "WoW.exe")
        self.locked = False
        for p in (mock.patch.object(tweaks, "client_exe_locked", lambda d: self.locked),
                  mock.patch.object(tweaks, "PRISTINE_WOW_PATH", os.path.join(self.d, "base.exe")),
                  mock.patch.object(tweaks, "load_config", lambda: {}),
                  mock.patch.object(tweaks, "update_config", lambda f: None)):
            p.start()
            self.addCleanup(p.stop)

    def put(self, data, path=None):
        with open(path or self.exe, "wb") as f:
            f.write(data)

    def base(self, data):
        self.put(data, tweaks.PRISTINE_WOW_PATH)

    def patch(self, **tw):
        tweaks.patch_exe(self.d, {"alwaysAutoLoot": False, **tw}, lambda *a, **k: None)


class TestHeader(unittest.TestCase):
    def test_reads_and_sets_only_the_flag(self):
        plain = _fake_wow()
        on = laa.with_flag(plain, True)
        self.assertFalse(laa.has_flag(plain))
        self.assertTrue(laa.has_flag(on))
        diff = [i for i, (a, b) in enumerate(zip(plain, on)) if a != b]
        self.assertEqual(diff, [FLAG])                                     # one byte of 5 MB changed
        self.assertEqual(laa.with_flag(on, False), plain)

    def test_a_flag_that_is_already_there_stays_the_same(self):
        on = _fake_wow(laa=True)
        self.assertEqual(laa.with_flag(on, True), on)

    def test_files_that_are_not_32_bit_programs_are_refused(self):
        bad = {"empty": b"", "text": b"hello" * 100, "mz only": b"MZ" + b"x" * 5000,
               "truncated": _fake_wow()[:0x118]}
        sixty_four = bytearray(_fake_wow())
        struct.pack_into("<H", sixty_four, 0x114, 0x8664)
        bad["x64"] = bytes(sixty_four)
        pe32p = bytearray(_fake_wow())
        struct.pack_into("<H", pe32p, 0x128, 0x20B)
        bad["pe32+"] = bytes(pe32p)
        wrong_sig = bytearray(_fake_wow())
        wrong_sig[0x110] = ord("X")
        bad["no signature"] = bytes(wrong_sig)
        for name, data in bad.items():
            with self.subTest(name):
                with self.assertRaises(laa.NotAPE):
                    laa.has_flag(data)


class TestPatchExe(Base):
    def test_an_unpatched_game_gets_the_flag_by_default(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.patch()
        self.assertTrue(flag_of(self.exe))
        self.assertEqual(laa.state(self.exe, _fake_wow()[:4096]), laa.APPLIED)

    def test_repeated_patching_gives_the_same_file(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.patch()
        first = open(self.exe, "rb").read()
        self.patch()
        self.patch()
        self.assertEqual(open(self.exe, "rb").read(), first)

    def test_switching_it_off_and_on_again(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.patch(largeAddress=False)
        self.assertFalse(flag_of(self.exe))
        self.patch(largeAddress=True)
        self.assertTrue(flag_of(self.exe))
        self.patch(largeAddress=False)
        self.assertFalse(flag_of(self.exe))

    def test_an_upstream_flag_survives_the_setting_being_off(self):
        self.put(_fake_wow(laa=True)), self.base(_fake_wow(laa=True))
        self.patch(largeAddress=False)
        self.assertTrue(flag_of(self.exe))                                 # the game shipped with it: not ours to remove
        self.assertEqual(laa.state(self.exe, _fake_wow(laa=True)[:4096]), laa.UPSTREAM)

    def test_other_patches_are_kept_when_the_flag_changes(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.patch(largeAddress=False, fieldOfView=130)
        off = open(self.exe, "rb").read()
        self.patch(largeAddress=True, fieldOfView=130)
        on = open(self.exe, "rb").read()
        self.assertEqual([i for i, (a, b) in enumerate(zip(off, on)) if a != b], [FLAG])
        self.assertNotEqual(on, laa.with_flag(_fake_wow(), True))           # the field of view is in there too

    def test_a_damaged_base_is_refused_and_the_game_is_untouched(self):
        self.put(_fake_wow())
        before = open(self.exe, "rb").read()
        self.base(b"MZ" + b"x" * 3_000_000)                                  # big enough, but not a program
        with self.assertRaises(RuntimeError) as cm:
            self.patch()
        self.assertIn("left as it is", str(cm.exception))
        self.assertEqual(open(self.exe, "rb").read(), before)

    def test_a_write_that_fails_leaves_the_old_file_and_no_temp_file(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        before = open(self.exe, "rb").read()
        with mock.patch.object(os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.patch()
        self.assertEqual(open(self.exe, "rb").read(), before)
        self.assertEqual(sorted(os.listdir(self.d)), ["WoW.exe", "base.exe"])

    def test_a_running_game_is_never_written(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        before = open(self.exe, "rb").read()
        self.locked = True
        with self.assertRaises(RuntimeError):
            self.patch()
        self.assertEqual(open(self.exe, "rb").read(), before)


class TestEnforceBeforeLaunch(Base):
    def test_an_update_that_replaced_the_game_file_is_repaired_before_launch(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.patch()
        self.put(_fake_wow())                                               # an update or repair put a clean file back
        self.assertFalse(flag_of(self.exe))
        notes = tweaks.enforce_memory_patch(self.d)
        self.assertTrue(flag_of(self.exe))
        self.assertEqual(notes, ["4GB Memory Patch: applied."])

    def test_nothing_is_written_when_it_already_matches(self):
        self.put(_fake_wow(laa=True)), self.base(_fake_wow())
        mtime = os.stat(self.exe).st_mtime_ns
        self.assertEqual(tweaks.enforce_memory_patch(self.d), [])
        self.assertEqual(os.stat(self.exe).st_mtime_ns, mtime)

    def test_a_running_game_is_left_alone_and_the_launch_goes_on(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.locked = True
        notes = tweaks.enforce_memory_patch(self.d)
        self.assertIn("in use", notes[0])
        self.assertFalse(flag_of(self.exe))

    def test_off_removes_only_the_flag_this_app_added(self):
        self.put(_fake_wow(laa=True)), self.base(_fake_wow())            # clean base has none: the flag is ours
        with mock.patch.object(tweaks, "load_tweaks_config", lambda: {"largeAddress": False}):
            self.assertEqual(tweaks.enforce_memory_patch(self.d), ["4GB Memory Patch: removed."])
        self.assertFalse(flag_of(self.exe))
        self.put(_fake_wow(laa=True)), self.base(_fake_wow(laa=True))    # clean base has it: upstream's
        with mock.patch.object(tweaks, "load_tweaks_config", lambda: {"largeAddress": False}):
            self.assertEqual(tweaks.enforce_memory_patch(self.d), [])
        self.assertTrue(flag_of(self.exe))

    def test_with_no_known_clean_file_off_never_removes_a_flag(self):
        self.put(_fake_wow(laa=True))
        with mock.patch.object(tweaks, "load_tweaks_config", lambda: {"largeAddress": False}):
            self.assertEqual(tweaks.enforce_memory_patch(self.d), [])
        self.assertTrue(flag_of(self.exe))

    def test_a_failed_write_is_reported_and_leaves_the_file(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        before = open(self.exe, "rb").read()
        with mock.patch.object(laa.os, "replace", side_effect=OSError("denied")):
            notes = tweaks.enforce_memory_patch(self.d)
        self.assertIn("could not be applied", notes[0])
        self.assertEqual(open(self.exe, "rb").read(), before)
        self.assertEqual(sorted(os.listdir(self.d)), ["WoW.exe", "base.exe"])

    def test_a_broken_game_file_is_not_touched(self):
        self.put(b"MZ" + b"x" * 5000)
        self.assertIn("not changed", tweaks.enforce_memory_patch(self.d)[0])


class TestStatusForDiagnostics(Base):
    def status(self):
        return tweaks.memory_patch_status(self.d)

    def test_each_state_reads_the_real_header(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        self.assertEqual(self.status()[0], laa.NOT_APPLIED)
        self.put(_fake_wow(laa=True))
        self.assertEqual(self.status(), (laa.APPLIED, "Applied"))
        self.base(_fake_wow(laa=True))
        self.assertEqual(self.status(), (laa.UPSTREAM, "Already enabled by upstream"))
        self.put(b"MZ" + b"x" * 3000)
        self.assertEqual(self.status()[0], laa.UNSUPPORTED)
        os.remove(self.exe)
        self.assertEqual(self.status()[0], laa.UNSUPPORTED)

    def test_failed_is_reported_only_while_the_flag_is_missing(self):
        self.put(_fake_wow()), self.base(_fake_wow())
        with mock.patch.object(tweaks, "load_config", lambda: {"laa_error": "denied"}):
            self.assertEqual(self.status()[0], laa.FAILED)
            self.put(_fake_wow(laa=True))
            self.assertEqual(self.status()[0], laa.APPLIED)                  # the header is what decides

    def test_it_is_a_default_on_setting_in_the_tweaks_list(self):
        self.assertTrue(tweaks.TWEAKS_DEFAULTS["largeAddress"])
        row = [r for r in tweaks.TWEAKS_ITEMS if r[0] == "largeAddress"][0]
        self.assertEqual((row[1], row[2]), ("4GB Memory Patch", "checkbox"))
        self.assertIn("4GB of memory", row[5])


class TestVerifyDoesNotLoop(unittest.TestCase):
    def test_wow_exe_is_outside_the_file_check(self):
        """The game's own file list never includes WoW.exe, so a patched header cannot cause a repair loop."""
        import inspect
        from equpdater.core import diagnostics_service
        self.assertIn('"wow.exe"', inspect.getsource(diagnostics_service.DiagnosticsService.run_scan))


if __name__ == "__main__":
    unittest.main()
