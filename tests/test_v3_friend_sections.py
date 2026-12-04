"""The friends list in three sections (Favorites, Online, Offline), the second line of each friend, and last-seen times: what is shown, how it is
ordered, that empty sections are hidden, that nothing is invented, and that an Invisible friend reveals no activity or timestamp."""
import time
import unittest

from equpdater.core import devsocial as D
from equpdater.core import presence as P
from tests.test_v3_social_model import NOW, FakeProvider, Tmp, make


def line(rows, name):
    return next(r for r in rows if r["kind"] == "friend" and r["name"] == name)


class TestSections(Tmp):
    def build(self, spec):
        """spec: name -> (favourite, game, launcher, realm, seconds_ago_last_seen)"""
        prov = FakeProvider()
        import os, tempfile
        svc, book, pres, _p, clock = make(tempfile.mkdtemp(prefix='equ-fs-', dir=self.d), prov)
        for n in spec:
            svc.add_friend(n)
        by = {f.label: f for f in book.all()}
        for n, (fav, game, launcher, realm, ago) in spec.items():
            if fav:
                book.set_favourite(by[n].id, True)
            o = P.Observation(by[n].id, game, launcher, NOW, realm)
            o.last_seen = (NOW - ago) if ago else 0.0
            prov.data[by[n].id] = o
        pres.poll()
        return svc

    def reference(self):
        H, D_ = 3600, 86400
        return self.build({
            "Friend1": (True, "in_game", "online", "cthun", 0),                 # favourite, online in the game
            "Friend2": (True, "offline", "offline", "", 90 * D_),               # favourite, offline: still under Favorites
            "Friend3": (False, "unknown", "away", "", 0),
            "Friend4": (False, "in_game", "dnd", "yshaarj", 0),
            "Friend5": (False, "offline", "offline", "", 6 * H),
            "Friend6": (False, "offline", "offline", "", 4 * D_)})

    def test_the_reference_layout_headers_order_and_lines(self):
        rows = self.reference().rows()
        headers = [(r["title"], r["count"]) for r in rows if r["kind"] == "header"]
        self.assertEqual(headers, [("Favorites", 2), ("Online", 2), ("Offline", 2)])
        order = [r["name"] for r in rows if r["kind"] == "friend"]
        self.assertEqual(order, ["Friend1", "Friend2", "Friend4", "Friend3", "Friend5", "Friend6"])     # in the game first, as before
        lines = {r["name"]: r["statusLine"] for r in rows if r["kind"] == "friend"}
        self.assertEqual(lines["Friend1"], "In-game · C'Thun")
        self.assertEqual(lines["Friend2"], "Offline · 3 months")
        self.assertEqual(lines["Friend3"], "Away")
        self.assertEqual(lines["Friend4"], "DND · Y'Shaarj")
        self.assertEqual(lines["Friend5"], "Offline · 6 hours")
        self.assertEqual(lines["Friend6"], "Offline · 4 days")

    def test_status_colours_are_unchanged(self):
        rows = self.reference().rows()
        dots = {r["name"]: r["dot"].lower() for r in rows if r["kind"] == "friend"}
        self.assertEqual((dots["Friend1"], dots["Friend3"], dots["Friend4"], dots["Friend5"]), ("#3ddc84", "#f2c744", "#ef5350", "#7d8590"))

    def test_a_favourite_is_never_listed_twice(self):
        rows = self.reference().rows()
        names = [r["name"] for r in rows if r["kind"] == "friend"]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual({r["group"] for r in rows if r["kind"] == "friend" and r["favourite"]}, {"favourites"})

    def test_offline_friends_are_ordered_by_most_recently_seen_and_unknown_last(self):
        svc = self.build({"Old": (False, "offline", "offline", "", 400 * 86400), "Recent": (False, "offline", "offline", "", 120),
                          "Never": (False, "offline", "offline", "", 0), "Mid": (False, "offline", "offline", "", 3 * 86400)})
        rows = svc.rows()
        self.assertEqual([r["name"] for r in rows if r["kind"] == "friend"], ["Recent", "Mid", "Old", "Never"])
        lines = {r["name"]: r["statusLine"] for r in rows if r["kind"] == "friend"}
        self.assertEqual(lines["Recent"], "Offline · 2 minutes")
        self.assertEqual(lines["Old"], "Offline · 1 year")
        self.assertEqual(lines["Never"], "Offline")                                 # no recorded time: nothing is invented

    def test_empty_sections_are_hidden(self):
        rows = self.build({"Aaa": (False, "unknown", "online", "", 0)}).rows()
        self.assertEqual([r["title"] for r in rows if r["kind"] == "header"], ["Online"])
        rows = self.build({"Bbb": (True, "offline", "offline", "", 0)}).rows()
        self.assertEqual([r["title"] for r in rows if r["kind"] == "header"], ["Favorites"])

    def test_in_the_game_with_no_realm_still_says_so_and_search_still_filters(self):
        svc = self.build({"Thrall": (False, "in_game", "online", "", 0), "Jaina": (False, "unknown", "online", "", 0)})
        self.assertEqual(line(svc.rows(), "Thrall")["statusLine"], "In-game")
        svc.search = "jai"
        self.assertEqual([r["name"] for r in svc.rows() if r["kind"] == "friend"], ["Jaina"])

    def test_the_realm_is_only_shown_while_in_the_game(self):
        svc = self.build({"Jaina": (False, "unknown", "online", "nzoth", 0)})
        self.assertEqual(line(svc.rows(), "Jaina")["statusLine"], "In Launcher")


class TestRelativeAge(unittest.TestCase):
    def test_units(self):
        cases = [(0, "just now"), (59, "just now"), (60, "1 minute"), (300, "5 minutes"), (3600, "1 hour"), (6 * 3600, "6 hours"),
                 (86400, "1 day"), (4 * 86400, "4 days"), (30 * 86400, "1 month"), (95 * 86400, "3 months"), (365 * 86400, "1 year"),
                 (800 * 86400, "2 years"), (-5, "just now")]
        for seconds, want in cases:
            self.assertEqual(P.relative_age(seconds), want, seconds)


class TestWhatTheServiceTellsUs(unittest.TestCase):
    def test_a_last_seen_time_is_read_in_milliseconds_and_nonsense_is_ignored(self):
        self.assertEqual(D.DevPresenceProvider._seen({"lastSeen": 1_700_000_000_000}), 1_700_000_000.0)
        for bad in ({}, {"lastSeen": None}, {"lastSeen": "soon"}, {"lastSeen": -5}, {"lastSeen": 9e15}):
            self.assertEqual(D.DevPresenceProvider._seen(bad), 0.0, bad)


class TestInvisibleFriendsRevealNothing(unittest.TestCase):
    """Against the reference server: the time friends are given for an Invisible player is the moment they stopped being visible, and it never
    moves while they stay Invisible, however long they are connected."""

    def test_the_last_seen_time_of_an_invisible_player_does_not_move(self):
        import json
        from tests.social_harness import Client, PythonBackend, wait_for
        from tests.social_scenarios import uname
        backend = PythonBackend(ttl=30.0)
        self.addCleanup(backend.stop)
        friend, player = Client(backend), Client(backend)
        self.addCleanup(friend.stop)
        self.addCleanup(player.stop)
        fn, pn = uname("fr"), uname("pl")
        self.assertTrue(friend.login(fn))
        self.assertTrue(player.login(pn))
        player.provider.ensure_link(False)
        friend.svc.add_friend(pn)
        player.svc.answer_request(fn, True)
        self.assertTrue(wait_for(lambda: friend.names() == [pn], 8))

        def seen():
            f = next((x for x in friend.provider.sink.cache.values()), None)
            return f.last_seen if f else 0.0
        ws = player.raw_ws()
        ws.send_text(json.dumps({"t": "state", "status": "online"}))
        self.assertTrue(wait_for(lambda: friend.line(pn) == "In Launcher", 5))
        self.assertEqual(seen(), 0.0)                                              # online: no last-seen is given
        ws.send_text(json.dumps({"t": "state", "status": "invisible"}))            # friends see them vanish now
        self.assertTrue(wait_for(lambda: friend.line(pn).startswith("Offline"), 5))
        self.assertTrue(wait_for(lambda: seen() > 0, 5))
        first = seen()
        self.assertLess(abs(first - time.time()), 30)
        time.sleep(1.2)
        ws.send_text(json.dumps({"t": "state", "status": "invisible", "activity": "in_game", "realm": "nzoth"}))   # hidden activity
        ws.close()                                                                  # disconnecting while Invisible changes nothing
        time.sleep(1.5)
        friend.svc.presence.provider.link.send_text("{}") if False else None
        friend.provider.link and friend.provider.link.ws and friend.provider.link.ws.send_text(json.dumps({"t": "sync"}))
        time.sleep(1.5)
        self.assertEqual(seen(), first, "an Invisible player's last-seen time must not move")


if __name__ == "__main__":
    unittest.main()
