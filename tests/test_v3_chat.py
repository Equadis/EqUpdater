"""Messages between friends, the unread count, muting, times and day lines, "In Launcher" and the Away rule.

The delivery scenarios run real launchers against the local Python backend and against the Worker under workerd (when
its tools are installed). Nothing reaches a deployed service."""

import os
import shutil
import tempfile
import time
import unittest

from equpdater.core import chat as CH
from equpdater.core import presence as P
from equpdater.core.social_service import AUTO_AWAY_SECONDS, SocialService
from equpdater.core.gamewatch import Activity
from tests.social_harness import Client, PythonBackend, Settings, WORKER_DIR, WorkerBackend, wait_for
from tests.social_scenarios import uname


def texts(client, name):
    return [(m["mine"], m["text"], m.get("state", "")) for m in client.chat.messages(name)]


class Delivery:
    """``cls.backend`` is set by the concrete class."""

    def pair(self):
        a, b = Client(self.backend), Client(self.backend)
        self.addCleanup(a.stop)
        self.addCleanup(b.stop)
        self.assertTrue(a.login(uname("ca")) and b.login(uname("cb")))
        a.befriend(b)
        self.assertTrue(wait_for(lambda: a.names() and b.names() and a.chat.available and b.chat.available))
        return a, b, a.account.username, b.account.username

    def test_a_message_arrives_is_confirmed_and_counts_as_unread(self):
        a, b, an, bn = self.pair()
        self.assertEqual(a.chat.send(bn, "  hello there  "), "")
        self.assertTrue(wait_for(lambda: texts(b, an) == [(False, "hello there", "")]), texts(b, an))
        self.assertTrue(wait_for(lambda: texts(a, bn) == [(True, "hello there", "sent")]), texts(a, bn))
        self.assertEqual((b.chat.unread(an), b.pings, a.chat.unread(bn)), (1, [an], 0))
        self.assertEqual(b.rows()[an]["unread"], 1)
        b.chat.mark_read(an)
        self.assertEqual(b.chat.unread(an), 0)

    def test_a_muted_friend_makes_no_sound_but_still_counts(self):
        a, b, an, bn = self.pair()
        b.chat.set_muted(an, True)
        a.chat.send(bn, "quiet")
        self.assertTrue(wait_for(lambda: b.chat.unread(an) == 1))
        self.assertEqual(b.pings, [])
        self.assertTrue(b.rows()[an]["muted"])

    def test_the_open_conversation_is_read_at_once_without_a_sound(self):
        a, b, an, bn = self.pair()
        b.chat.viewing = lambda: an.casefold()
        a.chat.send(bn, "you are looking")
        self.assertTrue(wait_for(lambda: len(texts(b, an)) == 1))
        self.assertEqual((b.chat.unread(an), b.pings), (0, []))

    def test_messages_for_someone_offline_wait_arrive_once_and_in_order(self):
        a, b, an, bn = self.pair()
        b.provider.ensure_link(False)
        for i in range(25):                                    # more than one batch of 20
            self.assertEqual(a.chat.send(bn, f"m{i}"), "")
            time.sleep(0.6 if i >= 15 else 0.05)               # the connection's own message bucket
        self.assertTrue(wait_for(lambda: all(s == "sent" for _m, _t, s in texts(a, bn)), 10), texts(a, bn))
        b.svc.sync_link()
        self.assertTrue(wait_for(lambda: len(texts(b, an)) == 25, 10), len(texts(b, an)))
        self.assertEqual([t for _m, t, _s in texts(b, an)], [f"m{i}" for i in range(25)])
        self.assertEqual(len(b.pings), 2, "one sound a batch, not one a message")
        b.provider.ensure_link(False)
        b.svc.sync_link()
        self.assertTrue(wait_for(lambda: b.chat.available))
        time.sleep(0.5)
        self.assertEqual(len(texts(b, an)), 25, "acknowledged messages are not delivered again")

    def test_only_friends_can_be_messaged_and_removing_one_drops_what_waited(self):
        a, b, an, bn = self.pair()
        c = Client(self.backend)
        self.addCleanup(c.stop)
        self.assertTrue(c.login(uname("cc")))
        self.assertTrue(wait_for(lambda: c.chat.available))
        c.chat.send(an, "stranger")
        self.assertTrue(wait_for(lambda: texts(c, an) == [(True, "stranger", "failed")]), texts(c, an))
        self.assertEqual(texts(a, c.account.username), [])
        b.provider.ensure_link(False)
        a.chat.send(bn, "never read")
        self.assertTrue(wait_for(lambda: texts(a, bn)[-1][2] == "sent"))
        self.assertEqual(a.svc.remove_friend(next(f.id for f in a.book.all() if f.label == bn)), "")
        b.svc.sync_link()
        self.assertTrue(wait_for(lambda: b.chat.available))
        time.sleep(0.5)
        self.assertEqual(texts(b, an), [])

    def test_a_long_unicode_message_arrives_whole(self):
        a, b, an, bn = self.pair()
        long = "ё漢🐙" * 160 + "x" * 20
        self.assertEqual(len(long), 500)
        a.chat.send(bn, long + "cut off")
        self.assertTrue(wait_for(lambda: texts(b, an) == [(False, long, "")]), texts(a, bn))

    def test_sending_without_a_connection_says_so(self):
        a, _b, _an, bn = self.pair()
        a.provider.ensure_link(False)
        self.assertTrue(wait_for(lambda: not a.chat.available))
        self.assertIn("Not connected", a.chat.send(bn, "lost"))
        self.assertEqual(texts(a, bn), [])

    def test_a_friend_with_the_launcher_open_reads_in_launcher(self):
        a, b, an, bn = self.pair()
        self.assertTrue(a.sees(bn, "In Launcher"), a.line(bn))
        b.svc.set_status("away")
        self.assertTrue(a.sees(bn, "Away"), a.line(bn))


class TestDeliveryPython(Delivery, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = PythonBackend(ttl=30.0, register_per_ip_hour=1000, friend_adds_hour=1000)

    @classmethod
    def tearDownClass(cls):
        cls.backend.stop()


@unittest.skipUnless(os.path.isdir(os.path.join(WORKER_DIR, "node_modules", "wrangler")) and not os.environ.get("EQU3_SKIP_WORKER"),
                     "wrangler is not installed")
class TestDeliveryWorker(Delivery, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = WorkerBackend(port=8813, ttl=30, alarm=5)

    @classmethod
    def tearDownClass(cls):
        cls.backend.stop()


class TestTimesAndDays(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="equ-chat-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.now = time.mktime((2026, 11, 25, 9, 0, 0, 0, 0, -1))
        self.svc = CH.ChatService(CH.open_store(self.tmp), lambda: "Me", now=lambda: self.now)

    def at(self, *parts):
        return time.mktime(parts + (0, 0, -1)) * 1000

    def test_clock_in_both_formats(self):
        for hour, minute, want24, want12 in ((0, 5, "00:05", "12:05 AM"), (12, 0, "12:00", "12:00 PM"),
                                             (14, 7, "14:07", "2:07 PM")):
            ts = time.mktime((2026, 11, 24, hour, minute, 0, 0, 0, -1))
            self.assertEqual((CH.clock_text(ts, False), CH.clock_text(ts, True)), (want24, want12))

    def test_a_date_line_starts_each_local_day_with_the_year_only_when_it_differs(self):
        self.svc.receive([{"id": 1, "from": "Bo", "body": "old", "ts": self.at(2025, 12, 31, 23, 59, 0)},
                          {"id": 2, "from": "Bo", "body": "a", "ts": self.at(2026, 11, 24, 23, 59, 0)},
                          {"id": 3, "from": "Bo", "body": "b", "ts": self.at(2026, 11, 25, 0, 1, 0)},
                          {"id": 4, "from": "Bo", "body": "c", "ts": self.at(2026, 11, 25, 0, 2, 0)}])
        shown = [r["text"] for r in self.svc.rows("bo", False)]
        self.assertEqual(shown, ["31 December 2025", "old", "24 November", "a", "25 November", "b", "c"])

    def test_history_survives_a_restart_is_per_account_and_is_capped(self):
        self.svc.receive([{"id": i, "from": "Bo", "body": str(i), "ts": 1000 * i} for i in range(1, CH.KEEP + 11)])
        again = CH.ChatService(CH.open_store(self.tmp), lambda: "me")
        self.assertEqual(len(again.messages("BO")), CH.KEEP)
        self.assertEqual(again.messages("bo")[0]["text"], "11")
        self.assertEqual(CH.ChatService(CH.open_store(self.tmp), lambda: "Other").messages("Bo"), [])
        signed_out = CH.ChatService(CH.open_store(self.tmp), lambda: "")
        self.assertEqual(signed_out.receive([{"id": 9, "from": "Bo", "body": "x", "ts": 1}]), [], "not acknowledged")


class TestAway(unittest.TestCase):
    """The computer decides, not only input to EqUpdater."""

    def service(self, idle):
        class Presence:
            class provider:                                          # noqa: N801
                available, capabilities = False, frozenset()
        self.clock = [1000.0]
        return SocialService(Settings(), None, Presence(), None, now=lambda: self.clock[0], idle=idle)

    def test_playing_with_the_launcher_untouched_stays_online(self):
        seconds = [0.0]
        s = self.service(lambda: seconds[0])
        self.clock[0] += AUTO_AWAY_SECONDS * 3
        self.assertFalse(s.check_idle())
        self.assertEqual(s.status, "online")

    def test_away_after_15_idle_minutes_and_back_on_use(self):
        seconds = [AUTO_AWAY_SECONDS - 1]
        s = self.service(lambda: seconds[0])
        self.assertFalse(s.check_idle())
        seconds[0] = AUTO_AWAY_SECONDS
        self.assertTrue(s.check_idle())
        self.assertEqual(s.status, "away")
        seconds[0] = 2
        self.assertTrue(s.check_idle())
        self.assertEqual(s.status, "online")

    def test_a_chosen_status_is_never_overridden(self):
        s = self.service(lambda: AUTO_AWAY_SECONDS * 2)
        for chosen in ("dnd", "invisible", "away"):
            s.s.set("own_status", chosen)
            s.check_idle()
            self.assertEqual(s.status, chosen)

    def test_when_the_system_cannot_say_a_running_game_counts_as_there(self):
        s = self.service(lambda: None)
        s.activity = Activity("in_game", "")
        self.clock[0] += AUTO_AWAY_SECONDS * 2
        s.check_idle()
        self.assertEqual(s.status, "online")
        s.activity = Activity()
        s.check_idle()
        self.assertEqual(s.status, "away")

    def test_the_real_system_answers_on_windows(self):
        from equpdater.core import idle
        value = idle.system_idle_seconds()
        if os.name == "nt":
            self.assertIsNotNone(value)
            self.assertGreaterEqual(value, 0)


if __name__ == "__main__":
    unittest.main()
