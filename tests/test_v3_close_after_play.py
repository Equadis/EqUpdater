"""Close launcher after starting game: the game must be seen running before the window closes (core/closeafter.py), the
host acts on the answer, and the setting is off by default. No game, no window, no network: a fake clock and fake
processes."""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equpdater.core import closeafter as C                       # noqa: E402


def live():
    """The module the host imports (other tests reload modules, so the one imported above can be a stale copy)."""
    import importlib
    return importlib.import_module("equpdater.core.closeafter")


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Proc:
    def __init__(self, code=None, ends_at=None, clock=None):
        self.code, self.ends_at, self.clock = code, ends_at, clock

    def poll(self):
        if self.ends_at is not None and self.clock.t >= self.ends_at:
            return self.code
        return None if self.ends_at is None else None


def wait(running, proc=None, **kw):
    clock = Clock()
    kw = {"running": lambda g: running(clock.t), "sleep": clock.sleep, "clock": clock.now, **kw}
    return C.wait_for_game("game", proc(clock) if callable(proc) else proc, **kw), clock


class TestWaitForGame(unittest.TestCase):
    def test_a_game_that_is_running_counts_after_the_settle_time(self):
        (how, _), clock = wait(lambda t: True)
        self.assertEqual(how, C.STARTED)
        self.assertGreaterEqual(clock.t, C.STABLE_S)

    def test_a_game_that_starts_late_is_waited_for(self):
        (how, _), clock = wait(lambda t: t >= 20)                        # a slow Wine prefix
        self.assertEqual(how, C.STARTED)
        self.assertGreaterEqual(clock.t, 22)

    def test_vanillafixes_handing_over_is_not_a_failure(self):
        """VanillaFixes.exe starts WoW.exe and exits with 0: the wait goes on until WoW.exe itself is seen."""
        (how, _), _ = wait(lambda t: t >= 6, proc=lambda c: Proc(0, 1.0, c))
        self.assertEqual(how, C.STARTED)

    def test_a_launcher_that_fails_before_the_game_appears_is_a_failed_launch(self):
        (how, why), clock = wait(lambda t: False, proc=lambda c: Proc(3, 1.0, c))
        self.assertEqual(how, C.FAILED)
        self.assertIn("exit code 3", why)
        self.assertLess(clock.t, 5)                                       # it does not sit out the whole timeout

    def test_a_game_that_never_appears_leaves_the_window_open(self):
        (how, why), clock = wait(lambda t: False, timeout=30)
        self.assertEqual(how, C.NOT_SEEN)
        self.assertIn("30 seconds", why)

    def test_a_process_that_dies_on_start_does_not_count(self):
        """Seen for a moment, then gone before the settle time: not started."""
        (how, _), _ = wait(lambda t: 3 <= t < 4, timeout=20)
        self.assertEqual(how, C.NOT_SEEN)

    def test_it_never_touches_the_process_it_watches(self):
        proc = mock.Mock()
        proc.poll.return_value = None
        (how, _), _ = wait(lambda t: True, proc=proc)
        self.assertEqual(how, C.STARTED)
        self.assertEqual([c[0] for c in proc.method_calls], ["poll"] * len(proc.method_calls))   # no kill, no terminate


class TestHost(unittest.TestCase):
    def host(self):
        from equpdater.core.ops_host import OpsHost
        events = []

        class S(dict):
            def get(self, k, d=None):
                return dict.get(self, k, d)
        h = OpsHost(S(), events=lambda n, **kw: events.append(n), dialogs=mock.Mock())
        h.after = lambda ms, fn=None, *a: fn(*a) if fn else None         # run at once
        return h, events

    def run_host(self, outcome, mode="close"):
        from equpdater.core import launch_behaviour as lb
        from equpdater import config
        config.update_config(lambda c: lb.store(c, mode))
        h, events = self.host()
        minimised = []
        h._minimize_window = lambda: minimised.append(1)
        done = threading.Event()
        with mock.patch.object(live(), "wait_for_game", lambda *a, **k: (outcome, "because")), \
                mock.patch("equpdater.core.launch_ops.threading.Thread",
                           lambda target, **kw: mock.Mock(start=lambda: (target(), done.set()))):
            h._after_game_starts(mock.Mock(), "game")
        done.wait(0.2)
        return events, minimised

    def test_close_happens_only_when_the_game_is_running(self):
        events, minimised = self.run_host("started", "close")
        self.assertIn("close_window", events)
        self.assertEqual(minimised, [])

    def test_minimise_happens_only_when_the_game_is_running(self):
        events, minimised = self.run_host("started", "minimize")
        self.assertEqual(minimised, [1])
        self.assertNotIn("close_window", events)

    def test_keep_open_does_nothing(self):
        events, minimised = self.run_host("started", "keep")
        self.assertEqual((minimised, [e for e in events if e == "close_window"]), ([], []))

    def test_a_failed_launch_or_a_missing_game_keeps_the_window_and_says_so(self):
        for mode in ("close", "minimize"):
            for outcome in ("failed", "not_seen"):
                events, minimised = self.run_host(outcome, mode)
                self.assertNotIn("close_window", events)
                self.assertEqual(minimised, [])
                self.assertIn("status", events)


class TestSetting(unittest.TestCase):
    def test_it_is_one_dropdown_with_three_choices_and_the_agreed_wording(self):
        qml = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "equpdater", "qtui", "qml", "SettingsOverlay.qml"), encoding="utf-8").read()
        for text in ("After starting game", "Keep launcher open", "Minimise launcher", "Close launcher",
                     "Friends and presence keep working in the background if it closes."):
            self.assertIn(text, qml)
        self.assertIn("general.afterLaunch", qml)
        self.assertNotIn("closeAfterPlay", qml)


if __name__ == "__main__":
    unittest.main()
