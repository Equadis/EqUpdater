"""The background presence process: it starts only when there is something to report, never twice, hands over to the
launcher, stops with the game, honours sign-out and Invisible, and never imports Qt. Real file locks and, for the
end-to-end cases, a real local social server and real WebSocket connections; the game is simulated by a function (a
running WoW.exe cannot be a test fixture)."""

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from equpdater.core import presence_daemon as D
from equpdater.core.single import SingleInstance
from tests.social_harness import Client, PythonBackend, SimActivity, Settings, wait_for
from tests.social_scenarios import uname


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-daemon-")
        self.addCleanup(shutil.rmtree, self.dir, True)


class TestLocks(Folder):
    def test_a_second_daemon_does_not_start_while_one_runs(self):
        first = SingleInstance(self.dir, D.LOCK_NAME)
        self.assertTrue(first.acquire(wait=0.0))
        try:
            self.assertTrue(D.daemon_running(self.dir))
            self.assertEqual(D.run(self.dir, stack=object()), 0)                  # returns at once: never a second one
        finally:
            first.release()
        self.assertFalse(D.daemon_running(self.dir))

    def test_the_launcher_window_is_seen_through_its_own_lock(self):
        self.assertFalse(D.launcher_running(self.dir))
        launcher = SingleInstance(self.dir)
        self.assertTrue(launcher.acquire(wait=0.0))
        try:
            self.assertTrue(D.launcher_running(self.dir))
        finally:
            launcher.release()
        self.assertFalse(D.launcher_running(self.dir))


class TestHandoff(Folder):
    account = staticmethod(lambda state: mock.Mock(state=state))

    def test_it_starts_only_for_a_signed_in_player_with_a_running_game(self):
        settings = Settings({"game_dir": "C:/g"})
        started = []
        spawn = lambda d: started.append(d) or True                                   # noqa: E731
        self.assertTrue(D.handoff(self.dir, settings, self.account("signed_in"), game_running=lambda g: True, spawner=spawn))
        self.assertFalse(D.handoff(self.dir, settings, self.account("signed_out"), game_running=lambda g: True, spawner=spawn))
        self.assertFalse(D.handoff(self.dir, settings, self.account("signed_in"), game_running=lambda g: False, spawner=spawn))
        self.assertFalse(D.handoff(self.dir, settings, None, game_running=lambda g: True, spawner=spawn))
        self.assertEqual(started, [self.dir])

    def test_spawn_is_detached_without_a_window_and_never_a_second_time(self):
        calls = []
        popen = lambda cmd, **kw: calls.append((cmd, kw))                             # noqa: E731
        self.assertTrue(D.spawn(self.dir, popen=popen))
        cmd, kw = calls[0]
        self.assertIn("presence_daemon", " ".join(cmd) + " " + " ".join(cmd))
        self.assertEqual(kw["env"]["EQU3_DATA_DIR"], self.dir)                       # an unusual folder is named
        self.assertEqual(kw["env"][D.HANDOFF_ENV], "1")                               # the closing launcher asks it to connect at once
        if os.name == "nt":
            self.assertTrue(kw["creationflags"] & 0x08000000)                         # CREATE_NO_WINDOW: a hidden console for anything it starts
            self.assertFalse(kw["creationflags"] & 0x00000010)                        # never CREATE_NEW_CONSOLE
            self.assertTrue(kw["creationflags"] & 0x00000200)                         # its own process group
            self.assertTrue(kw["startupinfo"].dwFlags & 0x1)                          # STARTF_USESHOWWINDOW ...
            self.assertEqual(kw["startupinfo"].wShowWindow, 0)                        # ... SW_HIDE: no window even if it makes one
        running = SingleInstance(self.dir, D.LOCK_NAME)
        running.acquire(wait=0.0)
        try:
            self.assertFalse(D.spawn(self.dir, popen=popen))                          # one is running: no duplicate process
        finally:
            running.release()
        self.assertEqual(len(calls), 1)

    @unittest.skipUnless(os.name == "nt", "job objects are Windows")
    def test_a_job_that_forbids_breaking_away_does_not_stop_the_background_process_starting(self):
        calls = []

        def popen(cmd, **kw):
            calls.append(kw["creationflags"])
            if len(calls) == 1:
                err = OSError(5, "Access is denied")
                err.winerror = 5
                raise err
        self.assertTrue(D.spawn(self.dir, popen=popen))
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[0] & 0x01000000)                                        # first with CREATE_BREAKAWAY_FROM_JOB
        self.assertFalse(calls[1] & 0x01000000)                                       # then without
        self.assertTrue(calls[1] & 0x08000000)                                        # still with no window

    def test_the_closing_launcher_waits_for_the_background_connection_and_not_forever(self):
        marker = os.path.join(self.dir, D.CONNECTED)
        clock = {"t": 0.0}

        def sleep(sec):
            clock["t"] += sec
            if clock["t"] >= 1.0 and not os.path.exists(marker):
                open(marker, "w").close()                                             # the daemon says it is connected after about a second
        self.assertTrue(D.wait_connected(self.dir, timeout=4.0, sleep=sleep, clock=lambda: clock["t"]))
        os.remove(marker)
        clock["t"] = 0.0
        self.assertFalse(D.wait_connected(self.dir, timeout=0.5, sleep=lambda s: clock.__setitem__("t", clock["t"] + s), clock=lambda: clock["t"]))

    def test_a_packaged_build_starts_itself_with_the_flag_and_a_development_run_starts_the_module(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            self.assertEqual(D.command()[1:], ["--presence-daemon"])
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(D.command()[-2:], ["-m", "equpdater.core.presence_daemon"])


class TestNoGui(unittest.TestCase):
    def test_importing_the_daemon_and_everything_it_builds_loads_no_qt(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = ("import sys; sys.path.insert(0, %r); import equpdater.core.presence_daemon as d; "
                "from equpdater.core import account, credstore, devsocial, presence, realms, friends, server, social_service, gamewatch; "
                "bad = [m for m in sys.modules if m.split('.')[0] in ('PySide6', 'PyQt5', 'PyQt6', 'tkinter')]; "
                "print(bad); sys.exit(1 if bad else 0)" % root)
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=root, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class TestEndToEnd(Folder):
    """A real server, a real launcher-side client as the friend, and the daemon's own stack on a second data folder."""

    @classmethod
    def setUpClass(cls):
        cls.backend = PythonBackend(ttl=30.0)

    @classmethod
    def tearDownClass(cls):
        cls.backend.stop()

    def make_stack(self, name, game=None):
        """The daemon's own stack, built the way ``presence_daemon.build`` builds it, over a fake credential store."""
        c = Client(self.backend)
        self.addCleanup(c.stop)
        self.assertTrue(c.login(name))
        c.provider.ensure_link(False)                                                 # the launcher closed: its link is gone
        sim = game or SimActivity(tempfile.mkdtemp(prefix="equ-sim-"))
        c.svc.activity_source = sim
        stack = (Settings({"game_dir": "C:/g", "own_status": "online"}), c.account, c.provider, c.svc, [])
        return c, sim, stack

    def watcher(self):
        a = Client(self.backend)
        self.addCleanup(a.stop)
        return a

    def test_the_game_keeps_the_player_in_game_after_the_launcher_closes_and_offline_when_it_ends(self):
        friend, name = self.watcher(), uname("fr")
        player = uname("pl")
        self.assertTrue(friend.login(name))
        c, sim, stack = self.make_stack(player)
        friend.befriend(c) if False else None
        friend.svc.add_friend(player)
        c.svc.answer_request(name, True)
        self.assertTrue(wait_for(lambda: friend.names() == [player], 6))
        sim.set("in_game", "nzoth")
        running = {"game": True}
        t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
            stack=stack, poll=0.1, game_running=lambda g: running["game"], launcher_open=lambda d: False), daemon=True)
        t.start()
        self.assertTrue(friend.sees(player, "In-game · N'Zoth", 8))                   # the daemon alone is reporting it
        sim.set("in_game", "yshaarj")
        self.assertTrue(friend.sees(player, "In-game · Y'Shaarj", 8))                 # realm changes follow
        running["game"] = False                                                       # WoW.exe closes
        t.join(10)
        self.assertFalse(t.is_alive(), "the daemon must end with the game")
        self.assertTrue(friend.sees(player, "Offline", 8))                            # launcher closed, game closed: Offline

    def test_invisible_stays_invisible_while_the_daemon_runs(self):
        friend, name = self.watcher(), uname("fr")
        player = uname("pl")
        self.assertTrue(friend.login(name))
        c, sim, stack = self.make_stack(player)
        friend.svc.add_friend(player)
        c.svc.answer_request(name, True)
        c.svc.set_status("invisible")
        sim.set("in_game", "nzoth")
        running = {"game": True}
        t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
            stack=stack, poll=0.1, game_running=lambda g: running["game"], launcher_open=lambda d: False), daemon=True)
        t.start()
        wait_for(lambda: c.link_up(), 6)
        self.assertFalse(friend.sees(player, "In-game · N'Zoth", 2.5))
        self.assertTrue(friend.line(player).startswith("Offline"))
        running["game"] = False
        t.join(10)

    def test_a_chosen_away_or_do_not_disturb_is_not_reset_while_the_game_runs(self):
        for chosen, shown in (("away", "Away"), ("dnd", "Do Not Disturb")):
            friend, name = self.watcher(), uname("fr")
            player = uname("pl")
            self.assertTrue(friend.login(name))
            c, sim, stack = self.make_stack(player)
            friend.svc.add_friend(player)
            c.svc.answer_request(name, True)
            c.svc.set_status(chosen)
            sim.set("in_game", "nzoth")
            running = {"game": True}
            t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
                stack=stack, poll=0.1, game_running=lambda g: running["game"], launcher_open=lambda d: False), daemon=True)
            t.start()
            self.assertTrue(wait_for(lambda: c.link_up(), 6), chosen)
            from equpdater.core import presence as P
            colour = P.COLOURS[P.AWAY if chosen == "away" else P.DND]
            self.assertTrue(wait_for(lambda: friend.dot(player) == colour, 8), chosen)   # the chosen status colours the dot
            self.assertTrue(friend.line(player).startswith(("Away", "DND")) and "N'Zoth" in friend.line(player), chosen)            # and the game is still reported
            running["game"] = False                                                   # the game crashes or is closed
            t.join(10)
            self.assertFalse(t.is_alive(), chosen)

    def test_the_handover_has_no_offline_gap_and_keeps_the_chosen_status(self):
        """The closing launcher's connection is replaced by the background process's: friends never see Offline in between."""
        import json
        import time
        friend, name = self.watcher(), uname("fr")
        player = uname("pl")
        self.assertTrue(friend.login(name))
        c, sim, stack = self.make_stack(player)
        friend.svc.add_friend(player)
        c.svc.answer_request(name, True)
        c.svc.set_status("dnd")
        sim.set("in_game", "nzoth")
        launcher_ws = c.raw_ws()                                                      # the launcher's own connection, still up
        launcher_ws.send_text(json.dumps({"t": "state", "status": "dnd", "activity": "in_game", "realm": "nzoth"}))
        self.assertTrue(friend.sees(player, "DND · N'Zoth", 8))
        from equpdater.core import presence as P
        seen, stop = [], threading.Event()

        def sampler():
            while not stop.is_set():
                ln = friend.line(player)
                if not seen or seen[-1][0] != ln:
                    seen.append((ln, friend.dot(player)))
                time.sleep(0.01)
        threading.Thread(target=sampler, daemon=True).start()
        open_for = {"n": 0}

        def launcher_open(_d):                                                        # the launcher is still shutting down for a moment
            open_for["n"] += 1
            return open_for["n"] < 6
        running = {"game": True}
        t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
            stack=stack, poll=0.1, sleep=lambda s: time.sleep(0.05), handoff=True,
            game_running=lambda g: running["game"], launcher_open=launcher_open), daemon=True)
        t.start()
        self.assertTrue(wait_for(lambda: os.path.exists(os.path.join(self.dir, D.CONNECTED)), 8))   # the closing launcher is told it may let go
        launcher_ws.close()                                                           # ... and does, after the daemon's connection replaced it
        time.sleep(2.0)
        stop.set()
        self.assertNotIn("Offline", [x[0] for x in seen], seen)                       # no gap
        self.assertEqual({x[1] for x in seen}, {P.COLOURS[P.DND]}, seen)              # the chosen status never changed
        self.assertTrue(friend.sees(player, "DND · N'Zoth", 4))
        running["game"] = False
        t.join(10)
        self.assertFalse(os.path.exists(os.path.join(self.dir, D.CONNECTED)))         # the marker goes with the process

    def test_a_slow_connection_is_not_called_connected_until_it_is_up(self):
        """The closing launcher lets go on the marker: written early, friends saw Offline between the two connections."""
        import time
        c, sim, stack = self.make_stack(uname("pl"))
        sim.set("in_game", "nzoth")
        real, gate = c.provider.connect, threading.Event()

        def slow(*a, **k):
            gate.wait(20)
            return real(*a, **k)
        c.provider.connect = slow
        running = {"game": True}
        t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
            stack=stack, poll=0.1, handoff=True, game_running=lambda g: running["game"], launcher_open=lambda d: False), daemon=True)
        t.start()
        time.sleep(1.5)
        marker = os.path.join(self.dir, D.CONNECTED)
        self.assertFalse(os.path.exists(marker))
        gate.set()
        self.assertTrue(wait_for(lambda: os.path.exists(marker), 8))
        self.assertTrue(c.link_up())
        running["game"] = False
        t.join(10)

    def test_reopening_the_launcher_ends_the_daemon_so_there_is_one_connection(self):
        c, sim, stack = self.make_stack(uname("pl"))
        launcher = {"open": False}
        t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
            stack=stack, poll=0.1, game_running=lambda g: True, launcher_open=lambda d: launcher["open"]), daemon=True)
        t.start()
        self.assertTrue(wait_for(lambda: c.link_up(), 6))
        launcher["open"] = True                                                       # EqUpdater is opened again
        t.join(10)
        self.assertFalse(t.is_alive())
        self.assertFalse(c.link_up())                                                 # the daemon let go; the launcher connects

    def test_signed_out_reports_nothing_and_starts_nothing(self):
        c, sim, stack = self.make_stack(uname("pl"))
        c.account.sign_out()
        self.assertEqual(D.run(self.dir, stack=stack, poll=0.05, game_running=lambda g: True, launcher_open=lambda d: False), 0)
        self.assertFalse(c.link_up())

    def test_without_a_running_game_it_exits_at_once(self):
        c, sim, stack = self.make_stack(uname("pl"))
        self.assertEqual(D.run(self.dir, stack=stack, game_running=lambda g: False, launcher_open=lambda d: False), 0)
        self.assertFalse(c.link_up())

    def test_a_backend_outage_does_not_stop_it_and_it_reconnects(self):
        c, sim, stack = self.make_stack(uname("pl"))
        running = {"game": True}
        t = threading.Thread(target=D.run, args=(self.dir,), kwargs=dict(
            stack=stack, poll=0.1, game_running=lambda g: running["game"], launcher_open=lambda d: False), daemon=True)
        t.start()
        self.assertTrue(wait_for(lambda: c.link_up(), 6))
        self.backend.outage()
        self.assertTrue(wait_for(lambda: not c.link_up(), 6))
        self.assertTrue(t.is_alive())                                                 # the outage did not end it
        self.backend.start()
        self.assertTrue(wait_for(lambda: c.link_up(), 25))
        running["game"] = False
        t.join(10)


class TestKilledProcess(Folder):
    def test_a_killed_daemon_leaves_no_lock_behind(self):
        code = ("import sys,time; sys.path.insert(0, r'%s'); from equpdater.core.single import SingleInstance; "
                "l = SingleInstance(r'%s', 'presence.lock'); print(l.acquire(wait=0.0), flush=True); time.sleep(60)"
                % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), self.dir))
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline().strip(), "True")
            self.assertTrue(D.daemon_running(self.dir))
        finally:
            p.kill()
            p.wait(10)
        self.assertTrue(wait_for(lambda: not D.daemon_running(self.dir), 5))             # the system released it


if __name__ == "__main__":
    unittest.main()
