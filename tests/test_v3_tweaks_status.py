"""The footer says "Applying tweaks…" only while they are being applied."""

import unittest

from tests import test_v3_qt as T


class TestApplyingTweaksLine(T.Base):
    def test_the_line_goes_when_the_work_is_done(self):
        p = self.start()
        T.pump(300)
        seen = []
        p["app"].statusChanged.connect(lambda: seen.append(p["app"].property("statusText")))
        p["tweaks"].setValue("farClip", 1234)
        p["tweaks"].apply()
        for _ in range(100):
            T.pump(100)
            if not p["tweaks"].service.busy:
                break
        T.pump(300)
        self.assertIn("Applying tweaks…", seen)
        self.assertNotEqual(p["app"].property("statusText"), "Applying tweaks…")

    def test_a_later_line_is_left_alone(self):
        p = self.start()
        p["app"].setStatus("Something else", False)
        p["app"].clearStatus("Applying tweaks…")
        self.assertEqual(p["app"].property("statusText"), "Something else")


if __name__ == "__main__":
    unittest.main()
