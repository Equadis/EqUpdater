"""The launcher-and-game lifecycle against a REAL simulated game process: a copy of the Python interpreter named WoW.exe in a
temporary folder (never the player's game, never a second WoW). Windows locks a running image, which is how EqUpdater tells that a
game is open, so these run on Windows; Linux asks the process list and is covered by the unit tests with a fake."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from equpdater.core import closeafter, gamewatch, presence_daemon as D


@unittest.skipUnless(os.name == "nt", "the image lock is a Windows behaviour")
class TestRealSimulatedGame(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-sim-game-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.exe = os.path.join(self.dir, "WoW.exe")
        shutil.copyfile(sys.executable, self.exe)
        self.procs = []
        self.addCleanup(self.kill_all)

    def kill_all(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            p.wait(10)

    def start_game(self, seconds=60):
        p = subprocess.Popen([self.exe, "-c", f"import time; time.sleep({seconds})"], cwd=self.dir,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p)
        return p

    def wait_until(self, fn, secs=15):
        end = time.time() + secs
        while time.time() < end:
            if fn():
                return True
            time.sleep(0.2)
        return False

    def test_the_game_is_seen_running_and_then_gone(self):
        self.assertFalse(gamewatch.game_running(self.dir))
        game = self.start_game()
        self.assertTrue(self.wait_until(lambda: gamewatch.game_running(self.dir)))
        game.kill()                                                          # a crash or a task-manager kill
        game.wait(10)
        self.assertTrue(self.wait_until(lambda: not gamewatch.game_running(self.dir)))

    def test_a_delayed_start_is_waited_for_and_a_launcher_that_hands_over_is_not_a_failure(self):
        """VanillaFixes.exe exits 0 at once; the game appears two seconds later."""
        stub = subprocess.Popen([sys.executable, "-c", "pass"])               # the loader: starts nothing itself here, exits 0
        self.procs.append(stub)
        threading_start = __import__("threading").Timer(2.0, self.start_game)
        threading_start.start()
        self.addCleanup(threading_start.cancel)
        how, _ = closeafter.wait_for_game(self.dir, stub, timeout=30, stable=1.0)
        self.assertEqual(how, closeafter.STARTED)

    def test_no_game_means_the_window_stays_open(self):
        how, _ = closeafter.wait_for_game(self.dir, None, timeout=3, stable=1.0)
        self.assertEqual(how, closeafter.NOT_SEEN)

    def test_a_launcher_that_fails_is_reported_at_once(self):
        bad = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(7)"])
        self.procs.append(bad)
        how, why = closeafter.wait_for_game(self.dir, bad, timeout=30, stable=1.0)
        self.assertEqual(how, closeafter.FAILED)
        self.assertIn("7", why)

    def test_handoff_starts_the_background_process_only_while_the_game_runs_and_never_touches_it(self):
        class Acct:
            state = "signed_in"

        settings = {"game_dir": self.dir}
        started = []
        game = self.start_game()
        self.assertTrue(self.wait_until(lambda: gamewatch.game_running(self.dir)))
        self.assertTrue(D.handoff(self.dir, mock.Mock(get=lambda k, d=None: settings.get(k, d)), Acct(),
                                  spawner=lambda data: started.append(data) or True))
        self.assertEqual(started, [self.dir])
        self.assertIsNone(game.poll(), "handing presence over must not end the game")
        game.kill()
        game.wait(10)
        self.assertTrue(self.wait_until(lambda: not gamewatch.game_running(self.dir)))
        self.assertFalse(D.handoff(self.dir, mock.Mock(get=lambda k, d=None: settings.get(k, d)), Acct(),
                                   spawner=lambda data: started.append("again") or True))
        self.assertEqual(started, [self.dir])                                 # nothing started for a closed game


class TestLocksAcrossProcesses(unittest.TestCase):
    def test_a_second_background_process_exits_at_once_while_one_runs_and_the_lock_goes_with_it(self):
        data = tempfile.mkdtemp(prefix="equ-lock-")
        self.addCleanup(shutil.rmtree, data, True)
        holder = subprocess.Popen([sys.executable, "-c",
                                   "import sys, time; sys.path.insert(0, %r); from equpdater.core.single import SingleInstance; "
                                   "l = SingleInstance(sys.argv[1], 'presence.lock'); assert l.acquire(wait=0.0); print('held', flush=True); time.sleep(60)"
                                   % os.path.dirname(os.path.dirname(os.path.abspath(__file__))), data],
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (holder.kill(), holder.wait(10)))
        self.assertEqual(holder.stdout.readline().strip(), "held")
        self.assertTrue(D.daemon_running(data))
        self.assertEqual(D.run(data, game_running=lambda g: True, launcher_open=lambda d: False), 0)   # a second one does nothing
        holder.kill()                                                       # the process dies without cleaning up
        holder.wait(10)
        end = time.time() + 10
        while time.time() < end and D.daemon_running(data):
            time.sleep(0.2)
        self.assertFalse(D.daemon_running(data), "the operating system must release the lock of a dead process")


@unittest.skipUnless(os.name == "nt", "console windows are a Windows matter")
class TestNoWindowEver(unittest.TestCase):
    def test_a_console_program_started_the_way_the_background_process_is_has_no_visible_window_and_neither_has_its_child(self):
        """The background process is started with a hidden console: a console program (python.exe here) must have no visible console
        window, and a console program it starts in turn must not flash one either."""
        child = ("import ctypes, subprocess, sys\n"
                 "k, u = ctypes.windll.kernel32, ctypes.windll.user32\n"
                 "h = k.GetConsoleWindow()\n"
                 "grand = subprocess.run([sys.executable, '-c', 'import ctypes; h = ctypes.windll.kernel32.GetConsoleWindow(); "
                 "print(int(bool(h and ctypes.windll.user32.IsWindowVisible(h))))'], capture_output=True, text=True).stdout.strip()\n"
                 "print(int(bool(h and u.IsWindowVisible(h))), grand)\n")
        p = subprocess.Popen([sys.executable, "-c", child], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, **D.windowless_kwargs(breakaway=False))      # (breakaway is refused inside some jobs, as here; spawn() retries without)
        out = p.communicate(timeout=60)[0].split()
        self.assertEqual(out, ["0", "0"], "a console window would be visible: " + repr(out))

    def test_the_daemon_leaves_a_log_for_troubleshooting(self):
        data = tempfile.mkdtemp(prefix="equ-log-")
        self.addCleanup(shutil.rmtree, data, True)
        env = dict(os.environ, EQU3_DATA_DIR=data, EQU3_SOCIAL_URL="http://127.0.0.1:9")
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        subprocess.run([sys.executable, os.path.join(root, "EqUpdater3.py"), "--presence-daemon"], cwd=root, env=env, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(os.path.join(data, "logs", D.LOG_NAME), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("started", text)
        self.assertIn("stopped", text)


class TestPackagedEntryPoint(unittest.TestCase):
    def test_the_frozen_entry_uses_the_data_folder_the_launcher_names(self):
        """EqUpdater3.exe --presence-daemon (the packaged form of the background process) must work in EQU3_DATA_DIR, not in the
        player's default folder: it ran in the default folder when the entry point forgot to pass it on."""
        data = tempfile.mkdtemp(prefix="equ-entry-")
        self.addCleanup(shutil.rmtree, data, True)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = dict(os.environ, EQU3_DATA_DIR=data, EQU3_SOCIAL_URL="http://127.0.0.1:9")
        subprocess.run([sys.executable, os.path.join(root, "EqUpdater3.py"), "--presence-daemon"], cwd=root, env=env, timeout=60,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertIn("presence.lock", os.listdir(data))


if __name__ == "__main__":
    unittest.main()
