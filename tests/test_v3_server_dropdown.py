"""The server status / player count drop-down behaves like the Font and Skin selectors: the chip opens it and closes it,
a click elsewhere or Escape closes it, opening another drop-down closes it, and it stays inside the window. Real mouse and
key events (offscreen Qt), every skin, at the smallest window."""

import unittest

from tests.test_v3_beta2_ui import SKIN_IDS, rect
from tests.test_v3_qt import HAVE_QT, TestServerChip, pump, walk
from tests.test_v3_social_qt import find

if HAVE_QT:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestServerDropdown(TestServerChip):
    W, H = 860, 600

    def stop(self):
        try:
            super().stop()
        except RuntimeError:                                        # already stopped between skins
            pass

    def setUp(self):
        super().setUp()
        self.fixture()

    def ready(self, skin=None):
        if skin:
            self.skin = skin
        p = self.start()
        self.win.setProperty("width", self.W)
        self.win.setProperty("height", self.H)
        p["server"].start()
        pump(until=lambda: p["server"].hasData, limit=6000)
        pump(150)
        return p

    def popup(self):
        return self.win.findChild(QObject, "serverPopover")

    def opened(self):
        pop = self.popup()
        return bool(pop is not None and pop.property("visible") and pop.window() is not None and
                    self.chip().findChild(QObject, "serverPopover") is not None and self.is_open())

    def is_open(self):
        from PySide6.QtCore import QObject as O
        for o in self.chip().children():
            if o.metaObject().className().startswith("QQuickPopup") or hasattr(o, "isOpened") or "Popup" in o.metaObject().className():
                return bool(o.property("opened"))
        return False

    def click(self, item):
        pt = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
        pump(350)

    def click_at(self, x, y):
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y)))
        pump(350)

    def test_the_chip_opens_it_and_the_same_chip_closes_it(self):
        self.ready()
        chip = self.chip()
        self.click(chip)
        self.assertTrue(self.is_open())
        self.click(chip)
        self.assertFalse(self.is_open())                           # the second click closes: it does not reopen
        self.click(chip)
        self.assertTrue(self.is_open())
        self.click(chip)
        self.assertFalse(self.is_open())

    def test_a_click_outside_or_escape_closes_it(self):
        self.ready()
        self.click(self.chip())
        self.assertTrue(self.is_open())
        self.click_at(300, 200)                                    # somewhere else in the window
        self.assertFalse(self.is_open())
        self.click(self.chip())
        QTest.keyClick(self.win, Qt.Key_Escape)
        pump(300)
        self.assertFalse(self.is_open())

    def test_opening_another_dropdown_closes_it_and_the_other_way_round(self):
        from tests.test_v3_social_qt import FakeAuth
        p = self.ready()
        p["account_service"].provider = FakeAuth()
        p["account"].signIn()
        pump(until=lambda: p["account"].signedIn, limit=5000)
        pump(200)
        menu = self.win.findChild(QObject, "statusMenu")
        dot = find(self.win, "statusDotButton")
        self.click(self.chip())
        self.assertTrue(self.is_open())
        self.click(dot)                                            # the status menu opens ...
        self.assertTrue(menu.property("opened"))
        self.assertFalse(self.is_open())                           # ... and the server drop-down is closed
        self.click(self.chip())                                    # and the other way round
        self.assertTrue(self.is_open())
        self.assertFalse(menu.property("opened"))
        self.click(self.chip())
        self.assertFalse(self.is_open())

    def test_it_stays_inside_the_window_in_every_skin_at_the_smallest_size(self):
        for sid in SKIN_IDS:
            self.ready(sid)
            self.click(self.chip())
            self.assertTrue(self.is_open(), sid)
            panel = self.popup()
            top_left = panel.mapToScene(QPointF(0, 0))
            self.assertGreaterEqual(top_left.x(), 0, sid)
            self.assertGreaterEqual(top_left.y(), 0, sid)
            self.assertLessEqual(top_left.x() + panel.width(), self.win.property("width") + 0.5, sid)
            self.assertLessEqual(top_left.y() + panel.height(), self.win.property("height") + 0.5, sid)
            self.click(self.chip())
            self.assertFalse(self.is_open(), sid)
            self.assertEqual(self.qml_errors(), [], sid)
            self.stop()

    def test_the_heading_has_no_count_and_a_line_sets_the_realms_apart(self):
        p = self.ready("bubbles")
        self.click(self.chip())
        server = p["server"]
        self.assertEqual(server.summary, "Server online")
        self.assertEqual([r["label"] for r in server.lines if r.get("rule")], ["N'Zoth"])
        rules = [t for t in walk(self.popup()) if t.objectName() == "serverRule" and t.isVisible()]
        self.assertEqual((len(rules), rules[0].height()), (1, 1))
        heading = next(t for t in walk(self.popup()) if t.objectName() == "serverSummary")
        self.assertEqual((server.summaryState, heading.property("color").name()), ("online", "#3ddc84"))
        self.assertEqual({r.get("state", "") for r in server.lines}, {""})           # nothing is down: nothing is coloured

    # -- the first opening is laid out like every later one --------------------------------------------------------------------------------
    @staticmethod
    def frame(item):
        """The item's own geometry in the window (not its painted text, which the shared rect() measures)."""
        tl = item.mapToScene(QPointF(0, 0))
        return (tl.x(), tl.y(), tl.x() + item.width(), tl.y() + item.height())

    def layout_problems(self, label):
        """Everything the panel shows lies inside it, label and value of a row do not overlap, the heading wraps by words (not letters)."""
        pop = self.win.findChild(QObject, "serverPopover")
        box = self.frame(pop)
        problems = []
        texts = [t for t in walk(pop) if isinstance(t.property("text"), str) and t.property("text") and t.isVisible()
                 and t.property("font") is not None]                       # drawn text, not a component that passes text on
        for t in texts:
            r = self.frame(t)
            if r[0] < box[0] - 0.5 or r[2] > box[2] + 0.5 or r[1] < box[1] - 0.5 or r[3] > box[3] + 0.5:
                problems.append(f"{label}: {t.property('text')!r} leaves the panel {r} {box}")
        labels = sorted([t for t in texts if t.objectName() == "serverLabel"], key=lambda t: self.frame(t)[1])
        values = sorted([t for t in texts if t.objectName() == "serverValue"], key=lambda t: self.frame(t)[1])
        for a, b in zip(labels, values):
            ra, rb = self.frame(a), self.frame(b)
            if abs(ra[1] - rb[1]) > 2:
                problems.append(f"{label}: {a.property('text')!r} and {b.property('text')!r} are not on one line")
            elif ra[2] > rb[0] + 0.5:
                problems.append(f"{label}: {a.property('text')!r} overlaps {b.property('text')!r}")
        ys = [self.frame(t) for t in texts]
        ys.sort(key=lambda r: r[1])
        for r1, r2 in zip(ys, ys[1:]):
            if r2[1] < r1[3] - 1 and not (r1[2] <= r2[0] + 0.5 or r2[2] <= r1[0] + 0.5):
                problems.append(f"{label}: two lines overlap {r1} {r2}")
        head = next((t for t in texts if t.objectName() == "serverSummary"), None)
        if head is not None and self.frame(head)[3] - self.frame(head)[1] > 3 * (head.property("font").pixelSize() + 8):
            problems.append(f"{label}: the heading is wrapped into {self.frame(head)[3] - self.frame(head)[1]:.0f}px of height")
        return problems, box

    def states(self):
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc)
        iso = lambda m: (now - datetime.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ")
        sample = lambda **kw: {"schema": 1, "sample": {"timestamp": iso(kw.pop("age", 4)), "website": "available", "tcp": "reachable",
                                                        "auth": "responsive", "latency_ms": 849, "realms": kw.pop("realms", {"cthun": "online", "nzoth": "online", "yshaarj": "online"})}}
        return {
            "online": {},
            "offline": {"status": sample(realms={"cthun": "offline", "nzoth": "offline", "yshaarj": "offline"})},
            "unknown": {"status": sample(realms={})},
            "stale": {"live": {"all": {"timestamp": iso(60 * 24 * 3), "online": 1381, "source": "official census"}}, "status": sample(age=60 * 30)},
            "large": {"live": {"all": {"timestamp": iso(1), "online": 1234567, "source": "official census"}}},
        }

    def test_the_first_opening_is_laid_out_correctly_in_every_state_and_every_skin(self):
        problems = []
        for state, over in self.states().items():
            for sid in SKIN_IDS:
                self.fixture_over = over
                try:
                    self.stop()
                except Exception:
                    pass
                self.skin = sid
                self.fixture(**over)
                p = self.start()
                self.win.setProperty("width", self.W)
                self.win.setProperty("height", self.H)
                p["server"].start()
                pump(until=lambda: p["server"].hasData, limit=6000)
                pump(150)
                self.click(self.chip())                                       # the FIRST opening
                first, box1 = self.layout_problems(f"{state}/{sid} first")
                problems += first
                self.click(self.chip())                                       # close
                self.click(self.chip())                                       # and open again
                second, box2 = self.layout_problems(f"{state}/{sid} second")
                problems += second
                if [round(v) for v in box1] != [round(v) for v in box2]:
                    problems.append(f"{state}/{sid}: the first opening ({box1}) differs from the second ({box2})")
        self.assertEqual(problems, [])

    def test_opened_before_any_data_it_grows_to_fit_when_the_data_arrives(self):
        self.fixture()
        p = self.start()
        self.win.setProperty("width", self.W)
        self.win.setProperty("height", self.H)
        pump(150)
        self.click(self.chip())                                              # open while still loading
        pump(200)
        p["server"].start()
        pump(until=lambda: p["server"].hasData, limit=6000)
        pump(500)
        problems, box = self.layout_problems("data arrived while open")
        self.assertEqual(problems, [])
        self.assertGreater(box[3] - box[1], 120)

    def test_old_numbers_are_not_shown_while_the_fresh_ones_are_fetched(self):
        self.fixture(**self.states()["stale"])
        p = self.start()
        self.win.setProperty("width", self.W)
        self.win.setProperty("height", self.H)
        p["server"].start()
        pump(until=lambda: p["server"].hasData, limit=6000)
        pump(600)
        server = p["server"]
        server._timer.stop()
        server.refresh()                                                      # what a click on the chip does
        self.assertEqual(server.summary, "Checking server status…")
        self.assertEqual(server.lines, [])
        pump(until=lambda: not server._awaiting, limit=6000)                  # the answer is in (or the wait ran out)
        self.assertNotEqual(server.summary, "Checking server status…")
        self.assertTrue(server.lines)

    def test_fresh_numbers_are_shown_at_once(self):
        p = self.ready()
        p["server"].refresh()
        self.assertNotEqual(p["server"].summary, "Checking server status…")
        self.assertTrue(p["server"].lines)

    def test_the_content_and_the_link_are_unchanged(self):
        p = self.ready()
        self.click(self.chip())
        texts = [str(i.property("text")) for i in __import__("tests.test_v3_qt", fromlist=["walk"]).walk(self.popup()) if i.property("text")]
        self.assertIn("Players online", texts)
        self.assertTrue(any("Open source" in t for t in texts))
        self.assertIn("Server online", p["server"].summary)


# the inherited chip tests are not repeated here
for _name in [n for n in dir(TestServerChip) if n.startswith("test_")]:
    if _name not in TestServerDropdown.__dict__:
        setattr(TestServerDropdown, _name, None)


if __name__ == "__main__":
    unittest.main()
