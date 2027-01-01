"""A message that is still going on turns a spinner instead of trailing dots."""

import unittest

from tests.test_v3_beta2_ui import UI
from tests.test_v3_qt import HAVE_QT, pump, walk


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestSpinner(UI):
    def line(self, p, text):
        p["app"].setStatus(text, False)
        pump(200)
        line = next(i for i in walk(self.win.property("contentItem")) if i.objectName() == "statusLine")
        spinners = [i for i in line.childItems() if i.objectName() == "spinner" and i.isVisible()]
        return line, spinners

    def test_a_loading_status_shows_a_turning_spinner_and_no_dots(self):
        p = self.start()
        line, spinners = self.line(p, "Checking for updates…")
        self.assertEqual(line.property("text"), "Checking for updates")
        self.assertEqual(len(spinners), 1)
        turned = spinners[0].rotation()
        pump(250)
        self.assertNotEqual(spinners[0].rotation(), turned)

    def test_a_finished_status_has_no_spinner(self):
        p = self.start()
        line, spinners = self.line(p, "Ready to play")
        self.assertEqual(line.property("text"), "Ready to play")
        self.assertEqual(spinners, [])


if __name__ == "__main__":
    unittest.main()
