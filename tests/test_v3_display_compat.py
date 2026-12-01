"""Self-maintaining display compatibility: the game lists the resolutions of the right monitor, whatever Windows does to the
numbering, without the player installing a mod or editing a file. Fake displays (any shape of desk, any renumbering) over real
files; the real Windows device list and the real hook DLL (loaded into a 32-bit process) when EQU3_TEST_REAL_DISPLAY=1."""

import hashlib
import os
import shutil
import sys
import tempfile
import unittest

from equpdater.core import display_compat as DC

WIN = sys.platform == "win32"


def dev(index, w, h, hw, widest=None, primary=False, attached=True, gpu="GPU A"):
    return {"index": index, "name": "\\\\.\\DISPLAY%d" % (index + 1), "gpu": gpu, "attached": attached, "primary": primary,
            "width": w if attached else 0, "height": h if attached else 0, "widest": (widest or w) if attached else 0,
            "hw": hw if attached else "", "label": hw}


A, B, C = "GSM5B7A", "DELA0F1", "AOC2790"                      # three monitor models (their PnP ids)


def desk_one():
    """Windows numbers the 1080p first, the ultrawide (main) second."""
    return [dev(0, 1920, 1080, B), dev(1, 3440, 1440, A, primary=True), dev(2, 1080, 1920, C, widest=1920), dev(3, 0, 0, "", attached=False)]


def desk_renumbered():
    """The same three monitors after Windows renumbered them: the ultrawide is now 0, the 1080p is 1."""
    return [dev(0, 3440, 1440, A, primary=True), dev(1, 1920, 1080, B), dev(2, 1080, 1920, C, widest=1920), dev(3, 0, 0, "", attached=False)]


class Settings(dict):
    def get(self, k, d=None):
        return dict.get(self, k, d)

    def set(self, k, v):
        self[k] = v


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="equ-dc-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.s = Settings()

    def put(self, name, text):
        with open(os.path.join(self.d, name), "w") as f:
            f.write(text)

    def pref(self):
        p = os.path.join(self.d, DC.PREFERRED_FILE)
        return open(p).read() if os.path.exists(p) else None

    def dlls(self):
        p = os.path.join(self.d, "dlls.txt")
        return open(p).read().split() if os.path.exists(p) else []

    def ensure(self, devs, loader=True):
        return DC.ensure(self.d, self.s, devs, loader=loader)


class TestTheComponentIsManaged(Folder):
    def test_it_is_bundled_with_its_licence_and_is_the_upstream_release(self):
        src = DC.component_path()
        self.assertTrue(os.path.isfile(src), src)
        self.assertIn(hashlib.sha256(open(src, "rb").read()).hexdigest(), DC.KNOWN_HASHES)
        lic = os.path.join(os.path.dirname(src), "LICENSE-VanillaMultiMonitorFix.txt")
        self.assertIn("MIT License", open(lic, encoding="utf-8").read())
        self.assertIn("VanillaMultiMonitorFix", open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(src)))), "NOTICE"), encoding="utf-8").read())

    def test_an_affected_player_gets_the_component_registered_and_pointed_at_the_main_display_with_nothing_installed_by_hand(self):
        notes = self.ensure(desk_one())
        self.assertTrue(os.path.isfile(os.path.join(self.d, DC.MOD_DLL)))
        self.assertEqual(self.dlls(), [DC.MOD_DLL])
        self.assertEqual(self.pref(), "1")                                               # the ultrawide: device 1 today
        self.assertTrue(any("installed" in n for n in notes) and any("3440x1440" in n for n in notes), notes)

    def test_repeated_launches_change_nothing(self):
        self.ensure(desk_one())
        snap = {n: (open(os.path.join(self.d, n), "rb").read(), os.path.getmtime(os.path.join(self.d, n))) for n in os.listdir(self.d)}
        for _ in range(5):
            self.assertEqual(self.ensure(desk_one()), [])
        after = {n: (open(os.path.join(self.d, n), "rb").read(), os.path.getmtime(os.path.join(self.d, n))) for n in os.listdir(self.d)}
        self.assertEqual(after, snap)
        self.assertEqual(self.dlls(), [DC.MOD_DLL])                                      # one entry, never two
        self.assertEqual(self.pref(), "1")

    def test_a_single_monitor_gets_no_file_and_no_dll(self):
        for w, h in ((1920, 1080), (2560, 1440), (2560, 1080), (3440, 1440), (5120, 1440)):
            shutil.rmtree(self.d, True)
            os.makedirs(self.d)
            self.assertEqual(self.ensure([dev(0, w, h, A, primary=True)]), [], (w, h))
            self.assertEqual(os.listdir(self.d), [], (w, h))

    def test_when_the_main_monitor_is_already_numbered_first_nothing_is_installed(self):
        self.assertEqual(self.ensure(desk_renumbered()), [])
        self.assertEqual(os.listdir(self.d), [])

    def test_an_installation_the_player_already_made_is_recognised_not_duplicated_or_replaced(self):
        shutil.copyfile(DC.component_path(), os.path.join(self.d, DC.MOD_DLL))
        self.put("dlls.txt", "ClassicAPI.dll\n" + DC.MOD_DLL + "\n")
        before = os.path.getmtime(os.path.join(self.d, DC.MOD_DLL))
        self.ensure(desk_one())
        self.assertEqual(self.dlls().count(DC.MOD_DLL), 1)
        self.assertEqual(os.path.getmtime(os.path.join(self.d, DC.MOD_DLL)), before)      # the same build: untouched
        self.assertEqual(self.pref(), "1")

    def test_a_build_of_the_dll_that_is_not_an_upstream_release_is_never_overwritten(self):
        open(os.path.join(self.d, DC.MOD_DLL), "wb").write(b"MZ my own build")
        self.ensure(desk_one())
        self.assertEqual(open(os.path.join(self.d, DC.MOD_DLL), "rb").read(), b"MZ my own build")
        self.assertEqual(self.pref(), "1")                                                # but its setting is still managed

    def test_the_licence_is_copied_beside_the_dll_and_the_installer_packages_both_and_the_notice(self):
        self.ensure(desk_one())                                                           # the default: main display = device 1 -> hook needed
        self.assertTrue(os.path.isfile(os.path.join(self.d, "VanillaMultiMonitorFix-LICENSE.txt")))
        build = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "build_v3.py"), encoding="utf-8").read()
        self.assertIn("displaycompat", build)
        self.assertIn('"NOTICE"', build)

    def test_an_older_upstream_build_is_replaced_by_the_bundled_one(self):
        old = b"MZ older upstream"
        h = hashlib.sha256(old).hexdigest()
        from unittest import mock
        open(os.path.join(self.d, DC.MOD_DLL), "wb").write(old)
        with mock.patch.object(DC, "KNOWN_HASHES", DC.KNOWN_HASHES | {h}):
            self.ensure(desk_one())
        self.assertEqual(hashlib.sha256(open(os.path.join(self.d, DC.MOD_DLL), "rb").read()).hexdigest(),
                         hashlib.sha256(open(DC.component_path(), "rb").read()).hexdigest())

    def test_it_is_not_a_catalogue_mod_any_more(self):
        from equpdater.core import mods
        entry = next(m for m in mods.MODS_REGISTRY if m["id"] == "VanillaMultiMonitorFix")
        self.assertTrue(entry["internal"])
        import inspect
        from equpdater.core import mods_service
        self.assertIn('m.get("internal")', inspect.getsource(mods_service.ModsService.build_items))


class TestWindowsRenumbersDisplays(Folder):
    """The number stays valid but names a different monitor: the case a plain 'is it in range' check misses."""

    def test_the_old_number_still_in_range_but_pointing_at_the_wrong_monitor_is_corrected(self):
        self.ensure(desk_one())
        self.assertEqual(self.pref(), "1")                                               # ultrawide was device 1
        notes = self.ensure(desk_renumbered())                                           # now it is device 0; 1 is the 1080p
        self.assertEqual(self.pref(), "0")                                               # corrected, though "1" was a valid number
        self.assertTrue(notes)
        self.assertEqual(self.ensure(desk_renumbered()), [])

    def test_it_follows_the_monitor_back_and_forth(self):
        for devs, want in ((desk_one(), "1"), (desk_renumbered(), "0"), (desk_one(), "1")):
            self.ensure(devs)
            self.assertEqual(self.pref(), want)

    def test_a_secondary_monitor_chosen_in_settings_is_followed_through_renumbering(self):
        self.s["game_monitor"] = DC.keys(desk_one())[0]                                   # the 1080p, on purpose
        self.ensure(desk_one())
        self.assertIsNone(self.pref())                                                    # it is device 0: the game's own question already gets it
        self.ensure(desk_renumbered())                                                    # the 1080p is now device 1
        self.assertEqual(self.pref(), "1")
        self.assertEqual(self.s["game_monitor"], DC.keys(desk_one())[0])                  # the choice itself never changes

    def test_two_identical_models_are_told_apart_by_their_order(self):
        twins = [dev(0, 2560, 1440, A), dev(1, 2560, 1440, A, primary=True)]
        k = DC.keys(twins)
        self.assertEqual(sorted(k.values()), [A, A + "#2"])
        self.s["game_monitor"] = k[0]
        self.ensure(twins)
        self.assertIsNone(self.pref())                                                    # device 0 needs no hook
        self.s["game_monitor"] = k[1]
        self.ensure(twins)
        self.assertEqual(self.pref(), "1")

    def test_identical_models_with_serial_numbers_keep_their_identity_when_windows_swaps_their_order(self):
        def twins(first, second):
            d0 = dev(0, 2560, 1440, A, primary=True); d0["serial"] = first
            d1 = dev(1, 2560, 1440, A); d1["serial"] = second
            return [d0, d1]
        before = twins("SN-LEFT", "SN-RIGHT")
        k = DC.keys(before)
        self.assertEqual(sorted(k.values()), [A + "~SN-LEFT", A + "~SN-RIGHT"])
        self.s["game_monitor"] = A + "~SN-RIGHT"
        self.ensure(before)
        self.assertEqual(self.pref(), "1")                                                # SN-RIGHT is device 1 now ...
        swapped = twins("SN-RIGHT", "SN-LEFT")                                            # ... and Windows swaps the two
        self.ensure(swapped)
        self.assertEqual(self.pref(), "0")                                                # it is device 0 now: the file follows
        self.assertEqual(self.s["game_monitor"], A + "~SN-RIGHT")

    def test_identical_models_without_usable_serials_fall_back_to_their_order(self):
        for serials in (("", ""), ("SAME", "SAME")):
            d0 = dev(0, 2560, 1440, A, primary=True); d0["serial"] = serials[0]
            d1 = dev(1, 2560, 1440, A); d1["serial"] = serials[1]
            self.assertEqual(sorted(DC.keys([d0, d1]).values()), [A, A + "#2"])

    def test_a_choice_stored_by_order_before_serials_were_read_still_finds_its_monitor(self):
        d0 = dev(0, 2560, 1440, A, primary=True); d0["serial"] = "X1"
        d1 = dev(1, 2560, 1440, A); d1["serial"] = "X2"
        got, missing = DC.resolve([d0, d1], A + "#2")
        self.assertEqual((got["index"], missing), (1, False))

    def test_the_serial_is_read_from_the_edid(self):
        edid = bytearray(128)
        edid[12:16] = (0x1234).to_bytes(4, "little")
        self.assertEqual(DC._serial_from_edid(bytes(edid)), "00001234")
        edid[72:90] = b"\x00\x00\x00\xff\x00ABC123\n       "
        self.assertEqual(DC._serial_from_edid(bytes(edid)), "ABC123")                    # the text descriptor wins
        self.assertEqual(DC._serial_from_edid(b"short"), "")

    def test_a_disconnected_choice_falls_back_to_the_main_display_without_being_forgotten_and_returns_with_the_monitor(self):
        self.s["game_monitor"] = DC.keys(desk_one())[0]                                   # the 1080p
        self.ensure(desk_one())
        self.assertIsNone(self.pref())                                                    # the 1080p is device 0
        unplugged = [dev(0, 3440, 1440, A, primary=True), dev(1, 1080, 1920, C, widest=1920)]
        notes = self.ensure(unplugged)
        self.assertEqual(self.s["game_monitor"], DC.keys(desk_one())[0])                  # remembered
        self.assertTrue(any("not connected" in n for n in notes), notes)
        self.assertIsNone(self.pref())                                                    # the main display is device 0 now
        self.ensure(desk_one())                                                           # reconnected
        self.assertIsNone(self.pref())                                                    # the 1080p again, device 0
        self.ensure(desk_renumbered())
        self.assertEqual(self.pref(), "1")                                                # and followed to its new number

    def test_a_single_remaining_monitor_is_safe(self):
        self.ensure(desk_one())
        self.assertEqual(self.ensure([dev(0, 3440, 1440, A, primary=True)]), [])
        self.assertEqual(self.pref(), "1")                                                # untouched: with one monitor the hook is moot


class TestTheChoice(Folder):
    def test_with_no_choice_the_main_display_is_used_and_nothing_is_stored(self):
        self.ensure(desk_one())
        self.assertEqual(self.s.get("game_monitor", ""), "")
        d, missing = DC.resolve(desk_one(), "")
        self.assertEqual((d["hw"], missing), (A, False))

    def test_an_existing_hand_set_secondary_choice_is_adopted_once_and_then_followed(self):
        shutil.copyfile(DC.component_path(), os.path.join(self.d, DC.MOD_DLL))
        self.put(DC.PREFERRED_FILE, "0")                                                  # they pointed it at the 1080p themselves
        notes = self.ensure(desk_one())
        self.assertEqual(self.s["game_monitor"], DC.keys(desk_one())[0])
        self.assertTrue(any("Kept your choice" in n for n in notes), notes)
        self.ensure(desk_renumbered())
        self.assertEqual(self.pref(), "1")                                                # followed, not frozen at "0"

    def test_an_existing_number_naming_the_main_display_is_not_a_secondary_choice(self):
        shutil.copyfile(DC.component_path(), os.path.join(self.d, DC.MOD_DLL))
        self.put(DC.PREFERRED_FILE, "1")
        self.ensure(desk_one())
        self.assertEqual(self.s.get("game_monitor", ""), "")
        self.ensure(desk_renumbered())
        self.assertEqual(self.pref(), "0")                                                # the main display, wherever it is numbered

    def test_the_off_switch_leaves_every_file_alone(self):
        self.s["display_compat"] = False
        self.put(DC.PREFERRED_FILE, "5")
        self.assertEqual(self.ensure(desk_one()), [])
        self.assertEqual(self.pref(), "5")
        self.assertFalse(os.path.exists(os.path.join(self.d, DC.MOD_DLL)))

    def test_switching_management_off_keeps_the_choice_the_files_and_the_component_and_switching_on_resumes(self):
        key = DC.keys(desk_one())[2]                                                      # a deliberate secondary choice
        self.s["game_monitor"] = key
        self.ensure(desk_one())
        before = (self.pref(), open(os.path.join(self.d, DC.MOD_DLL), "rb").read(), open(os.path.join(self.d, "dlls.txt")).read())
        self.s["display_compat"] = False
        self.assertEqual(self.ensure(desk_renumbered()), [])                              # Windows renumbers while it is off
        after = (self.pref(), open(os.path.join(self.d, DC.MOD_DLL), "rb").read(), open(os.path.join(self.d, "dlls.txt")).read())
        self.assertEqual(before, after)                                                   # nothing rewritten, nothing removed
        self.assertEqual(self.s["game_monitor"], key)                                    # the choice is still remembered
        self.s["display_compat"] = True
        self.ensure(desk_renumbered())
        self.assertEqual(self.pref(), str(DC.resolve(desk_renumbered(), key)[0]["index"]))   # and is followed again

    def test_the_options_for_settings_name_the_main_display_and_every_connected_monitor(self):
        opts = DC.options(desk_one())
        self.assertEqual(opts[0]["id"], "")
        self.assertEqual(len(opts), 1 + 3)                                                # the unplugged one is not offered
        self.assertTrue(any("3440x1440" in o["label"] and "main" in o["label"] for o in opts))

    def test_settings_control_choices(self):
        from equpdater.core.settings_service import GeneralService
        from unittest import mock
        DC = sys.modules["equpdater.core.display_compat"]                  # the live module (other tests reload modules)
        svc = GeneralService.__new__(GeneralService)
        svc.settings = self.s
        with mock.patch.object(DC, "devices", return_value=desk_one()):
            ch = svc.monitor_choices()
            self.assertEqual([c["id"] for c in ch][0], "")
            self.assertEqual(ch[-1]["id"], "off")
            self.assertEqual(svc.monitor_current(), "")
            svc.set_monitor(DC.keys(desk_one())[0])
            self.assertEqual((svc.monitor_current(), self.s["display_compat"]), (DC.keys(desk_one())[0], True))
            svc.set_monitor("off")
            self.assertEqual((svc.monitor_current(), self.s["display_compat"]), ("off", False))
            svc.set_monitor("")
            self.assertEqual((svc.monitor_current(), self.s["display_compat"]), ("", True))
        with mock.patch.object(DC, "devices", return_value=[dev(0, 3440, 1440, A, primary=True)]):
            self.assertEqual(svc.monitor_choices(), [])                                   # one monitor: nothing to choose


class TestLaunchMethods(Folder):
    def test_a_direct_wow_exe_launch_cannot_load_the_hook_and_says_so_without_installing_anything(self):
        notes = self.ensure(desk_one(), loader=False)
        self.assertEqual(len(notes), 1)
        self.assertIn("VanillaFixes", notes[0])
        self.assertEqual(os.listdir(self.d), [])

    def test_the_check_runs_in_the_launch_pipeline_after_the_launch_method_is_known(self):
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater", "core", "launch_ops.py"), encoding="utf-8").read()
        i, j, k = src.index("exe_lbl = self._launch_target"), src.index("display_compat.ensure"), src.index("spawn_detached")
        self.assertLess(i, j)
        self.assertLess(j, k)
        self.assertIn("loader=(exe_lbl == platforms.LOADER_EXE)", src)

    def test_a_failure_never_stops_a_launch(self):
        self.put(DC.PREFERRED_FILE, "junk")
        os.chmod(os.path.join(self.d, DC.PREFERRED_FILE), 0o444)
        try:
            notes = self.ensure(desk_one())
        finally:
            os.chmod(os.path.join(self.d, DC.PREFERRED_FILE), 0o644)
        self.assertTrue(notes)                                                            # reported, not raised

    def test_other_graphics_files_are_never_touched(self):
        for name, data in (("Config.wtf", 'SET gxResolution "3440x1440"\n'), ("dxvk.conf", "d3d9.maxFrameLatency = 3\n"), ("ReShade.ini", "x=1\n"), ("d3d9.dll", "dxvk")):
            self.put(name, data)
        self.ensure(desk_one())
        for name, data in (("Config.wtf", 'SET gxResolution "3440x1440"\n'), ("dxvk.conf", "d3d9.maxFrameLatency = 3\n"), ("ReShade.ini", "x=1\n"), ("d3d9.dll", "dxvk")):
            self.assertEqual(open(os.path.join(self.d, name)).read(), data, name)


@unittest.skipUnless(WIN, "reads this PC's displays")
class TestThisPc(unittest.TestCase):
    def test_the_device_list_has_windows_numbering_one_main_display_and_a_persistent_id(self):
        devs = DC.devices()
        self.assertTrue(devs)
        self.assertEqual([d["index"] for d in devs], list(range(len(devs))))
        self.assertEqual(sum(1 for d in devs if d["attached"] and d["primary"]), 1)
        for d in devs:
            if d["attached"]:
                self.assertGreater(d["widest"], 0)
                self.assertTrue(d["hw"], d)
        keys = DC.keys(devs)
        self.assertEqual(len(set(keys.values())), len(keys))                              # unique, so a choice names one monitor

    @unittest.skipUnless(os.environ.get("EQU3_TEST_REAL_DISPLAY") == "1", "set EQU3_TEST_REAL_DISPLAY=1: loads the real hook into a 32-bit process")
    def test_the_bundled_hook_answers_the_games_first_question_with_the_chosen_monitor(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        devs = [d for d in DC.devices() if d["attached"]]
        if len(devs) < 2:
            self.skipTest("one monitor")
        game = tempfile.mkdtemp(prefix="equ-hook-")
        self.addCleanup(shutil.rmtree, game, True)
        shutil.copyfile(DC.component_path(), os.path.join(game, DC.MOD_DLL))
        ps = os.path.join(os.environ["WINDIR"], "SysWOW64", "WindowsPowerShell", "v1.0", "powershell.exe")
        for target in devs:
            open(os.path.join(game, DC.PREFERRED_FILE), "w").write(str(target["index"]))
            out = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(root, "tools", "qa", "vmm_probe.ps1"),
                                  "-dll", os.path.join(game, DC.MOD_DLL), "-dir", game], capture_output=True, text=True, timeout=60).stdout
            self.assertIn("after the mod  : device 0 = " + target["name"], out, target["name"])


if __name__ == "__main__":
    unittest.main()
