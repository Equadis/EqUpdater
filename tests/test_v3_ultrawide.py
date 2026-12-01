"""Which monitor's resolutions the game is offered, and what EqUpdater does about it before every launch.

The WoW 1.12 client lists the modes of display device number 0 (EnumDisplayDevices). With several monitors that is not
necessarily the main one, so a 3440x1440 main monitor beside a 1920x1080 numbered first gets nothing above 1920x1080.
VanillaMultiMonitorFix answers that call with the monitor named in VMMFix_preferred_monitor.txt. EqUpdater checks that file
(and whether the mod is there) before the game starts, writes it only when it is missing, unreadable or names a display that
is not attached, and never touches a valid choice. docs/v3/ULTRAWIDE.md has the measurements."""

import os
import shutil
import sys
import tempfile
import unittest

from equpdater.core import display_compat as DC
from equpdater.core import mods, tweaks

WIN = sys.platform == "win32"


def dev(index, w, h, widest=None, primary=False, attached=True, gpu="GPU A"):
    return {"index": index, "name": "\\\\.\\DISPLAY%d" % (index + 2), "gpu": gpu, "attached": attached, "primary": primary,
            "width": w if attached else 0, "height": h if attached else 0, "widest": (widest or w) if attached else 0}


# the desk this was found on: Windows numbers the 1080p first, the 3440x1440 main monitor second
DESK = [dev(0, 1920, 1080), dev(1, 3440, 1440, primary=True), dev(2, 1080, 1920, widest=1920), dev(3, 0, 0, attached=False)]


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="equ-dc-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def mod(self, installed=True, listed=True, preferred=None):
        if installed:
            open(os.path.join(self.d, DC.MOD_DLL), "wb").write(b"MZ")
        with open(os.path.join(self.d, "dlls.txt"), "w") as f:
            f.write("ClassicAPI.dll\n" + (DC.MOD_DLL + "\n" if listed else ""))
        if preferred is not None:
            with open(os.path.join(self.d, DC.PREFERRED_FILE), "w") as f:
                f.write(preferred)

    def pref(self):
        p = os.path.join(self.d, DC.PREFERRED_FILE)
        return open(p).read() if os.path.exists(p) else None


class TestEveryKindOfDesk(Folder):
    """16:9, 21:9 and 32:9, alone and together, with and without the mod."""

    def test_a_single_monitor_of_any_shape_needs_nothing_and_nothing_is_written(self):
        for w, h in ((1920, 1080), (2560, 1440), (2560, 1080), (3440, 1440), (5120, 1440)):
            self.mod(installed=True, preferred=None)
            self.assertEqual(DC.analyse(self.d, [dev(0, w, h, primary=True)])["verdict"], "single", (w, h))
            self.assertEqual(DC.ensure(self.d, [dev(0, w, h, primary=True)]), [])
            self.assertIsNone(self.pref(), (w, h))                                       # not even created

    def test_the_main_monitor_numbered_first_needs_nothing(self):
        desk = [dev(0, 3440, 1440, primary=True), dev(1, 1920, 1080)]
        self.mod(installed=False)
        self.assertEqual(DC.analyse(self.d, desk)["verdict"], "ok")
        self.assertFalse(DC.analyse(self.d, desk)["affected"])
        self.assertEqual(DC.ensure(self.d, desk), [])

    def test_the_affected_desk_with_a_correct_setting_is_left_alone(self):
        self.mod(preferred="1")
        a = DC.analyse(self.d, DESK)
        self.assertEqual((a["verdict"], a["game_asks"], a["game_gets_widest"]), ("ok", "\\\\.\\DISPLAY3", 3440))
        self.assertEqual(DC.ensure(self.d, DESK), [])
        self.assertEqual(self.pref(), "1")

    def test_a_32_9_main_monitor_beside_21_9_and_16_9(self):
        desk = [dev(0, 1920, 1080), dev(1, 3440, 1440), dev(2, 5120, 1440, primary=True)]
        self.mod(preferred="x")
        notes = DC.ensure(self.d, desk)
        self.assertEqual(self.pref(), "2")                                               # the 5120x1440 main display
        self.assertEqual(len(notes), 1)
        self.assertIn("5120x1440", notes[0])

    def test_without_the_mod_an_affected_player_is_told_once_per_launch_and_nothing_is_installed(self):
        self.mod(installed=False)
        notes = DC.ensure(self.d, DESK)
        self.assertEqual(DC.analyse(self.d, DESK)["verdict"], "needs_mod")
        self.assertEqual(len(notes), 1)
        self.assertIn("VanillaMultiMonitorFix", notes[0])
        self.assertEqual(sorted(os.listdir(self.d)), ["dlls.txt"])                       # nothing written, nothing installed

    def test_a_mod_that_is_installed_but_not_loaded_counts_as_absent(self):
        self.mod(installed=True, listed=False, preferred="1")
        self.assertEqual(DC.analyse(self.d, DESK)["verdict"], "needs_mod")


class TestTheStaleSetting(Folder):
    """Windows renumbers displays; the number in the file stops naming the monitor it did."""

    def test_missing_unreadable_and_out_of_range_settings_are_repaired_to_the_main_display(self):
        for label, text in (("missing", None), ("empty", ""), ("words", "main"), ("too big", "9"), ("negative", "-1"), ("not attached", "3")):
            with self.subTest(label):
                shutil.rmtree(self.d, True)
                os.makedirs(self.d)
                self.mod(preferred=text)
                notes = DC.ensure(self.d, DESK)
                self.assertEqual(self.pref(), "1", label)
                self.assertEqual(len(notes), 1, label)
                self.assertIn("main display", notes[0])

    def test_a_valid_choice_of_a_smaller_monitor_is_never_overwritten(self):
        self.mod(preferred="0")                                                         # the 1080p: maybe on purpose
        notes = DC.ensure(self.d, DESK)
        self.assertEqual(self.pref(), "0")
        self.assertEqual(DC.analyse(self.d, DESK)["verdict"], "smaller_monitor_chosen")
        self.assertEqual(len(notes), 1)
        self.assertIn("change the number", notes[0])

    def test_repeated_launches_are_idempotent(self):
        self.mod(preferred="junk")
        DC.ensure(self.d, DESK)
        path = os.path.join(self.d, DC.PREFERRED_FILE)
        first, mtime = open(path).read(), os.path.getmtime(path)
        for _ in range(5):
            self.assertEqual(DC.ensure(self.d, DESK), [])                               # quiet once it is right
        self.assertEqual((open(path).read(), os.path.getmtime(path)), (first, mtime))   # and not even rewritten
        self.assertEqual(first, "1")                                                    # one number, no duplicate lines

    def test_several_graphics_cards_use_the_same_numbering(self):
        desk = [dev(0, 1920, 1080, gpu="Integrated"), dev(1, 3440, 1440, primary=True, gpu="NVIDIA GeForce RTX 3080")]
        self.mod(preferred=None)
        DC.ensure(self.d, desk)
        self.assertEqual(self.pref(), "1")                                              # EnumDisplayDevices counts every card's outputs

    def test_nothing_else_in_the_game_folder_is_touched(self):
        for name, data in (("Config.wtf", 'SET gxResolution "3440x1440"\n'), ("dxvk.conf", "d3d9.maxFrameLatency = 3\n"), ("ReShade.ini", "x=1\n")):
            open(os.path.join(self.d, name), "w").write(data)
        self.mod(preferred="junk")
        DC.ensure(self.d, DESK)
        for name, data in (("Config.wtf", 'SET gxResolution "3440x1440"\n'), ("dxvk.conf", "d3d9.maxFrameLatency = 3\n"), ("ReShade.ini", "x=1\n")):
            self.assertEqual(open(os.path.join(self.d, name)).read(), data, name)

    def test_a_failure_never_stops_a_launch(self):
        self.mod(preferred="junk")
        os.chmod(os.path.join(self.d, DC.PREFERRED_FILE), 0o444)
        notes = DC.ensure(self.d, DESK)                                                  # a read-only file: reported, not raised
        self.assertTrue(notes)


class TestBeforeEveryLaunch(unittest.TestCase):
    def test_the_check_runs_in_the_launch_pipeline_before_the_game_starts(self):
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater", "core", "launch_ops.py"), encoding="utf-8").read()
        i, j = src.index("display_compat.ensure"), src.index("spawn_detached")
        self.assertLess(i, j)
        self.assertIn("Could not check the display setup before launch", src)


@unittest.skipUnless(WIN, "reads this PC's displays")
class TestThisPc(unittest.TestCase):
    def test_the_device_list_is_in_windows_numbering_with_one_main_display(self):
        devs = DC.devices()
        self.assertTrue(devs)
        self.assertEqual([d["index"] for d in devs], list(range(len(devs))))
        self.assertEqual(sum(1 for d in devs if d["attached"] and d["primary"]), 1)
        for d in devs:
            if d["attached"]:
                self.assertGreater(d["widest"], 0)

    @unittest.skipUnless(os.environ.get("EQU3_TEST_REAL_DISPLAY") == "1", "set EQU3_TEST_REAL_DISPLAY=1: loads the real mod into a 32-bit process")
    def test_the_real_mod_answers_the_games_first_question_with_the_chosen_monitor(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        game = os.environ.get("EQU3_TEST_GAME_DIR", r"D:\Octowow")
        if not os.path.isfile(os.path.join(game, DC.MOD_DLL)):
            self.skipTest("no VanillaMultiMonitorFix in " + game)
        ps = os.path.join(os.environ["WINDIR"], "SysWOW64", "WindowsPowerShell", "v1.0", "powershell.exe")
        out = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(root, "tools", "qa", "vmm_probe.ps1"),
                              "-dll", os.path.join(game, DC.MOD_DLL), "-dir", game], capture_output=True, text=True, timeout=60).stdout
        a = DC.analyse(game)
        self.assertIn("after the mod  : device 0 = " + a["game_asks"], out)


class TestDxvkConfIsMergedNotReplaced(unittest.TestCase):
    """dxvk.conf: the player's own lines and values survive every install, update and refresh."""

    def test_a_new_file_is_the_template(self):
        self.assertEqual(mods.merge_dxvk_conf(None), mods.DXVK_CONF_CONTENT)

    def test_the_players_own_lines_and_values_survive(self):
        mine = "# my settings\nd3d9.maxFrameLatency = 3\ndxvk.logLevel = info\nd3d9.dpiAware = True\nd3d9.forceRefreshRate = 144\n"
        out = mods.merge_dxvk_conf(mine)
        for line in mine.splitlines():
            self.assertIn(line, out.splitlines())
        self.assertNotIn("d3d9.dpiAware = False", out)
        self.assertEqual(out.count("d3d9.maxFrameLatency"), 1)
        self.assertIn("dxvk.numCompilerThreads = 2", out)

    def test_merging_twice_changes_nothing_and_a_real_file_is_not_rewritten(self):
        once = mods.merge_dxvk_conf("d3d9.maxFrameLatency = 3\n")
        self.assertEqual(mods.merge_dxvk_conf(once), once)
        d = tempfile.mkdtemp(prefix="equ-dxvkconf-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "dxvk.conf")
        open(path, "w").write("d3d9.maxFrameLatency = 3\n")
        live = sys.modules["equpdater.core.mods"]
        live._write_dxvk_conf(d)
        first, mtime = open(path).read(), os.path.getmtime(path)
        live._write_dxvk_conf(d)
        self.assertEqual((open(path).read(), os.path.getmtime(path)), (first, mtime))

    def test_no_resolution_or_adapter_option_is_ever_added(self):
        text = mods.merge_dxvk_conf("")
        for word in ("enumerateByDisplays", "forceAspectRatio", "forceRefreshRate", "modeCountCompatibility"):
            self.assertNotIn(word, text)


class TestConfigWtfKeepsTheDisplaySettings(unittest.TestCase):
    PLAYER = ('SET gxResolution "%s"\nSET gxWindow "%s"\nSET gxMaximize "%s"\nSET gxRefresh "144"\nSET uiScale "0.81"\n'
              'SET useUiScale "1"\nSET gxColorBits "24"\nSET specular "0"\nSET lastCharacterGuid "0xEE43"\nSET farClip "100"\n')

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="equ-wtf-")
        self.addCleanup(shutil.rmtree, self.d, True)
        os.makedirs(os.path.join(self.d, "WTF"))
        self.path = os.path.join(self.d, "WTF", "Config.wtf")

    def values(self):
        out = {}
        for line in open(self.path, encoding="utf-8"):
            p = line.split(None, 2)
            if len(p) == 3 and p[0].lower() == "set":
                out[p[1]] = p[2].strip().strip('"')
        return out

    def test_every_resolution_and_window_mode_the_player_chose_is_kept_when_the_game_is_repaired(self):
        for res in ("1920x1080", "2560x1080", "3440x1440", "5120x1440", "2560x1440"):
            for window, maximize in (("1", "1"), ("1", "0"), ("0", "0")):                # maximised, windowed, full screen
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(self.PLAYER % (res, window, maximize))
                tweaks.write_config_wtf(self.d, dict(tweaks.TWEAKS_DEFAULTS))
                v = self.values()
                self.assertEqual((v["gxResolution"], v["gxWindow"], v["gxMaximize"]), (res, window, maximize), (res, window, maximize))
                self.assertEqual((v["gxRefresh"], v["uiScale"], v["useUiScale"], v["specular"], v["lastCharacterGuid"]),
                                 ("144", "0.81", "1", "0", "0xEE43"))

    def test_only_the_tweak_values_change(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(self.PLAYER % ("3440x1440", "1", "1"))
        tweaks.write_config_wtf(self.d, {**tweaks.TWEAKS_DEFAULTS, "farClip": 777})
        self.assertEqual(self.values()["farClip"], "777")

    def test_a_fresh_install_still_gets_a_complete_file_for_this_display(self):
        tweaks.write_config_wtf(self.d, dict(tweaks.TWEAKS_DEFAULTS))
        v = self.values()
        for key in ("gxResolution", "gxWindow", "gxMaximize", "gxRefresh", "farClip", "FoV", "SoundMaxHardwareChannels"):
            self.assertIn(key, v)
        self.assertRegex(v["gxResolution"], r"^\d+x\d+$")

    def test_a_missing_default_is_added_without_touching_the_rest(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('SET gxResolution "5120x1440"\n')
        tweaks.write_config_wtf(self.d, dict(tweaks.TWEAKS_DEFAULTS))
        v = self.values()
        self.assertEqual(v["gxResolution"], "5120x1440")
        self.assertIn("farClip", v)

    def test_the_in_place_update_used_by_the_tweaks_page_still_keeps_everything(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(self.PLAYER % ("3440x1440", "1", "1"))
        tweaks.update_config_wtf(self.d, {**tweaks.TWEAKS_DEFAULTS, "farClip": 555})
        v = self.values()
        self.assertEqual((v["gxResolution"], v["farClip"]), ("3440x1440", "555"))


class TestTheDiagnosticsShowTheCause(Folder):
    def test_the_report_names_the_monitors_the_mod_and_its_setting(self):
        from equpdater import diagnostics
        self.mod(preferred="1")
        open(os.path.join(self.d, "d3d9.dll"), "wb").write(b"MZ" + b"d3d9.allowDirectBufferMapping" + b"\0" * 100)
        os.makedirs(os.path.join(self.d, "WTF"))
        open(os.path.join(self.d, "WTF", "Config.wtf"), "w").write('SET gxResolution "1920x1080"\nSET password "not-this"\n')
        r = diagnostics.display_report(self.d)
        self.assertEqual(r["vmmfix_preferred_monitor"], "1")
        self.assertIn("analysis", r)
        self.assertEqual(r["config_wtf"]["gxResolution"], "1920x1080")
        self.assertNotIn("password", str(r))

    def test_the_report_is_part_of_the_support_zip(self):
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater", "diagnostics.py"), encoding="utf-8").read()
        self.assertEqual(src.count("display-modes.json"), 2)


if __name__ == "__main__":
    unittest.main()
