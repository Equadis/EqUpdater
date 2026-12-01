"""Ultrawide resolutions: nothing EqUpdater writes may take them away, and the one case where the DXVK version changes what the
game is offered (several monitors, the main one the widest) is detected and handled without ever hardcoding a resolution.

The measured facts behind this (real 32-bit DXVK 3.1.1, 3.2 and Windows' own Direct3D 9 on a 3440x1440 + 1920x1080 +
1080x1920 desk) are in docs/v3/ULTRAWIDE.md; tools/qa/d3d9_modes.ps1 repeats the measurement on any PC."""

import os
import shutil
import sys
import tempfile
import unittest

from equpdater.core import displays, mods, tweaks

WIN = sys.platform == "win32"


def mon(w, h, primary=False, widest=None):
    return {"name": "\\\\.\\DISPLAY%d" % (w % 7), "primary": primary, "width": w, "height": h, "widest": widest or w,
            "widest_resolution": "%dx%d" % (widest or w, h), "modes": 100, "resolutions": 20}


class TestWhichDesksNeedOneAdapter(unittest.TestCase):
    """16:9, 21:9 and 32:9, alone and together."""

    def test_a_single_monitor_of_any_shape_needs_nothing(self):
        for w, h in ((1920, 1080), (2560, 1440), (2560, 1080), (3440, 1440), (5120, 1440), (3840, 1080)):
            self.assertFalse(displays.single_adapter_helps([mon(w, h, True)]), (w, h))

    def test_the_main_monitor_wider_than_the_others_does(self):
        self.assertTrue(displays.single_adapter_helps([mon(3440, 1440, True), mon(1920, 1080)]))                  # 21:9 + 16:9
        self.assertTrue(displays.single_adapter_helps([mon(5120, 1440, True), mon(1920, 1080), mon(1080, 1920, widest=1920)]))   # 32:9 + two
        self.assertTrue(displays.single_adapter_helps([mon(5120, 1440, True), mon(3440, 1440)]))                  # 32:9 + 21:9

    def test_equal_or_smaller_main_monitors_and_unknowns_do_not(self):
        self.assertFalse(displays.single_adapter_helps([mon(3440, 1440, True), mon(3440, 1440)]))
        self.assertFalse(displays.single_adapter_helps([mon(1920, 1080, True), mon(3440, 1440)]))                  # the other one is wider
        self.assertFalse(displays.single_adapter_helps([mon(3440, 1440), mon(1920, 1080)]))                       # no primary known
        self.assertFalse(displays.single_adapter_helps([]))
        self.assertFalse(displays.single_adapter_helps([mon(3440, 1440, True), dict(mon(1920, 1080), widest=0)])) # an unreadable one

    def test_the_label_is_a_name_never_a_choice(self):
        self.assertEqual([displays.aspect_name(*r) for r in ((1920, 1080), (2560, 1080), (3440, 1440), (5120, 1440), (1680, 1050), (1024, 768))],
                         ["16:9", "21:9", "21:9", "32:9", "16:10", "4:3"])

    @unittest.skipUnless(WIN, "asks Windows for this PC's displays")
    def test_the_real_displays_are_read_with_their_own_mode_lists(self):
        found = displays.query()
        self.assertTrue(found)
        self.assertEqual(sum(1 for d in found if d["primary"]), 1)
        for d in found:
            self.assertGreater(d["modes"], 0)
            self.assertGreaterEqual(d["resolutions"], 1)
            self.assertGreaterEqual(d["widest"], d["width"] if d["width"] <= d["widest"] else 0)               # the current mode is on its own list


class TestDxvkConfIsMergedNotReplaced(unittest.TestCase):
    DESK = [mon(3440, 1440, True), mon(1920, 1080)]
    ONE = [mon(3440, 1440, True)]

    def test_a_new_file_is_the_template_plus_the_option_only_when_it_helps(self):
        plain = mods.merge_dxvk_conf(None, self.ONE)
        self.assertEqual(plain, mods.DXVK_CONF_CONTENT)
        desk = mods.merge_dxvk_conf(None, self.DESK)
        self.assertTrue(desk.startswith(mods.DXVK_CONF_CONTENT))
        self.assertIn("d3d9.enumerateByDisplays = False", desk)

    def test_the_players_own_lines_and_values_survive(self):
        mine = "# my settings\nd3d9.maxFrameLatency = 3\ndxvk.logLevel = info\nd3d9.dpiAware = True\nd3d9.forceRefreshRate = 144\n"
        out = mods.merge_dxvk_conf(mine, self.ONE)
        for line in mine.splitlines():
            self.assertIn(line, out.splitlines())
        self.assertNotIn("d3d9.dpiAware = False", out)                                  # their True is not put back to False
        self.assertEqual(out.count("d3d9.maxFrameLatency"), 1)
        self.assertIn("dxvk.numCompilerThreads = 2", out)                               # an option they never set is added

    def test_their_own_choice_about_adapters_is_never_overridden_or_duplicated(self):
        for val in ("True", "False"):
            mine = "d3d9.enumerateByDisplays = %s\n" % val
            out = mods.merge_dxvk_conf(mine, self.DESK)
            self.assertEqual(out.count("enumerateByDisplays"), 1)
            self.assertIn("d3d9.enumerateByDisplays = %s" % val, out)

    def test_merging_twice_changes_nothing(self):
        once = mods.merge_dxvk_conf("d3d9.maxFrameLatency = 3\n", self.DESK)
        self.assertEqual(mods.merge_dxvk_conf(once, self.DESK), once)

    def test_writing_to_a_real_folder_keeps_the_file_and_is_quiet_when_nothing_changes(self):
        d = tempfile.mkdtemp(prefix="equ-dxvkconf-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "dxvk.conf")
        with open(path, "w", encoding="utf-8") as f:
            f.write("d3d9.maxFrameLatency = 3\n")
        from unittest import mock
        live_displays, live_mods = sys.modules["equpdater.core.displays"], sys.modules["equpdater.core.mods"]
        with mock.patch.object(live_displays, "query", return_value=self.DESK):
            live_mods._write_dxvk_conf(d)
            first = open(path, encoding="utf-8").read()
            mtime = os.path.getmtime(path)
            live_mods._write_dxvk_conf(d)
        self.assertIn("d3d9.maxFrameLatency = 3", first)
        self.assertIn("d3d9.enumerateByDisplays = False", first)
        self.assertEqual(open(path, encoding="utf-8").read(), first)
        self.assertEqual(os.path.getmtime(path), mtime)                                 # an unchanged file is not rewritten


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
            for window, maximize in (("1", "1"), ("1", "0"), ("0", "0")):                    # maximised, windowed, full screen
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(self.PLAYER % (res, window, maximize))
                tweaks.write_config_wtf(self.d, dict(tweaks.TWEAKS_DEFAULTS))                # what a repair / reconcile calls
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
        self.assertFalse(os.path.exists(self.path))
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
    """The support report names what decides the list: the monitors, the Direct3D 9 layer, the display settings, the mods."""

    def folder(self, dxvk=True, classicapi=True, conf=None, res="1920x1080"):
        d = tempfile.mkdtemp(prefix="equ-disp-")
        self.addCleanup(shutil.rmtree, d, True)
        if dxvk:
            with open(os.path.join(d, "d3d9.dll"), "wb") as f:
                f.write(b"MZ" + b"d3d9.allowDirectBufferMapping" + b"\0" * 200)
        if conf is not None:
            with open(os.path.join(d, "dxvk.conf"), "w") as f:
                f.write(conf)
        os.makedirs(os.path.join(d, "WTF"))
        with open(os.path.join(d, "WTF", "Config.wtf"), "w") as f:
            f.write('SET gxResolution "%s"\nSET gxWindow "1"\nSET password "not-this"\n' % res)
        with open(os.path.join(d, "dlls.txt"), "w") as f:
            f.write("VanillaMultiMonitorFix.dll\n" + ("ClassicAPI.dll\n" if classicapi else ""))
        return d

    def test_with_and_without_dxvk_and_classicapi(self):
        from equpdater import diagnostics
        for dxvk in (True, False):
            for api in (True, False):
                r = diagnostics.display_report(self.folder(dxvk, api, conf="d3d9.enumerateByDisplays = False\nd3d9.dpiAware = False\n"))
                self.assertEqual(r["d3d9_dll"]["kind"].startswith("DXVK"), dxvk, (dxvk, api))
                self.assertEqual("ClassicAPI.dll" in r["dlls_txt"], api, (dxvk, api))
                self.assertEqual(r["dxvk_conf"]["d3d9.enumerateByDisplays"], "False")
                self.assertEqual(r["config_wtf"]["gxResolution"], "1920x1080")
                self.assertNotIn("password", str(r))                                         # only the display lines are ever read
                self.assertIn("monitors", r)

    def test_the_report_is_part_of_the_support_zip(self):
        src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "equpdater", "diagnostics.py"), encoding="utf-8").read()
        self.assertEqual(src.count("display-modes.json"), 2)


@unittest.skipUnless(WIN and os.environ.get("EQU3_TEST_REAL_DISPLAY") == "1", "set EQU3_TEST_REAL_DISPLAY=1: needs a GPU and the 32-bit PowerShell")
class TestRealDirect3D(unittest.TestCase):
    def test_the_main_monitors_adapter_lists_its_widest_resolution_through_windows_own_direct3d9(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ps = os.path.join(os.environ["WINDIR"], "SysWOW64", "WindowsPowerShell", "v1.0", "powershell.exe")
        out = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(root, "tools", "qa", "d3d9_modes.ps1"),
                              "-dll", os.path.join(os.environ["WINDIR"], "SysWOW64", "d3d9.dll")], capture_output=True, text=True, timeout=90).stdout
        main = max((d for d in displays.query() if d["primary"]), key=lambda d: d["widest"])
        self.assertIn("adapter 0:", out)
        self.assertIn("widest %d" % main["widest"], out.split("adapter 1")[0])


if __name__ == "__main__":
    unittest.main()
