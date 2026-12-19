"""The Auto Dismount tweak and the bytes it sets in WoW.exe.

What only the game can show (the dismount itself) is not here; these cover every decision EqUpdater makes, the
routine's bytes, and where each of its jumps goes."""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from equpdater import autodismount as A  # noqa: E402
from equpdater.core import tweaks  # noqa: E402

#: The cave as it was checked against the client (a model of its registers and memory, every path: a mount found in any of
#: the 48 slots and in any of the three effects, none found, empty and unknown spell ids). Any change to it is a new check.
CAVE_HEX = ("608b8f100100008d99a400000031ff8b0cbb85c97e2f3b0d8cd7c0007f27a188d7c0008b048885c0741b83b86c0100004e742483b8"
            "700100004e741b83b8740100004e74124783ff3072c4618b0e6a006affe99dace0ffe84c80eeff618b4618e9a5ace0ff")


LOOP_HEX = "608b9f100100006a305f8b8cbba000000085c97e193b0d8cd7c0007f11a188d7c0008b048885c07405e88ee3ffff4f75d9e9a7e3ffff"
TAIL_HEX = "83b86c0100004e741283b8700100004e740983b8740100004e7505e81f9cf8ffc3615f5e8be55de9635debff"


def fake_exe(stock_cave=True):
    """Every place the patch reads, as the stock client has them (and the zeros after the code)."""
    data = bytearray(A.CAVE_OFFSET + A.CAVE_SPACE)
    data[A._SIGNATURE_OFFSET:A._SIGNATURE_OFFSET + len(A._SIGNATURE)] = A._SIGNATURE
    for va, want in A._ATTACK_SIGNATURE:
        data[va - A._TEXT_DELTA:va - A._TEXT_DELTA + len(want)] = want
    for va, stock, _on in A._attack_sites():
        data[va - A._TEXT_DELTA:va - A._TEXT_DELTA + len(stock)] = stock
    if not stock_cave:
        data[A.CAVE_OFFSET] = 0x90
    return data


def apply(data, enabled):
    for off, blob in A.patches_for(data, enabled):
        data[off:off + len(blob)] = blob
    return data


def rel32(data, off, va):
    """Where the jmp/call at file offset ``off`` (virtual address ``va``) goes."""
    return va + 5 + struct.unpack_from("<i", data, off + 1)[0]


class TestBytes(unittest.TestCase):
    def test_the_routine_is_the_one_that_was_checked(self):
        self.assertEqual(A._CAVE.hex(), CAVE_HEX)
        self.assertLessEqual(len(A._CAVE), A.CAVE_SPACE)

    def test_its_jumps_go_where_they_should(self):
        c = A._CAVE
        # the way out when no mount was found: what the client had here, then back to the error
        stock_at = c.index(A._STOCK_HOOK)
        end = stock_at + len(A._STOCK_HOOK)
        self.assertEqual(c[end], 0xe9)
        self.assertEqual(rel32(c, end, A.CAVE_VA + end), A._RESUME_ERROR_VA)
        # the way out when one was: cancel it, then carry on checking the spell
        call = end + 5
        self.assertEqual(c[call], 0xe8)
        self.assertEqual(rel32(c, call, A.CAVE_VA + call), A._CANCEL_AURA_VA)
        tail = len(c) - 5
        self.assertEqual(c[tail], 0xe9)
        self.assertEqual(rel32(c, tail, A.CAVE_VA + tail), A._RESUME_CAST_VA)
        self.assertEqual(c[tail - 3:tail], b"\x8b\x46\x18")            # eax = the spell's flags again

    def test_the_hook_lands_in_the_cave_and_fills_what_it_replaces(self):
        h = A._hook()
        self.assertEqual(len(h), len(A._STOCK_HOOK))
        self.assertEqual(rel32(h, 0, A.HOOK_OFFSET + A._TEXT_DELTA), A.CAVE_VA)

    def test_the_cave_is_in_the_code_section_and_inside_it(self):
        self.assertEqual(A.CAVE_VA + A.CAVE_SPACE, 0x7ff000)             # the end of .text's last page
        self.assertGreaterEqual(A.CAVE_SPACE, len(A._CAVE))


class TestSetting(unittest.TestCase):
    def test_on_and_off_round_trip_to_the_same_file(self):
        stock = bytes(fake_exe())
        data = apply(fake_exe(), True)
        self.assertEqual(A.layout_of(data), "patched")
        self.assertNotEqual(bytes(data), stock)
        apply(data, False)
        self.assertEqual(bytes(data), stock)
        self.assertEqual(A.layout_of(data), "stock")

    def test_on_changes_only_the_hook_and_the_cave(self):
        stock = bytes(fake_exe())
        data = apply(fake_exe(), True)
        changed = [i for i, (a, b) in enumerate(zip(stock, data)) if a != b]
        spans = [(A.HOOK_OFFSET, 6), (A.CAVE_OFFSET, len(A._CAVE))]
        spans += [(va - A._TEXT_DELTA, len(on)) for va, _off, on in A._attack_sites()]
        self.assertTrue(all(any(o <= i < o + n for o, n in spans) for i in changed))

    def test_off_on_an_unpatched_file_writes_nothing(self):
        self.assertEqual(A.patches_for(fake_exe(), False), [])

    def test_repeating_it_gives_the_same_file(self):
        once = bytes(apply(fake_exe(), True))
        self.assertEqual(bytes(apply(bytearray(once), True)), once)

    def test_another_build_is_left_alone(self):
        data = fake_exe()
        data[A.HOOK_OFFSET - 4] ^= 0xff                                    # the code around the hook is not this client's
        self.assertIsNone(A.layout_of(data))
        self.assertEqual(A.patches_for(data, True), [])
        self.assertEqual(A.patches_for(data, False), [])
        self.assertEqual(A.patches_for(b"MZ" + bytes(100), True), [])      # and a file too short to be a client

    def test_a_cave_that_is_already_in_use_is_never_written_over(self):
        data = fake_exe(stock_cave=False)
        self.assertIsNone(A.layout_of(data))
        self.assertEqual(A.patches_for(data, True), [])

    def test_a_hook_that_is_not_ours_is_not_read_as_patched(self):
        data = apply(fake_exe(), True)
        data[A.CAVE_OFFSET + 3] ^= 0x01                                    # a cave that is not this routine
        self.assertIsNone(A.layout_of(data))

    def test_the_state_of_a_file(self):
        import shutil
        import tempfile
        d = tempfile.mkdtemp(prefix="equ-dismount-")
        self.addCleanup(shutil.rmtree, d, True)
        exe = os.path.join(d, "WoW.exe")
        self.assertIsNone(A.exe_state(exe))                                # not there
        for enabled in (False, True):
            with open(exe, "wb") as f:
                f.write(apply(fake_exe(), enabled))
            self.assertIs(A.exe_state(exe), enabled)

    def test_real_client_when_present(self):
        real = os.path.join(os.environ.get("EQUPDATER_TEST_CLIENT", ""), "WoW.exe")
        if not os.environ.get("EQUPDATER_TEST_CLIENT") or not os.path.exists(real):
            self.skipTest("no client here")
        self.assertIn(A.exe_state(real), (True, False))


class TestAttack(unittest.TestCase):
    def test_the_routines_are_the_ones_that_were_checked(self):
        self.assertEqual((A._LOOP.hex(), A._TAIL.hex()), (LOOP_HEX, TAIL_HEX))

    def test_a_casting_only_file_gains_the_attack_part_and_off_removes_all_of_it(self):
        stock = bytes(fake_exe())
        data = fake_exe()
        for off, blob in A.patches(True):                                  # what 3.0.3 wrote
            data[off:off + len(blob)] = blob
        self.assertEqual((A.layout_of(data), A.attack_layout_of(data)), ("patched", "stock"))
        apply(data, True)
        self.assertEqual(A.attack_layout_of(data), "patched")
        apply(data, False)
        self.assertEqual(bytes(data), stock)

    def test_padding_in_use_leaves_the_attack_part_out_and_keeps_casting(self):
        data = fake_exe()
        data[A.LOOP_VA - A._TEXT_DELTA] = 0x90
        apply(data, True)
        self.assertEqual(A.layout_of(data), "patched")
        self.assertIsNone(A.attack_layout_of(data))
        self.assertEqual(data[A.ATTACK_SKIP_VA - A._TEXT_DELTA], 0x7e)     # the refusal stays


class TestTweak(unittest.TestCase):
    def test_it_is_a_checkbox_that_starts_off(self):
        items = {i[0]: i for i in tweaks.TWEAKS_ITEMS if i[0]}
        item = items["autoDismount"]
        self.assertEqual((item[1], item[2]), ("Auto Dismount", "checkbox"))
        self.assertIs(tweaks.TWEAKS_DEFAULTS["autoDismount"], False)

    def test_building_the_patches_adds_them_only_when_on(self):
        for on in (False, True):
            buf = fake_exe()
            buf = bytearray(buf)
            built = {label: value for label, _kind, _off, value in tweaks.build_tweaks(buf, {"autoDismount": on})}
            self.assertEqual(bool(built["autoDismount"]), on)

    def test_a_game_file_that_is_not_this_build_gets_no_patch_at_all(self):
        buf = bytearray(0x200000)
        built = {label: value for label, _kind, _off, value in tweaks.build_tweaks(buf, {"autoDismount": True})}
        self.assertEqual(built["autoDismount"], [])


if __name__ == "__main__":
    unittest.main()
