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

from equpdater.core import mods, tweaks

WIN = sys.platform == "win32"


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


class TestTheDiagnosticsShowTheCause(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="equ-dc-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def mod(self, preferred):
        open(os.path.join(self.d, "VanillaMultiMonitorFix.dll"), "wb").write(b"MZ")
        open(os.path.join(self.d, "dlls.txt"), "w").write("VanillaMultiMonitorFix.dll\n")
        open(os.path.join(self.d, "VMMFix_preferred_monitor.txt"), "w").write(preferred)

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
