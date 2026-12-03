"""The footer's Update All button: the Update All icon while idle, a turning circular refresh arrow while it runs, the Update All
icon again afterwards (success or failure), one fixed slot so nothing beside it moves, and never two runs at once. Real
QML in every skin (offscreen Qt); the update itself is the host's own _update_all with its plans faked."""

import unittest
from unittest import mock

from tests.test_v3_beta2_ui import SKIN_IDS, rect
from tests.test_v3_qt import Base, HAVE_QT, pump

if HAVE_QT:
    from PySide6.QtCore import QObject


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestUpdateAllIcon(Base):
    def things(self):
        w = self.win
        return (w.findChild(QObject, "updateAllSlot"), w.findChild(QObject, "updateAllButton"), w.findChild(QObject, "updateAllSpinner"))

    def neighbours(self):
        return [round(rect(w.findChild(QObject, n))[0], 1) for n in ("serverChip",) for w in [self.win]]

    def set_running(self, p, on):
        p["host"]._update_all_running = on
        p["host"]._update_all_chain = on
        p["host"]._refresh_update_all_btn()
        p["app"].busyChanged.emit()
        pump(120)

    def stop(self):
        try:
            super().stop()
        except RuntimeError:
            pass

    def test_idle_running_and_back_in_every_skin_without_moving_anything(self):
        for sid in SKIN_IDS:
            self.skin = sid
            p = self.start()
            p["app"].setModUpdates(1)
            p["app"].setAddonUpdates(2)
            pump(150)
            slot, btn, spin = self.things()
            self.assertTrue(slot.property("visible"), sid)
            self.assertTrue(btn.property("visible"), sid)
            self.assertFalse(spin.property("visible"), sid)
            self.assertEqual(btn.property("kind"), "icon.update", sid)                      # the existing Update All icon
            idle = (rect(slot), self.neighbours())
            self.set_running(p, True)
            self.assertTrue(spin.property("visible"), sid)
            self.assertFalse(btn.property("visible"), sid)
            self.assertEqual(spin.property("kind"), "icon.refresh", sid)                    # the circular refresh arrow
            first = spin.property("rotation")
            pump(400)
            second = spin.property("rotation")
            self.assertNotEqual(first, second, sid)                                         # it is turning, continuously
            pump(300)
            self.assertNotEqual(second, spin.property("rotation"), sid)
            running = (rect(slot), self.neighbours())
            self.assertEqual(idle, running, sid)                                             # same slot, same neighbours: nothing shifted
            self.assertEqual(spin.property("size"), btn.property("size"), sid)               # and the icon does not change size
            self.set_running(p, False)
            self.assertFalse(spin.property("visible"), sid)
            self.assertTrue(btn.property("visible"), sid)
            self.assertEqual(btn.property("kind"), "icon.update", sid)                      # the original icon is back
            self.assertEqual(spin.property("rotation"), 0, sid)
            self.assertEqual((rect(slot), self.neighbours()), idle, sid)
            self.assertEqual(self.qml_errors(), [], sid)
            self.stop()

    def test_a_failed_run_restores_the_icon_and_says_so(self):
        p = self.start()
        p["app"].setModUpdates(1)
        pump(100)
        p["app"].update_all_failed_hook = lambda: True
        _slot, btn, spin = self.things()
        self.set_running(p, True)
        self.assertTrue(spin.property("visible"))
        self.set_running(p, False)                                                         # ended, with an error left behind
        self.assertTrue(p["app"].updateAllFailed)
        self.assertTrue(btn.property("visible"))
        self.assertEqual(btn.property("kind"), "icon.update")
        self.assertIn("did not finish", str(btn.property("tip")))
        self.set_running(p, True)                                                          # the next run forgets the old failure
        self.assertFalse(p["app"].updateAllFailed)
        p["app"].update_all_failed_hook = lambda: False
        self.set_running(p, False)
        self.assertFalse(p["app"].updateAllFailed)
        self.assertNotIn("did not finish", str(btn.property("tip")))

    def test_a_success_leaves_no_failure_mark(self):
        p = self.start()
        p["app"].setModUpdates(1)
        p["app"].update_all_failed_hook = lambda: False
        self.set_running(p, True)
        self.set_running(p, False)
        self.assertFalse(p["app"].updateAllFailed)

    def test_a_second_click_while_it_runs_starts_nothing(self):
        p = self.start()
        calls = []
        p["app"].update_all_hook = lambda: calls.append(1)
        p["app"].setModUpdates(1)
        pump(100)
        p["app"].updateAll()
        self.assertEqual(calls, [1])
        self.set_running(p, True)
        for _ in range(5):
            p["app"].updateAll()                                                           # a hammered button
        self.assertEqual(calls, [1])
        self.set_running(p, False)
        p["app"].updateAll()
        self.assertEqual(calls, [1, 1])                                                    # and works again once it is over

    def test_the_host_itself_refuses_a_second_run_while_one_is_in_progress(self):
        p = self.start()
        host = p["host"]
        host._update_all_running = True
        with mock.patch.object(host, "_all_plans", side_effect=AssertionError("a second run must not plan anything")):
            host._update_all()                                                             # returns at once
        self.assertTrue(host._update_all_running)
        host._update_all_running = False


if __name__ == "__main__":
    unittest.main()
