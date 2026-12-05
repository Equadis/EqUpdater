"""An instance started with an explicit EQU3_DATA_DIR must not read or write a real player's EqUpdater data.

The real record was the 2.x ``config.json`` in %LOCALAPPDATA%\\EqUpdater: the game folder is a shared record, and an isolated test run used to
change it. Each test below runs a fresh Python process whose real-looking data folder (LOCALAPPDATA, XDG_DATA_HOME, HOME) is a *canary*
folder holding sentinel files; afterwards the canary must be byte-for-byte what it was."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tree(path):
    out = {}
    for d, _dirs, files in os.walk(path):
        for f in files:
            p = os.path.join(d, f)
            out[os.path.relpath(p, path)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


class Canary(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.mkdtemp(prefix="equ-iso-")
        self.addCleanup(shutil.rmtree, self.box, True)
        self.local = os.path.join(self.box, "Local")
        self.real = os.path.join(self.local, "EqUpdater")
        os.makedirs(os.path.join(self.real, "v3"))
        self.sentinels = {
            os.path.join(self.real, "config.json"): json.dumps({"out_dir": "D:\\RealGame", "schema": 2, "launch_default": "VanillaFixes.exe"}).encode(),
            os.path.join(self.real, "v3", "settings.json"): json.dumps({"game_dir": "D:\\RealGame", "skin": "bubbles"}).encode(),
            os.path.join(self.real, "v3", "social.json"): json.dumps({"friends": [{"name": "Real"}]}).encode(),
        }
        for p, b in self.sentinels.items():
            open(p, "wb").write(b)
        self.before = tree(self.local)
        self.data = os.path.join(self.box, "isolated")

    def env(self, **extra):
        env = dict(os.environ, LOCALAPPDATA=self.local, APPDATA=self.local, XDG_DATA_HOME=self.local, HOME=self.box, USERPROFILE=self.box,
                   EQU3_DATA_DIR=self.data, EQU3_CREDSTORE="memory", QT_QPA_PLATFORM="offscreen", EQU3_OFFLINE="1", EQU3_NO_SETUP="1",
                   EQUPDATER_NO_LANGUAGE_PROMPT="1")
        for k in ("EQU3_ACCOUNTS_URL", "EQU3_SOCIAL_URL", "EQU3_PROFILE"):
            env.pop(k, None)
        env.update(extra)
        return env

    def run_py(self, code, env=None, timeout=180):
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env or self.env(), capture_output=True, text=True, timeout=timeout)

    def assertCanaryUntouched(self):
        self.assertEqual(tree(self.local), self.before, "something wrote into (or removed from) the real-looking data folder")


class TestPaths(Canary):
    def test_with_the_override_every_data_path_is_inside_it(self):
        r = self.run_py("""
import os, sys
sys.path.insert(0, %r)
from equpdater import branding, config
from equpdater.core import settings, oplock, tweaks
paths = [branding.app_data_dir(), config.CONFIG_FILE, config.BACKUP_DIR, settings.data_dir(), tweaks.PRISTINE_WOW_PATH, *branding.legacy_app_data_dirs()]
print("\\n".join(paths))
""" % ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        data = os.path.abspath(self.data)
        for p in r.stdout.split():
            self.assertTrue(os.path.abspath(p).startswith(data + os.sep) or os.path.abspath(p) == data, p)
        self.assertCanaryUntouched()

    def test_without_it_the_paths_are_the_normal_ones(self):
        env = self.env()
        env.pop("EQU3_DATA_DIR")
        r = self.run_py("import sys; sys.path.insert(0, %r)\nfrom equpdater import branding\nfrom equpdater.core import settings\nprint(branding.app_data_dir()); print(settings.data_dir()); print(repr(branding.profile()))" % ROOT, env=env)
        lines = r.stdout.splitlines()
        if os.name == "nt":
            self.assertEqual(os.path.normcase(lines[0]), os.path.normcase(self.real))
            self.assertEqual(os.path.normcase(lines[1]), os.path.normcase(os.path.join(self.real, "v3")))
        self.assertEqual(lines[2], "''")                                  # no profile suffix on a normal install

    def test_the_credential_profile_follows_the_folder_unless_named(self):
        code = "import sys; sys.path.insert(0, %r)\nfrom equpdater import branding\nprint(branding.profile())" % ROOT
        a = self.run_py(code).stdout.strip()
        b = self.run_py(code, env=self.env(EQU3_DATA_DIR=self.data + "2")).stdout.strip()
        c = self.run_py(code, env=self.env(EQU3_PROFILE="mine")).stdout.strip()
        self.assertTrue(a and b and a != b, (a, b))                       # two isolated folders never share a stored session
        self.assertEqual(c, "mine")


class TestNothingReal(Canary):
    def test_changing_the_game_folder_and_the_launch_choice_writes_only_inside_the_override(self):
        r = self.run_py("""
import os, sys
sys.path.insert(0, %r)
from equpdater.core import settings
from equpdater import config
s = settings.open_settings()
s.set("game_dir", r"D:\\Test\\Game")
s.set("launch_default", "WoW.exe")
s.flush()
config.update_config(lambda c: c.__setitem__("mods", {"x": 1}))
from equpdater.core import oplock
print(config.CONFIG_FILE)
""" % ROOT)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertCanaryUntouched()
        written = json.load(open(os.path.join(self.data, "shared", "config.json"), encoding="utf-8"))
        self.assertEqual(written["out_dir"], r"D:\Test\Game")             # the shared record went to the isolated copy

    def test_a_fresh_isolated_instance_does_not_inherit_the_real_game_folder(self):
        r = self.run_py("import sys; sys.path.insert(0, %r)\nfrom equpdater.core import settings\ns = settings.open_settings()\nprint(s.get('game_dir'))" % ROOT)
        self.assertNotIn("RealGame", r.stdout)
        self.assertCanaryUntouched()

    def test_the_whole_interface_started_headless_leaves_the_real_folder_alone(self):
        try:
            import PySide6  # noqa: F401
        except ImportError:
            self.skipTest("no PySide6")
        r = self.run_py("import sys; sys.path.insert(0, %r)\nfrom equpdater.qtui.main import run\nsys.exit(run())" % ROOT,
                        env=self.env(EQU3_EXIT_AFTER_MS="3000"), timeout=240)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])
        self.assertCanaryUntouched()
        self.assertTrue(os.path.isdir(self.data))

    def test_the_background_process_started_with_the_override_stays_inside_it(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "EqUpdater3.py"), "--presence-daemon"], cwd=ROOT, env=self.env(EQU3_SOCIAL_URL="http://127.0.0.1:9"),
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        self.assertCanaryUntouched()
        self.assertIn("presence.lock", os.listdir(self.data))


class TestLegacyMigrationStillWorks(Canary):
    def legacy(self, **env):
        from equpdater import branding
        old = os.path.join(self.local, branding.LEGACY_APP_DIRS[0])
        os.makedirs(old)
        cfg = os.path.join(old, "config.json")
        open(cfg, "w", encoding="utf-8").write(json.dumps({"out_dir": "D:\OldGame"}))
        self.before = tree(self.local)
        return cfg

    def find(self, env):
        r = self.run_py("import sys; sys.path.insert(0, %r)" % ROOT + chr(10) + "from equpdater import config" + chr(10) + "print(config.find_legacy_config())", env=env)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])
        return r.stdout.strip()

    def test_without_the_override_an_old_products_config_is_still_found_and_only_read(self):
        cfg = self.legacy()
        env = self.env()
        env.pop("EQU3_DATA_DIR")
        self.assertEqual(os.path.normcase(self.find(env)), os.path.normcase(cfg))
        self.assertCanaryUntouched()

    def test_with_the_override_the_real_old_config_is_not_looked_at(self):
        self.legacy()
        self.assertEqual(self.find(self.env()), "None")                   # an isolated instance does not import from the real machine
        self.assertCanaryUntouched()


if __name__ == "__main__":
    unittest.main()
