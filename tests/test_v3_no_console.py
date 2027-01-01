"""No program EqUpdater starts may ever show a console window (a `ping -n 3 127.0.0.1` window appeared after an uninstall).

Cause: the uninstaller's self-delete started `cmd /c "ping ... & rd ..."` with DETACHED_PROCESS ("no console at all"), so every console program that
helper ran (ping) opened a console window of its own. Now the delay is PowerShell's own wait and sleep, started through ONE helper
(platforms.spawn_windowless / windowless_popen_kwargs: a hidden console that children inherit, SW_HIDE, never DETACHED_PROCESS)."""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from equpdater import installer3, platforms

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DETACHED, NO_WINDOW, SW_HIDE_FLAG = 0x00000008, 0x08000000, 0x1


class TestTheHelperRules(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_hidden_console_never_detached_and_hidden_window(self):
        kw = platforms.windowless_popen_kwargs(breakaway=True)
        self.assertTrue(kw["creationflags"] & NO_WINDOW)
        self.assertFalse(kw["creationflags"] & DETACHED, "DETACHED_PROCESS makes every console child open its own window")
        self.assertFalse(kw["creationflags"] & 0x00000010, "never CREATE_NEW_CONSOLE")
        self.assertTrue(kw["startupinfo"].dwFlags & SW_HIDE_FLAG)
        self.assertEqual(kw["startupinfo"].wShowWindow, 0)

    def test_nothing_is_added_off_windows(self):
        with mock.patch.object(platforms, "WINDOWS", False):
            self.assertEqual(platforms.windowless_popen_kwargs(), {})

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_a_job_that_forbids_breaking_away_is_retried_inside_it(self):
        calls = []

        def popen(argv, **kw):
            calls.append(kw["creationflags"])
            if len(calls) == 1:
                err = OSError(5, "Access is denied")
                err.winerror = 5
                raise err
            return "started"
        self.assertEqual(platforms.spawn_windowless(["x"], popen=popen), "started")
        self.assertTrue(calls[0] & 0x01000000)
        self.assertFalse(calls[1] & 0x01000000)
        self.assertTrue(calls[1] & NO_WINDOW)


class TestUninstallDelay(unittest.TestCase):
    def capture(self, path):
        got = {}

        def spawn(argv, **kw):
            got["argv"], got["kw"] = argv, kw
            return mock.Mock()
        installer3.deferred_delete(path, spawn=spawn)
        return got

    def test_the_delay_is_a_native_wait_in_powershell_not_ping_or_cmd(self):
        got = self.capture(r"C:\Users\x\AppData\Local\Programs\EqUpdater3")
        argv = got["argv"]
        text = " ".join(argv).lower()
        self.assertNotIn("ping", text)
        self.assertNotIn("cmd", os.path.basename(argv[0]).lower())
        self.assertNotIn("127.0.0.1", text)
        self.assertEqual(argv[0].lower(), "powershell.exe")
        self.assertIn("wait-process", text)                                         # waits for this program to end, by its process id
        self.assertIn("start-sleep", text)                                          # then a native sleep
        self.assertNotIn("EqUpdater3", " ".join(argv), "the path travels in the environment, not in the script text")
        self.assertEqual(got["kw"]["env"]["EQU_DELETE_PATH"], r"C:\Users\x\AppData\Local\Programs\EqUpdater3")
        self.assertEqual(got["kw"]["env"]["EQU_PARENT_PID"], str(os.getpid()))

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_it_is_started_without_a_window_and_not_detached(self):
        kw = self.capture(r"C:\x")["kw"]
        self.assertTrue(kw["creationflags"] & NO_WINDOW)
        self.assertFalse(kw["creationflags"] & DETACHED)
        self.assertTrue(kw["startupinfo"].dwFlags & SW_HIDE_FLAG)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_the_folder_really_goes_after_the_program_exits_and_no_console_window_appears(self):
        import ctypes
        import ctypes.wintypes as wt
        u32 = ctypes.windll.user32
        victim = tempfile.mkdtemp(prefix="equ-uninstall-")
        self.addCleanup(shutil.rmtree, victim, True)
        os.makedirs(os.path.join(victim, "_internal", "deep"))
        for rel in ("EqUpdater3.exe", os.path.join("_internal", "deep", "a.dll")):
            with open(os.path.join(victim, rel), "wb") as f:
                f.write(b"x" * 100)

        def consoles():
            out = set()
            cb = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

            def visit(h, _l):
                if u32.IsWindowVisible(h):
                    cls = ctypes.create_unicode_buffer(256)
                    u32.GetClassNameW(h, cls, 256)
                    if cls.value in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "PseudoConsoleWindow"):
                        out.add(h)
                return True
            u32.EnumWindows(cb(visit), 0)
            return out
        before = consoles()
        # a short-lived "uninstaller" process that asks for the deferred delete and exits
        code = ("import sys; sys.path.insert(0, %r); from equpdater import installer3; installer3.deferred_delete(%r)" % (ROOT, victim))
        subprocess.run([sys.executable, "-c", code], check=True, timeout=60, **platforms.windowless_popen_kwargs())
        seen_new, end = set(), time.time() + 40
        while time.time() < end and os.path.exists(victim):
            seen_new |= consoles() - before
            time.sleep(0.05)
        self.assertFalse(os.path.exists(victim), "the folder was not removed after the program exited")
        self.assertEqual(seen_new, set(), "a console window appeared while the folder was being removed")


class TestNothingElseCanOpenAConsole(unittest.TestCase):
    """Guards for the rest of the program."""

    def sources(self):
        for base, _dirs, files in os.walk(os.path.join(ROOT, "equpdater")):
            if "__pycache__" in base or os.sep + "locales" in base:
                continue
            for f in files:
                if f.endswith(".py"):
                    p = os.path.join(base, f)
                    yield os.path.relpath(p, ROOT), open(p, encoding="utf-8").read()

    def test_no_ping_delays_and_no_generated_scripts(self):
        for name, text in self.sources():
            tree = ast.parse(text)
            docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))
                    and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                    self.assertIsNone(re.search(r"\bping\s+-n\b", n.value), name)
                    self.assertIsNone(re.search(r"cmd(\.exe)?\s+/c\s+.*\bping\b", n.value), name)

    def test_detached_process_is_only_for_the_game_itself(self):
        """DETACHED_PROCESS is right for a GUI program that must outlive us (the game); never for a helper that may run console programs."""
        for name, text in self.sources():
            code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#") and '"""' not in l)
            if "DETACHED_PROCESS" in code:
                self.assertEqual(name.replace("\\", "/"), "equpdater/platforms.py", name)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_the_installers_trial_run_and_the_restart_use_the_windowless_rules(self):
        seen = {}
        installer3.warm_cache(r"C:\x\EqUpdater3.exe", run=lambda argv, **kw: seen.update(kw) or mock.Mock(returncode=0))
        self.assertTrue(seen["creationflags"] & NO_WINDOW)
        self.assertFalse(seen["creationflags"] & DETACHED)
        try:
            from equpdater.qtui import main as qmain
        except ImportError:
            self.skipTest("no PySide6")
        got = {}
        with mock.patch("subprocess.Popen", lambda cmd, **kw: got.update(kw) or mock.Mock()):
            self.assertTrue(qmain.start_again())
        self.assertTrue(got["creationflags"] & NO_WINDOW)
        self.assertFalse(got["creationflags"] & DETACHED)
        self.assertNotIn("startupinfo", got)                  # "start hidden" would hide the new EqUpdater's own window


if __name__ == "__main__":
    unittest.main()
