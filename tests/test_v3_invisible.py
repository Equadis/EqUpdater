"""Invisible and hand-over visibility, against the Python reference server (the Worker has the same tests in test_v3_accounts_worker.py):
a connection is never shown as Online just for existing, and a connection that replaces another keeps what friends were told."""
import json
import time
import unittest
from unittest import mock

from tests.social_harness import Client, PythonBackend, wait_for
from tests.social_scenarios import uname


class TestVisibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tools.socialserver.server as S
        cls.S = S
        cls.backend = PythonBackend(ttl=30.0)

    @classmethod
    def tearDownClass(cls):
        cls.backend.stop()

    def setUp(self):
        self.friend = Client(self.backend)
        self.addCleanup(self.friend.stop)
        self.player = Client(self.backend)
        self.addCleanup(self.player.stop)
        self.fname, self.pname = uname("fr"), uname("pl")
        self.assertTrue(self.friend.login(self.fname))
        self.assertTrue(self.player.login(self.pname))
        self.player.provider.ensure_link(False)                           # the player's own client link is not what is tested here
        self.friend.befriend(self.player) if False else None
        self.friend.svc.add_friend(self.pname)
        self.player.svc.answer_request(self.fname, True)
        self.assertTrue(wait_for(lambda: self.friend.names() == [self.pname], 8))
        wait_for(lambda: self.friend.line(self.pname) == "Offline", 6)
        self.opened = []
        self.addCleanup(lambda: [w.close() for w in self.opened])

    def raw(self):
        ws = self.player.raw_ws()
        self.opened.append(ws)
        return ws

    def lines_for(self, seconds, poll=0.02):
        seen, end = [], time.time() + seconds
        while time.time() < end:
            ln = self.friend.line(self.pname)
            ln = "Offline" if (ln or "").startswith("Offline") else ln          # (the set-up made them visible once: "Offline · just now")
            if not seen or seen[-1] != ln:
                seen.append(ln)
            time.sleep(poll)
        return seen

    def test_a_silent_connection_is_offline_to_friends_not_online(self):
        self.raw()
        self.assertEqual(self.lines_for(1.0), ["Offline"])

    def test_a_client_that_never_says_what_it_is_is_never_shown_as_online(self):
        """There is no timeout that turns a silent connection Online: the server cannot know whether that player chose Invisible."""
        self.raw()
        seen = self.lines_for(6.0, poll=0.1)                               # several reaper ticks
        self.assertEqual(set(seen), {"Offline"}, seen)

    def test_a_player_who_chose_invisible_is_not_exposed_when_a_reconnecting_client_fails_to_send_a_status(self):
        first = self.raw()
        first.send_text(json.dumps({"t": "state", "status": "invisible"}))
        time.sleep(0.4)
        first.close()
        time.sleep(0.6)
        self.raw()                                                        # a fresh connection that never says anything
        seen = self.lines_for(6.0, poll=0.1)
        self.assertEqual(set(seen), {"Offline"}, seen)

    def test_invisible_sent_first_never_flashes_online(self):
        ws = self.raw()
        ws.send_text(json.dumps({"t": "state", "status": "invisible", "activity": "in_game", "realm": "nzoth"}))
        self.assertEqual(self.lines_for(1.5), ["Offline"])

    def test_a_status_appears_when_it_is_sent(self):
        ws = self.raw()
        ws.send_text(json.dumps({"t": "state", "status": "dnd"}))
        self.assertTrue(wait_for(lambda: self.friend.line(self.pname) == "DND", 4))        # the status word and the dot both say Do Not Disturb
        self.assertTrue(self.friend.dot(self.pname) not in (None, "#7d8590"))

    def test_a_replacing_connection_keeps_the_state_and_never_blinks_offline(self):
        first = self.raw()
        first.send_text(json.dumps({"t": "state", "status": "away", "activity": "in_game", "realm": "nzoth"}))
        self.assertTrue(wait_for(lambda: "Away · N" in (self.friend.line(self.pname) or ""), 4))
        before = self.friend.dot(self.pname)
        self.raw()                                                        # the hand-over: replaces the first and says nothing yet
        seen = self.lines_for(1.0)
        self.assertNotIn("Offline", seen, seen)
        self.assertEqual(self.friend.dot(self.pname), before)

    def test_an_invisible_player_stays_invisible_through_hand_over_and_reconnect(self):
        first = self.raw()
        first.send_text(json.dumps({"t": "state", "status": "invisible"}))
        time.sleep(0.3)
        self.raw()                                                        # replaces the first, silent
        seen = self.lines_for(1.0)
        third = self.raw()                                                # another, silent
        third.send_text(json.dumps({"t": "state", "status": "invisible"}))
        seen += self.lines_for(1.0)
        self.assertEqual(set(seen), {"Offline"}, seen)
        time.sleep(2.5)
        self.assertTrue(self.friend.line(self.pname).startswith("Offline"))


if __name__ == "__main__":
    unittest.main()
