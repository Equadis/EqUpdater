"""Official client updates from the player's own files: detection, verification, installation and rollback.

Every client here is made of random bytes with a manifest built the way a torrent is; no game file is used."""

import hashlib
import os
import random
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from equpdater.core import clientupdate as cu  # noqa: E402
from equpdater.core import clientupdate_service as cs  # noqa: E402
from equpdater.core import tweaks as T  # noqa: E402

PL = 1024


def _b(v):
    if isinstance(v, int):
        return b"i%de" % v
    if isinstance(v, str):
        v = v.encode()
    if isinstance(v, bytes):
        return b"%d:%s" % (len(v), v)
    if isinstance(v, list):
        return b"l" + b"".join(map(_b, v)) + b"e"
    return b"d" + b"".join(_b(k) + _b(v[k]) for k in sorted(v)) + b"e"


def torrent(files: dict) -> bytes:
    blob = b"".join(files.values())
    pieces = b"".join(hashlib.sha1(blob[i:i + PL]).digest() for i in range(0, len(blob), PL))
    return _b({"info": {"name": "client", "piece length": PL, "pieces": pieces,
                        "files": [{"path": k.split("/"), "length": len(v)} for k, v in files.items()]}})


def rand(n, seed):
    return random.Random(seed).randbytes(n)


def client(version=1):
    """WoW.exe, two archives, a tiny file between them, a mod DLL and realmlist.wtf."""
    exe = bytearray(rand(20000, 1))
    exe[T._LOCALE_ASSERT_OFFSET if T._LOCALE_ASSERT_OFFSET < len(exe) else 0] = 0xa1
    files = {"Data/patch-1.mpq": rand(9000, 2), "tiny.pub": rand(100, 3 if version == 1 else 33),
             "Data/patch-2.mpq": rand(7000, 4 if version == 1 else 44), "nampower.dll": rand(3000, 5),
             "realmlist.wtf": b"set realmlist logon.example\n", "WoW.exe": bytes(exe),
             "Data/patch-3.mpq": rand(5000, 6 if version == 1 else 66)}
    return files


def write(root, files):
    for rel, data in files.items():
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)


def read(root, rel):
    with open(os.path.join(root, *rel.split("/")), "rb") as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="equ-cu-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = os.path.join(self.tmp, "game")
        self.new = os.path.join(self.tmp, "new")
        write(self.game, client(1))
        write(self.new, client(2))
        self.raw = torrent(client(2))
        self.m = cu.parse_manifest(self.raw)

    def check(self, **kw):
        return cu.check(self.game, self.m, **kw)

    def update(self, source, **kw):
        report = self.check()
        src = cu.Source(source, self.m)
        try:
            return cu.stage(self.game, self.m, report, src, **kw)
        finally:
            src.close()


class TestDetection(Base):
    def test_a_current_client_needs_nothing(self):
        write(self.game, client(2))
        self.assertEqual(self.check().files, {})

    def test_changed_files_are_found_and_unchanged_ones_left_alone(self):
        found = self.check().files
        self.assertEqual(found["Data/patch-2.mpq"], cu.OUTDATED)
        self.assertEqual(found["Data/patch-3.mpq"], cu.OUTDATED)
        self.assertIn("tiny.pub", found)                     # too small for a piece of its own
        self.assertNotIn("Data/patch-1.mpq", found)
        self.assertNotIn("WoW.exe", found)

    def test_missing_and_wrong_size(self):
        write(self.game, client(2))
        os.remove(os.path.join(self.game, "Data", "patch-1.mpq"))
        with open(os.path.join(self.game, "Data", "patch-3.mpq"), "ab") as f:
            f.write(b"x")
        self.assertEqual(self.check().files,
                         {"Data/patch-1.mpq": cu.MISSING, "Data/patch-3.mpq": cu.OUTDATED})

    def test_mods_and_the_realmlist_are_never_judged(self):
        write(self.game, client(2))
        write(self.game, {"nampower.dll": b"another version", "realmlist.wtf": b"set realmlist elsewhere\n"})
        self.assertEqual(self.check().files, {})

    def test_a_patched_wow_exe_is_compared_through_its_clean_copy(self):
        write(self.game, client(2))
        clean = client(2)["WoW.exe"]
        base = os.path.join(self.tmp, "base-WoW.exe")
        with open(base, "wb") as f:
            f.write(clean)
        patched = bytearray(clean)
        patched[5000:5004] = b"\x00\x01\x02\x03"
        write(self.game, {"WoW.exe": bytes(patched)})
        self.assertIn("WoW.exe", self.check().files)          # no clean copy: cannot be vouched for
        report = self.check(exe_candidates=[base])
        self.assertEqual(report.files, {})
        self.assertEqual(report.exe_base, base)

    def test_the_cache_is_dropped_when_a_file_changes(self):
        write(self.game, client(2))
        cache = os.path.join(self.tmp, "pieces.json")
        self.assertEqual(cu.check(self.game, self.m, cu.PieceCache(cache)).files, {})
        with mock.patch.object(cu, "_piece_ok", side_effect=AssertionError("read again")):
            self.assertEqual(cu.check(self.game, self.m, cu.PieceCache(cache)).files, {})
        path = os.path.join(self.game, "Data", "patch-1.mpq")
        data = bytearray(read(self.game, "Data/patch-1.mpq"))
        data[2000] ^= 1
        with open(path, "wb") as f:
            f.write(data)
        os.utime(path, ns=(1, 1))
        self.assertEqual(cu.check(self.game, self.m, cu.PieceCache(cache)).files, {"Data/patch-1.mpq": cu.OUTDATED})

    def test_unsafe_paths_are_refused(self):
        for bad in ("../evil", "a/../../b", "C:/x", ".equpdater-update/journal.json"):
            with self.assertRaises(cu.UpdateError):
                cu.parse_manifest(torrent({bad: b"x"}))


class TestInstall(Base):
    def test_from_a_folder_and_only_what_changed(self):
        write(self.game, {"Interface/AddOns/Mine/Mine.toc": b"mine", "Data/patch-Z.mpq": b"custom",
                          "WTF/Config.wtf": b"cfg"})
        before = os.stat(os.path.join(self.game, "Data", "patch-1.mpq")).st_mtime_ns
        staged = self.update(self.new)
        cu.install(self.game, staged)
        self.assertEqual(self.check().files, {})
        self.assertEqual(os.stat(os.path.join(self.game, "Data", "patch-1.mpq")).st_mtime_ns, before)
        self.assertEqual(read(self.game, "Data/patch-Z.mpq"), b"custom")
        self.assertEqual(read(self.game, "Interface/AddOns/Mine/Mine.toc"), b"mine")
        self.assertEqual(read(self.game, "WTF/Config.wtf"), b"cfg")
        self.assertFalse(os.path.exists(os.path.join(self.game, cu.WORK_DIR)))

    def test_from_a_zip_with_a_top_folder(self):
        z = os.path.join(self.tmp, "c.zip")
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for rel, data in client(2).items():
                f.writestr("OctoWoW/" + rel, data)
            f.writestr("OctoWoW/../escape.txt", b"no")
        cu.install(self.game, self.update(z))
        self.assertEqual(self.check().files, {})
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "escape.txt")))

    def test_files_that_are_not_the_official_ones_are_refused(self):
        write(self.new, {"Data/patch-2.mpq": rand(7000, 999)})
        staged = self.update(self.new)
        self.assertIn("Data/patch-2.mpq", staged.rejected)
        self.assertIn("Data/patch-3.mpq", staged.files)

    def test_a_stale_source_changes_nothing(self):
        old = os.path.join(self.tmp, "old")
        write(old, client(1))
        staged = self.update(old)
        self.assertEqual(staged.files, [])

    def test_cancel(self):
        stop = threading.Event()
        stop.set()
        report = self.check()
        with self.assertRaises(cu.Cancelled):
            cu.stage(self.game, self.m, report, cu.Source(self.new, self.m), cancel=stop)
        self.assertEqual(read(self.game, "Data/patch-2.mpq"), client(1)["Data/patch-2.mpq"])

    def test_a_failure_half_way_puts_every_file_back(self):
        staged = self.update(self.new)
        calls = []

        def flaky(a, b):
            calls.append(a)
            if len(calls) == 4:
                raise PermissionError("in use")
            os.replace(a, b)
        with self.assertRaises(cu.UpdateError):
            cu.install(self.game, staged, replace=flaky)
        for rel, data in client(1).items():
            self.assertEqual(read(self.game, rel), data, rel)
        self.assertFalse(cu.pending_recovery(self.game))

    def test_a_crash_half_way_is_undone_at_the_next_start(self):
        staged = self.update(self.new)
        calls = []

        def dies(a, b):
            calls.append(a)
            if len(calls) == 4:
                raise SystemExit
            os.replace(a, b)
        with mock.patch.object(cu, "recover"):
            with self.assertRaises(SystemExit):
                cu.install(self.game, staged, replace=dies)
        self.assertTrue(cu.pending_recovery(self.game))
        self.assertEqual(cs.launch_block(self.game), "")          # restores, then lets the game start
        for rel, data in client(1).items():
            self.assertEqual(read(self.game, rel), data, rel)

    def test_kept_files_stay_in_the_backup(self):
        staged = self.update(self.new)
        backup = cu.install(self.game, staged, keep={"Data/patch-2.mpq"})
        self.assertEqual(read(backup, "Data/patch-2.mpq"), client(1)["Data/patch-2.mpq"])
        self.assertFalse(os.path.exists(os.path.join(backup, "Data", "patch-3.mpq")))


class TestService(Base):
    def service(self, **kw):
        self.running = False
        self.base = os.path.join(self.tmp, "base-WoW.exe")
        kw.setdefault("fetch", lambda: self.raw)
        return cs.ClientUpdateService(lambda: self.game, os.path.join(self.tmp, "data"),
                                      running=lambda folder: self.running, base_path=lambda: self.base,
                                      candidates=lambda: [], **kw)

    def test_check_then_install(self):
        s = self.service()
        s.check()
        self.assertEqual(s.state, cs.AVAILABLE)
        asked = []
        self.assertTrue(s.install(self.new, confirm=lambda files: asked.append(files) or True), s.message)
        self.assertEqual(s.state, cs.CURRENT)
        self.assertTrue(asked)                                # never seen as official before: asked first

    def test_saying_no_changes_nothing(self):
        s = self.service()
        self.assertFalse(s.install(self.new, confirm=lambda files: False))
        self.assertEqual(read(self.game, "Data/patch-2.mpq"), client(1)["Data/patch-2.mpq"])

    def test_a_running_game_stops_it(self):
        s = self.service()
        s.check()
        self.running = True
        self.assertFalse(s.install(self.new))
        self.assertEqual(s.state, cs.ERROR)
        self.assertEqual(read(self.game, "Data/patch-2.mpq"), client(1)["Data/patch-2.mpq"])

    def test_play_is_blocked_while_installing(self):
        s = self.service()
        seen = []

        def confirm(files):
            seen.append(cs.launch_block(self.game))
            return False
        s.install(self.new, confirm=confirm)
        self.assertTrue(seen[0])
        self.assertEqual(cs.launch_block(self.game), "")

    def test_an_external_change_makes_the_check_stale(self):
        write(self.game, client(2))
        s = self.service()
        s.check()
        self.assertFalse(s.stale())
        write(self.game, {"Data/patch-1.mpq": rand(9001, 7)})
        self.assertTrue(s.stale())

    def test_offline_uses_the_saved_manifest(self):
        write(self.game, client(2))
        self.service().check()

        def offline():
            raise OSError("no network")
        s = self.service(fetch=offline)
        s.check()
        self.assertEqual(s.state, cs.CURRENT)

    def test_a_tweaked_game_with_no_clean_copy_is_not_called_out_of_date(self):
        write(self.game, client(2))
        clean = client(2)["WoW.exe"]
        tweaked = clean[:5000] + b"\x00\x01\x02\x03" + clean[5004:]
        write(self.game, {"WoW.exe": tweaked})
        s = self.service()
        s._candidates = s._default_candidates
        undo = lambda data: data[:5000] + clean[5000:5004] + data[5004:]                    # noqa: E731
        with mock.patch.object(T, "stock_exe", undo), mock.patch.object(T, "_LOCALE_ASSERT_OFFSET", 0), \
                mock.patch.dict(os.environ, {"APPDATA": ""}):
            s.check()
        self.assertEqual(s.state, cs.CURRENT, s.message)
        self.assertEqual(read(self.game, "WoW.exe"), tweaked)                               # the game is not touched
        with open(self.base, "rb") as f:
            self.assertEqual(f.read(), clean)                                               # and a clean copy is now kept

    def test_an_older_game_is_still_found_when_its_tweaks_are_taken_out(self):
        write(self.game, client(2))
        write(self.game, {"WoW.exe": rand(20000, 9)})
        s = self.service()
        s._candidates = s._default_candidates
        with mock.patch.object(T, "stock_exe", lambda data: data[:5000] + b"xxxx" + data[5004:]), \
                mock.patch.dict(os.environ, {"APPDATA": ""}):
            s.check()
        self.assertIn("WoW.exe", s.report.files)


class TestTweaksSafety(unittest.TestCase):
    def test_a_patch_with_no_place_in_the_new_build_is_skipped(self):
        patches = [("fieldOfView", "float", 8, 1.9), ("soundInBackground", "int8", 20, 0x27), ("largeAddress", "uint16", 0, 0)]
        self.assertEqual(T.incompatible_patches(bytes(64), patches), {"fieldOfView", "soundInBackground"})

    def test_a_clean_copy_of_another_build_is_never_written_over_the_game(self):
        d = tempfile.mkdtemp(prefix="equ-cu-base-")
        self.addCleanup(shutil.rmtree, d, True)
        exe = os.path.join(d, "WoW.exe")
        def program(size, seed):
            b = bytearray(rand(size, seed))
            b[0:2], b[0x3C:0x40], b[0x110:0x116] = b"MZ", (0x110).to_bytes(4, "little"), b"PE\0\0\x4c\x01"
            b[0x124:0x126], b[0x128:0x12A] = b"\xe0\0", b"\x0b\x01"
            return bytes(b)
        now = program(T.MIN_BASE_BYTES + 5000, 8)
        self.assertIsNone(T.base_problem(now))
        with open(exe, "wb") as f:
            f.write(now)
        self.assertTrue(T._base_fits(exe, now))
        self.assertFalse(T._base_fits(exe, now[:-10]))
        self.assertFalse(T._base_fits(exe, program(len(now), 9)))


class TestToldAtLaunch(unittest.TestCase):
    """The window opens by itself for a client without the latest files: once a launch."""

    def bridge(self, files):
        from equpdater.core import clientupdate_service as cs
        from equpdater.qtui.clientupdate_bridge import ClientUpdateBridge

        class Service:
            state = cs.AVAILABLE if files else cs.CURRENT
            report = cu.Report("v", dict(files))

        return ClientUpdateBridge(Service(), tasks=None)

    def test_missing_or_outdated_opens_it_once(self):
        for why in (cu.MISSING, cu.OUTDATED):
            b = self.bridge({"Data/patch-9.mpq": why})
            b._tell()
            self.assertTrue(b.isOpen, why)
            b.close()
            b._tell()
            self.assertFalse(b.isOpen, why)

    def test_an_up_to_date_or_merely_unsure_client_is_not_interrupted(self):
        for files in ({}, {"Data/patch-9.mpq": cu.SUSPECT}):
            b = self.bridge(files)
            b._tell()
            self.assertFalse(b.isOpen, files)


if __name__ == "__main__":
    unittest.main()
