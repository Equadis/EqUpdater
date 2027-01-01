"""The chat window, the unread mark, muting, the sound rules and the time format, in the real interface."""

import unittest

from tests.test_v3_qt import pump
from tests.test_v3_social_qt import HAVE_QT, Social, find

if HAVE_QT:
    from PySide6.QtCore import QMetaObject, QObject


class Link:
    """A connected service: records what would be sent."""

    def __init__(self):
        self.sent = []

    def send(self, obj):
        self.sent.append(obj)
        return True


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class TestChatWindow(Social):
    def tearDown(self):
        if hasattr(self, "p"):
            self.p["chat"].close()                 # a conversation left open would log while its window is destroyed, in a later test
            pump(100)
        super().tearDown()

    def ready(self, names=("Thrall", "Jaina")):
        p = self.start()
        self.seed(p, names)
        chat = p["chat_service"]
        chat.who = lambda: "Me"
        chat.provider = type("Provider", (), {})()
        chat.provider.chat_ready = True
        self.sent = []
        chat.provider.send_message = lambda *a: self.sent.append(a) or True
        self.pings = []
        p["chat"].play = lambda: self.pings.append(1)
        pump(150)
        return p

    def fid(self, p, name):
        return next(f.id for f in p["friend_book"].all() if f.label == name)

    def deliver(self, p, n, name, text, ts=None):
        p["chat_service"].receive([{"id": n, "from": name, "body": text, "ts": (ts or 1_790_000_000) * 1000}])
        pump(150)

    def badge(self):
        item = find(self.win, "unreadBadge")
        return item if item is not None and item.property("visible") else None

    def test_unread_badge_counts_to_99_and_clears_when_opened(self):
        p = self.ready(("Thrall",))
        self.assertIsNone(self.badge())
        self.deliver(p, 1, "Thrall", "one")
        self.assertEqual(find(self.win, "unreadText").property("text"), "1")
        for n in range(2, 121):
            p["chat_service"].receive([{"id": n, "from": "Thrall", "body": "x", "ts": 1}])
        pump(150)
        self.assertEqual(find(self.win, "unreadText").property("text"), "99")
        p["chat"].openChat(self.fid(p, "Thrall"))
        pump(200)
        self.assertIsNone(self.badge())
        self.assertEqual(self.qml_errors(), [])

    def test_the_conversation_replaces_the_page_unlights_the_tabs_and_close_goes_back(self):
        p = self.ready()
        p["app"].setProperty("tab", "mods")
        pump(150)
        p["chat"].openChat(self.fid(p, "Jaina"))
        pump(250)
        panel, area = find(self.win, "chatPanel"), find(self.win, "pageArea")
        self.assertEqual((panel.property("width"), panel.property("height")), (area.property("width"), area.property("height")))
        self.assertEqual(find(self.win, "chatName").property("text"), "Jaina")
        from tests.test_v3_qt import walk
        tabs = [i for i in walk(find(self.win, "navRow")) if i.property("selected") is not None]
        self.assertEqual((len(tabs), [t for t in tabs if t.property("selected")]), (5, []))
        QMetaObject.invokeMethod(find(self.win, "chatClose"), "clicked")
        pump(500)                                               # it fades out first
        self.assertIsNone(find(self.win, "chatPanel"))
        self.assertEqual(p["app"].property("tab"), "mods")
        self.assertEqual([t.property("text") for t in tabs if t.property("selected")], ["Mods"])
        # a tab click (even the one that was open) and a page change both leave the conversation
        p["chat"].openChat(self.fid(p, "Jaina"))
        pump(150)
        QMetaObject.invokeMethod(next(t for t in tabs if t.property("text") == "Mods"), "clicked")
        pump(150)
        self.assertFalse(p["chat"].open)
        p["chat"].openChat(self.fid(p, "Jaina"))
        p["app"].setProperty("tab", "news")
        pump(150)
        self.assertFalse(p["chat"].open)
        self.assertEqual(self.qml_errors(), [])

    def test_the_conversation_uses_the_nickname_and_its_mark(self):
        p = self.ready()
        p["app"].setProperty("tab", "mods")
        pump(150)
        p["chat"].openChat(self.fid(p, "Jaina"))
        pump(150)
        self.assertFalse(find(self.win, "chatRenamedMark").property("visible"))
        self.assertTrue(p["social"].service.book.set_nickname(self.fid(p, "Jaina"), "Proudmoore"))
        p["social"].changed.emit()
        pump(150)
        self.assertEqual(find(self.win, "chatName").property("text"), "Proudmoore")
        self.assertTrue(find(self.win, "chatRenamedMark").property("visible"))
        self.assertIn("Proudmoore", find(self.win, "chatInput").property("placeholder"))
        self.assertEqual(p["chat"].name, "Jaina")               # messages still go to the account

    def test_the_conversation_fades_in_and_out(self):
        p = self.ready()
        p["chat"].openChat(self.fid(p, "Jaina"))
        pump(40)
        box = find(self.win, "conversation")
        self.assertTrue(0 < box.property("opacity") < 1, box.property("opacity"))
        pump(400)
        self.assertEqual(box.property("opacity"), 1)
        p["chat"].close()
        pump(40)
        self.assertIsNotNone(find(self.win, "chatPanel"))      # still there while it fades
        self.assertTrue(0 < box.property("opacity") < 1, box.property("opacity"))
        pump(400)
        self.assertIsNone(find(self.win, "chatPanel"))
        self.assertEqual(self.qml_errors(), [])

    def test_sending_times_and_the_12_hour_setting(self):
        p = self.ready()
        p["chat"].openChat(self.fid(p, "Thrall"))
        pump(200)
        self.assertTrue(p["chat"].send("hello"))
        self.assertEqual(self.sent[0][:2], ("Thrall", "hello"))
        self.deliver(p, 5, "Thrall", "hi back")
        times = [r["time"] for r in p["chat"].rows if r["kind"] == "message"]
        self.assertTrue(all("M" not in t and len(t) == 5 for t in times), times)
        p["chat"].setTimeFormat("12")
        pump(150)
        self.assertTrue(all(r["time"].endswith(("AM", "PM")) for r in p["chat"].rows if r["kind"] == "message"))
        self.assertEqual(p["settings"].get("time_format"), "12")
        self.assertIn("day", [r["kind"] for r in p["chat"].rows])
        self.assertEqual(self.qml_errors(), [])

    def test_sound_rules_mute_dnd_and_the_open_conversation(self):
        p = self.ready()
        self.deliver(p, 1, "Thrall", "a")
        self.assertEqual(len(self.pings), 1)
        p["chat"].openChat(self.fid(p, "Thrall"))
        pump(200)
        self.assertEqual(find(self.win, "chatMute").property("kind"), "icon.sound")
        p["chat"].toggleMute(self.fid(p, "Thrall"))
        pump(100)
        self.assertEqual(find(self.win, "chatMute").property("kind"), "icon.muted")
        p["chat"].close()
        self.deliver(p, 2, "Thrall", "muted")
        self.deliver(p, 3, "Jaina", "not muted")
        self.assertEqual(len(self.pings), 2)
        p["social_service"].set_status("dnd")
        self.deliver(p, 4, "Jaina", "quiet please")
        self.assertEqual(len(self.pings), 2)
        p["social_service"].set_status("online")
        p["chat"].openChat(self.fid(p, "Jaina"))
        self.deliver(p, 5, "Jaina", "reading")
        self.assertEqual(len(self.pings), 2)
        p["chat"].window_state(True, False)                                  # minimised: no longer being read
        self.deliver(p, 6, "Jaina", "while away")
        self.assertEqual((len(self.pings), p["chat_service"].unread("Jaina")), (3, 1))
        p["chat"].window_state(False, True)
        self.assertEqual(p["chat_service"].unread("Jaina"), 0)

    def test_removing_the_friend_closes_the_conversation_and_rows_have_no_tooltip(self):
        p = self.ready()
        p["chat"].openChat(self.fid(p, "Thrall"))
        pump(150)
        p["social"].removeFriend(self.fid(p, "Thrall"))
        pump(200)
        self.assertFalse(p["chat"].open)
        from tests.test_v3_qt import walk
        row = find(self.win, "friendRow")
        self.assertEqual([i for i in walk(row) if i.property("tip") is not None], [])
        self.assertEqual(self.qml_errors(), [])

    def test_the_no_friends_note_never_overlaps_a_pending_request(self):
        p = self.start()
        pump(150)
        note = find(self.win, "noFriendsNote")
        self.assertTrue(note.property("visible"))
        p["social_service"].set_requests([], ["Firstfriend"])
        pump(200)
        self.assertEqual(p["social_service"].friend_count(), 0)
        self.assertFalse(note.property("visible"))


if __name__ == "__main__":
    unittest.main()
