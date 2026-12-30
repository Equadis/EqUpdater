"""Hiding the whole friends list: the ways to do it, what the pages gain, the way back, and what must not change with it."""

import json
import os
import shutil
import tempfile
import unittest

from tests.test_v3_qt import pump
from tests.test_v3_social_qt import HAVE_QT, FakeAuth, Social, find

from equpdater.core import account as A
from equpdater.core import settings as core_settings

if HAVE_QT:
    from PySide6.QtCore import QMetaObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rect(item):
    tl = item.mapToScene(QPointF(0, 0))
    return tl.x(), tl.y(), tl.x() + item.width(), tl.y() + item.height()


def overlap(a, b):
    return a[0] < b[2] - 0.5 and b[0] < a[2] - 0.5 and a[1] < b[3] - 0.5 and b[1] < a[3] - 0.5


class TestTheStoredChoice(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-hide-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_the_list_is_shown_by_default_and_the_choice_survives_a_reload(self):
        s = core_settings.open_settings(self.dir, legacy={})
        self.assertIs(s.get("friends_hidden"), False)
        s.set("friends_hidden", True)
        s.flush()
        self.assertIs(core_settings.open_settings(self.dir, legacy={}).get("friends_hidden"), True)

    def test_the_first_betas_collapsed_sidebar_does_not_hide_the_list(self):
        with open(os.path.join(self.dir, "settings.json"), "w") as f:
            json.dump({"_schema": 1, "imported_from_2x": True, "sidebar_collapsed": True}, f)
        self.assertIs(core_settings.open_settings(self.dir, legacy={}).get("friends_hidden"), False)


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class TestHidingTheFriendsList(Social):
    def tearDown(self):
        if hasattr(self, "p"):
            self.p["chat"].close()
            pump(100)
        super().tearDown()

    def click(self, name):
        x0, y0, x1, y1 = rect(find(self.win, name))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int((x0 + x1) / 2), int((y0 + y1) / 2)))
        pump(500)                                   # past the pane's slide

    def shown(self, name):
        item = find(self.win, name)
        return bool(item is not None and item.isVisible())

    def assertList(self, shown):
        margin = self.p["skin"].theme["layout"]["contentMargin"]
        gap = self.p["skin"].theme["layout"]["panelGap"]
        area, side = rect(find(self.win, "pageArea")), rect(find(self.win, "socialSidebar"))
        self.assertEqual(self.shown("socialSidebar"), shown)
        self.assertTrue(self.shown("friendsToggle"))
        self.assertEqual(find(self.win, "friendsToggle").property("dimmed"), not shown)
        self.assertAlmostEqual(area[0], margin, delta=0.5)
        self.assertAlmostEqual(area[2], side[0] - gap if shown else self.win.width() - margin, delta=0.5)

    def test_one_header_button_hides_it_the_pages_take_the_width_and_brings_it_back(self):
        self.start()
        self.assertList(shown=True)
        self.click("friendsToggle")
        self.assertList(shown=False)
        self.click("friendsToggle")
        self.assertList(shown=True)
        # the pointer rests on header buttons here: a tip shown below its control (the gear's too) logs a harmless binding loop
        self.assertEqual([e for e in self.qml_errors() if "SkinTip: Binding loop" not in e], [])

    def test_the_pane_slides_instead_of_appearing(self):
        p = self.start()
        area = find(self.win, "pageArea")
        full = area.width()

        def widths(hidden):
            p["settings_bridge"].setProperty("friendsHidden", hidden)
            seen = []
            for _ in range(14):
                pump(30)
                seen.append(area.width())
            return seen
        out = widths(True)
        self.assertTrue(any(full < w < out[-1] for w in out), out)       # it passed through the middle
        back = widths(False)
        self.assertTrue(any(full < w < out[-1] for w in back), back)
        self.assertAlmostEqual(back[-1], full, delta=0.5)

    def test_it_stays_hidden_after_a_restart(self):
        data = tempfile.mkdtemp(prefix="equ-hide-")
        self.addCleanup(shutil.rmtree, data, True)
        self.start(data_dir=data)
        self.click("friendsToggle")
        self.start(data_dir=data)
        pump(100)
        self.assertList(shown=False)

    def test_the_badge_counts_unread_messages_and_incoming_requests(self):
        p = self.start()
        self.seed(p, ("Thrall", "Jaina"))
        p["chat_service"].who = lambda: "Me"
        pings = []
        p["chat"].play = lambda: pings.append(1)
        self.click("friendsToggle")
        self.assertFalse(self.shown("friendsAttentionBadge"))

        def deliver(n, name):
            p["chat_service"].receive([{"id": n, "from": name, "body": "hi", "ts": 1_790_000_000_000}])
            pump(150)
        text = lambda: find(self.win, "friendsAttentionText").property("text")               # noqa: E731
        deliver(1, "Thrall")
        self.assertTrue(self.shown("friendsAttentionBadge"))
        self.assertEqual((text(), len(pings)), ("1", 1))                                     # and the sound is as before
        deliver(2, "Jaina")
        p["social_service"].set_requests(["Arthas"], ["Sylvanas"])                           # one that waits for the player, one sent
        pump(150)
        self.assertEqual(text(), "3")
        deliver(3, "Stranger")                                                               # not in the list: nothing there could clear it
        self.assertEqual(text(), "3")
        for f in p["friend_book"].all():
            p["chat"].openChat(f.id)
            pump(100)
        self.assertEqual(text(), "1")
        p["social_service"].set_requests([], ["Sylvanas"])
        pump(150)
        self.assertFalse(self.shown("friendsAttentionBadge"))
        for n in range(10, 130):
            p["chat_service"].receive([{"id": n, "from": "Thrall", "body": "x", "ts": 1}])
        pump(150)
        self.assertEqual(text(), "99")
        self.assertEqual(self.qml_errors(), [])

    def test_sign_in_and_presence_go_on_while_it_is_hidden(self):
        path = os.path.join(tempfile.mkdtemp(prefix="equ-pres-"), "presence.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        with open(path, "w") as f:
            json.dump({"thrall": {"launcher": "online"}}, f)
        os.environ["EQU3_PRESENCE_FIXTURE"] = path
        self.addCleanup(os.environ.pop, "EQU3_PRESENCE_FIXTURE", None)
        p = self.start()
        self.seed(p, ("Thrall",))
        p["account_service"].provider = FakeAuth()
        p["account"].signIn()
        self.assertTrue(pump(until=lambda: p["account"].signedIn, limit=5000))
        self.click("friendsToggle")
        p["presence_service"].interval = 0.5
        p["social"].start()
        self.assertTrue(pump(until=lambda: p["presence_service"].last_ok > 0, limit=6000))
        first = p["presence_service"].last_ok
        self.assertTrue(pump(until=lambda: p["presence_service"].last_ok > first, limit=6000))
        self.assertEqual(p["social_service"].online_count(), 1)
        self.assertTrue(p["account"].signedIn)
        self.assertEqual(p["account"].status, "online")

    def test_the_header_holds_the_button_in_every_skin_at_every_width(self):
        from PySide6.QtGui import QFontDatabase
        font = QFontDatabase.addApplicationFont(os.path.join(ROOT, "fonts", "FrizQuadrata-Regular.ttf"))    # as in test_v3_social_robust
        self.addCleanup(QFontDatabase.removeApplicationFont, font)
        p = self.start()
        svc = p["account_service"]
        svc.provider = FakeAuth()
        svc.profile = A.Profile("A" * 24 + "Longname", "1", "")
        self.seed(p, ("Thrall",))
        p["social_service"].set_requests(["Name%d" % i for i in range(120)], [])             # the widest badge
        p["settings_bridge"].friendsHidden = True
        problems = []
        for sid in sorted(p["manager"].skins):
            p["settings_bridge"].setSkin(sid)
            for state in (A.SIGNED_OUT, A.SIGNED_IN):
                svc.state = state
                p["account"].changed.emit()
                for width in (860, 1000, 1280):
                    self.win.setProperty("width", width)
                    pump(150)
                    where = f"{sid} {width} {state}"
                    header = rect(find(self.win, "headerArea"))
                    r = {n: rect(find(self.win, n)) for n in ("wordmark", "navRow", "accountChip", "friendsToggle",
                                                              "troubleshootingWrench", "settingsGear", "friendsAttentionBadge")}
                    for n, a in r.items():
                        if a[0] < 0 or a[1] < -0.5 or a[2] > width or a[3] > header[3] + 0.5:
                            problems.append(f"{where}: {n} leaves the header {a}")
                    names = [n for n in r if n != "friendsAttentionBadge"]
                    problems += [f"{where}: {a} overlaps {b} {r[a]} {r[b]}" for i, a in enumerate(names) for b in names[i + 1:]
                                 if overlap(r[a], r[b])]
                    if overlap(r["friendsAttentionBadge"], r["troubleshootingWrench"]):
                        problems.append(f"{where}: the badge covers the wrench")
        self.assertEqual(problems, [], "; ".join(problems[:20]))
        self.assertEqual(self.qml_errors(), [])


if __name__ == "__main__":
    unittest.main()
