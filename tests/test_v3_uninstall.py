"""The bin in Settings, and uninstalling never happening under a running EqUpdater. No real install, registry or process."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

try:
    import PySide6  # noqa: F401
except ImportError:
    raise unittest.SkipTest("PySide6 is not installed")

from equpdater import installer3 as inst
from equpdater.core import presence_daemon
from equpdater.core.single import SingleInstance


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-un-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def hold(self, name):
        lock = SingleInstance(self.dir, name)
        self.assertTrue(lock.acquire(wait=0.0))
        self.addCleanup(lock.release)


class TestNotWhileRunning(Folder):
    def test_an_open_launcher_refuses(self):
        self.hold("instance.lock")
        with self.assertRaises(inst.InstallError):
            inst.close_for_uninstall(self.dir, 0.1)

    def test_a_background_process_that_stays_refuses_and_lets_go_of_the_lock(self):
        self.hold(presence_daemon.LOCK_NAME)
        with self.assertRaises(inst.InstallError):
            inst.close_for_uninstall(self.dir, 0.3)
        self.hold("instance.lock")

    def test_with_nothing_running_the_lock_is_held(self):
        lock = inst.close_for_uninstall(self.dir, 0.1)
        self.assertFalse(SingleInstance(self.dir).acquire(wait=0.0))
        lock.release()

    def test_only_the_installed_windows_build_offers_it(self):
        exe = os.path.join(self.dir, "EqUpdater3.exe")
        self.assertEqual(inst.installed_here(exe, frozen=True), "")
        open(os.path.join(self.dir, inst.MARKER), "w").close()
        self.assertEqual(inst.installed_here(exe, frozen=False), "")
        self.assertEqual(inst.installed_here(exe, frozen=True), self.dir if os.name == "nt" else "")


class TestTheButton(Folder):
    def run_it(self, answer, background_gone=True):
        from equpdater.qtui import main
        general, app, state = mock.Mock(), mock.Mock(), {}
        dialog = mock.Mock()
        dialog.ask.return_value = answer
        main._offer_uninstall(general, dialog, app, self.dir, state, folder=self.dir)
        with mock.patch.object(inst, "uninstall") as removed, \
                mock.patch.object(inst, "wait_for_background", lambda d: background_gone):
            general.on_uninstall()
        return removed, app, state

    def test_no_removes_nothing(self):
        removed, app, state = self.run_it(False)
        removed.assert_not_called()
        app.quit.assert_not_called()
        self.assertEqual(state, {})

    def test_yes_removes_after_exit_and_quits(self):
        removed, app, state = self.run_it(True)
        removed.assert_called_once_with(self.dir, defer=inst.deferred_delete)
        app.quit.assert_called_once()
        self.assertTrue(state["done"])

    def test_a_background_process_that_stays_stops_it(self):
        removed, app, _state = self.run_it(True, background_gone=False)
        removed.assert_not_called()
        app.quit.assert_not_called()

    def test_closing_after_an_uninstall_starts_nothing(self):
        from equpdater.qtui import main
        p = {"uninstalling": {"done": True}, "discord": mock.Mock(), "presence_service": mock.Mock()}
        with mock.patch.object(presence_daemon, "handoff") as handoff:
            main._hand_presence_to_the_background(p)
        handoff.assert_not_called()


if __name__ == "__main__":
    unittest.main()
