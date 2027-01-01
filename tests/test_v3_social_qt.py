"""Social features in the interface: account chip, sidebar, add-friend dialog, settings, skins."""

import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from tests.test_v3_qt import Base, HAVE_QT, pump, walk

if HAVE_QT:
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt

from equpdater.core import account as A
from equpdater.core import presence as P


def find(win, name):
    return next((i for i in walk(win.property("contentItem")) if i.objectName() == name), None)


class FakeAuth(A.AuthProvider):
    """A stand-in provider for the *interface* tests. It is not a service and is never the default."""
    id, name, available = "fake", "Fake", True
    avatar_hosts = ("cdn.example.test",)
    profile_url = "https://octowow.st/forum/profile"

    def start(self, open_browser, cancel, timeout=180.0):
        return A.Tokens("acc", "ref", time.time() + 3600)

    def refresh(self, tokens):
        return tokens

    def profile(self, tokens):
        return A.Profile("Thrallfan", "1", "")


class Social(Base):
    def seed(self, p, names=("Thrall", "Jaina", "Arthas")):
        for n in names:
            self.assertEqual(p["social_service"].add_friend(n), "")

    def rows(self, p):
        return [p["social"].lm.item_at(i) for i in range(p["social"].lm.rowCount())]


class TestAccountChip(Social):
    def test_signed_out_shows_sign_in_and_create_account(self):
        p = self.start()
        pump(100)
        self.assertTrue(find(self.win, "signInButton").property("visible"))
        self.assertTrue(find(self.win, "createAccountLink").property("visible"))
        self.assertFalse(find(self.win, "accountMenuButton").property("visible"))
        self.assertEqual(self.qml_errors(), [])

    def test_with_no_service_sign_in_explains_instead_of_pretending(self):
        p = self.start()
        asked = []
        p["dialog"].auto = lambda kind, title, body: asked.append((kind, body)) or True
        self.assertFalse(p["account"].available)
        p["account"].signIn()
        self.assertEqual(asked[0][0], "info")
        self.assertIn("not published", asked[0][1])
        self.assertIn("will not ask for your forum password", asked[0][1])
        self.assertFalse(p["account"].signedIn)
        self.assertEqual(p["account"].state, "signed_out")
        self.assertIsNone(p["account_service"].store.get(A.SERVICE, p["account_service"].key))

    def test_create_account_opens_the_official_site_only(self):
        p = self.start()
        with mock.patch("equpdater.qtui.social_bridge._open_url") as opened:
            p["account"].createAccount()
        opened.assert_called_once_with("https://octowow.st/login")

    def test_signing_in_signing_out_and_the_status_menu_with_a_provider(self):
        p = self.start()
        svc = p["account_service"]
        svc.provider = FakeAuth()
        p["account"].changed.emit()
        p["account"].signIn()
        pump(until=lambda: p["account"].signedIn, limit=5000)
        pump(100)
        self.assertEqual(p["account"].username, "Thrallfan")
        self.assertTrue(find(self.win, "accountMenuButton").property("visible"))
        self.assertFalse(find(self.win, "signInButton").property("visible"))
        self.assertIn("acc", svc.store.get(A.SERVICE, svc.key))
        self.assertEqual(p["account"].avatarUrl, "")                       # no avatar given: initials
        svc.profile = A.Profile("Thrallfan", "1", "https://cdn.example.test/a.png")
        self.assertEqual(p["account"].avatarUrl, "https://cdn.example.test/a.png")   # https, a host the service named
        svc.profile = A.Profile("Thrallfan", "1", "")
        dot = find(self.win, "accountStatusDot")
        online = dot.property("color").name()
        p["account"].setStatus("dnd")
        pump(150)
        self.assertEqual(p["account"].status, "dnd")
        self.assertNotEqual(dot.property("color").name(), online)
        self.assertEqual(dot.property("color").name().lower(), P.COLOURS[P.DND].lower())
        p["account"].setStatus("invisible")
        pump(150)
        self.assertEqual(dot.property("color").name().lower(), P.COLOURS[P.OFFLINE].lower())
        p["account"].signOut()
        pump(until=lambda: not p["account"].signedIn, limit=5000)
        self.assertIsNone(svc.store.get(A.SERVICE, svc.key))
        pump(100)
        self.assertTrue(find(self.win, "signInButton").property("visible"))
        self.assertEqual(self.qml_errors(), [])

    def test_an_avatar_from_a_host_the_service_did_not_name_is_not_loaded(self):
        p = self.start()
        svc = p["account_service"]
        svc.provider = FakeAuth()
        svc.profile = A.Profile("X", "1", "https://evil.example.test/a.png")
        svc.state = A.SIGNED_IN
        self.assertEqual(p["account"].avatarUrl, "")
        svc.profile = A.Profile("X", "1", "http://cdn.example.test/a.png")             # not https
        self.assertEqual(p["account"].avatarUrl, "")

    def test_a_saved_session_is_restored_off_the_gui_thread_and_a_dead_one_is_dropped(self):
        p = self.start()
        svc = p["account_service"]
        svc.provider = FakeAuth()
        svc.store.set(A.SERVICE, svc.key, A.Tokens("acc", "ref", time.time() + 3600).dumps())
        p["account"].restore()
        pump(until=lambda: p["account"].verified, limit=5000)
        self.assertTrue(p["account"].signedIn)
        self.assertEqual(p["account"].username, "Thrallfan")

        import sys
        live_error = sys.modules[type(svc).__module__].AuthError     # other tests reload modules: use the service's own class

        class Dead(FakeAuth):
            def profile(self, tokens):
                raise live_error("rejected", "Your sign-in has expired. Please sign in again.")
        pump(until=lambda: not p["tasks"].running("account:restore"), limit=3000)   # the first job has fully ended
        svc.provider = Dead()
        svc.state, svc.message, svc.verified = A.SIGNED_OUT, "", False
        p["account"].restore()
        pump(until=lambda: p["account"].message != "" and not p["account"].signedIn, limit=5000)
        self.assertFalse(p["account"].signedIn)
        self.assertIsNone(svc.store.get(A.SERVICE, svc.key))

    def test_the_account_menu_and_chip_work_in_every_skin(self):
        p = self.start()
        p["account_service"].provider = FakeAuth()
        p["account"].signIn()
        pump(until=lambda: p["account"].signedIn, limit=5000)
        for sid in p["manager"].skins:
            p["settings_bridge"].setSkin(sid)
            pump(100)
            QMetaObject.invokeMethod(find(self.win, "accountChip"), "openMenu")
            pump(100)
        self.assertEqual(self.qml_errors(), [])


class TestSidebar(Social):
    PAGES = ("news", "tweaks", "addons", "mods", "mpq")

    def test_the_sidebar_is_visible_on_every_page_in_every_skin(self):
        p = self.start()
        for sid in sorted(p["manager"].skins):
            p["settings_bridge"].setSkin(sid)
            for page in self.PAGES:
                p["app"].tab = page
                pump(60)
                side = find(self.win, "socialSidebar")
                self.assertTrue(side.property("visible"), (sid, page))
                self.assertGreater(side.property("width"), 150, (sid, page))
        self.assertEqual(self.qml_errors(), [])

    def test_the_removed_controls_do_not_exist(self):
        p = self.start()
        self.seed(p)
        pump(100)
        for name in ("sidebarCollapse", "sidebarExpand", "sortButton"):
            self.assertIsNone(find(self.win, name), name)
        for attr in ("collapsed", "toggleCollapsed", "enabled", "realms", "realmFilter", "setRealmFilter", "sort",
                     "setSort", "values", "setSetting", "autoAwayChoices", "intervalChoices", "skinDefaultExpanded"):
            self.assertFalse(hasattr(p["social"], attr), attr)
        texts = {str(i.property("text")) for i in walk(find(self.win, "socialSidebar")) if i.property("text") is not None}
        for banned in ("All", "N'Zoth", "Y'Shaarj", "C'Thun", "‹", "›", "Sort: Status", "Sort"):
            self.assertNotIn(banned, texts, banned)
        self.assertIsNotNone(find(self.win, "addFriendButton"))       # the + beside FRIENDS
        self.assertIn("Friends", texts)

    def test_the_sidebar_has_a_fixed_width_that_leaves_the_pages_their_room(self):
        p = self.start()
        for width in (860, 1000, 1280):
            self.win.setProperty("width", width)
            pump(120)
            side = find(self.win, "socialSidebar")
            area = find(self.win, "pageArea")
            self.assertLessEqual(side.property("width"), 260)
            s = side.mapToScene(side.boundingRect().topLeft()).x()
            a_right = area.mapToScene(area.boundingRect().topLeft()).x() + area.property("width")
            self.assertLessEqual(a_right, s, width)                       # the pages end before the sidebar starts

    def test_the_friends_list_is_kept_between_runs(self):
        data = tempfile.mkdtemp(prefix="equ-soc-")
        self.addCleanup(shutil.rmtree, data, True)
        p = self.start(data_dir=data)
        self.seed(p)
        self.stop()
        del self.engine
        p2 = self.start(data_dir=data)
        names = sorted(r["name"] for r in self.rows(p2) if r["kind"] == "friend")
        self.assertEqual(names, ["Arthas", "Jaina", "Thrall"])

    def test_no_service_means_unavailable_statuses_and_zero_requests(self):
        p = self.start(skin="battle-net")
        self.seed(p)
        p["social"].start()
        pump(1500)
        friends = [r for r in self.rows(p) if r["kind"] == "friend"]
        self.assertEqual({r["state"] for r in friends}, {"unknown"})
        self.assertEqual({r["statusLine"] for r in friends}, {"Unavailable"})
        self.assertEqual(p["presence_service"].requests, 0)
        self.assertEqual(p["social"].onlineText, "0 online")
        self.assertEqual([r["title"] for r in self.rows(p) if r["kind"] == "header"], ["Unavailable"])
        self.assertEqual(self.qml_errors(), [])

    def test_search_filters_the_list(self):
        p = self.start()
        self.seed(p)
        p["social"].setSearch("ja")
        self.assertEqual([r["name"] for r in self.rows(p) if r["kind"] == "friend"], ["Jaina"])
        p["social"].setSearch("")
        self.assertEqual(p["social"].friendCount, 3)
        field = find(self.win, "friendSearch")
        QMetaObject.invokeMethod(field, "edited", Qt.DirectConnection, Q_ARG(str, "thr"))     # typing in the field
        pump(60)
        self.assertEqual([r["name"] for r in self.rows(p) if r["kind"] == "friend"], ["Thrall"])


class TestFriendActions(Social):
    def test_add_friend_by_forum_name_with_duplicates_refused(self):
        p = self.start()
        self.assertEqual(p["social"].addFriend("Thrall"), "")
        self.assertIn("already", p["social"].addFriend("thrall"))
        self.assertNotEqual(p["social"].addFriend("x"), "")
        self.assertEqual(p["social"].friendCount, 1)

    def test_the_dialog_asks_only_for_a_username_and_reports_errors(self):
        p = self.start()
        p["social"].openAdd()
        pump(150)
        self.assertTrue(find(self.win, "addFriendOverlay").property("visible"))
        for gone in ("friendForumField", "realm_nzoth"):
            self.assertIsNone(find(self.win, gone), gone)
        field, confirm = find(self.win, "friendNameField"), find(self.win, "addFriendConfirm")
        field.setProperty("text", "x")
        QMetaObject.invokeMethod(confirm, "clicked")
        pump(100)
        self.assertTrue(find(self.win, "addFriendError").property("visible"))
        self.assertTrue(find(self.win, "addFriendOverlay").property("visible"))
        field.setProperty("text", "Thrall")
        QMetaObject.invokeMethod(confirm, "clicked")
        pump(150)
        self.assertEqual(p["social"].friendCount, 1)
        self.assertTrue(find(self.win, "addFriendSent").property("visible"))               # concise feedback; the dialog stays
        self.assertEqual(field.property("text"), "")
        self.assertTrue(find(self.win, "addFriendOverlay").property("visible"))

    def test_the_dialog_has_an_x_a_username_field_and_one_button_and_no_cancel(self):
        from PySide6.QtCore import QMetaObject, Qt
        from PySide6.QtTest import QTest
        p = self.start()
        p["social"].openAdd()
        pump(150)
        ov = find(self.win, "addFriendOverlay")
        self.assertEqual(find(self.win, "friendNameField").property("placeholder"), "Username")
        self.assertEqual(find(self.win, "addFriendConfirm").property("text"), "Send Friend Request")
        texts = [b.property("text") for b in ov.findChildren(QObject) if b.property("text") is not None]
        self.assertNotIn("Cancel", texts)
        self.assertFalse(find(self.win, "addFriendConfirm").property("enabled"))              # nothing typed yet
        QMetaObject.invokeMethod(find(self.win, "addFriendClose"), "clicked")
        pump(300)                                                                             # it fades
        self.assertFalse(ov.property("visible"))
        p["social"].openAdd()
        pump(150)
        QTest.keyClick(self.win, Qt.Key_Escape)
        pump(300)
        self.assertFalse(ov.property("visible"))

    def test_favourite_and_unfavourite_and_remove(self):
        p = self.start()
        self.seed(p)
        jaina = next(r for r in self.rows(p) if r.get("name") == "Jaina")
        p["social"].toggleFavourite(jaina["id"])
        pump(100)
        rows = self.rows(p)
        self.assertEqual(rows[0]["title"], "Favorites")
        self.assertEqual(rows[1]["name"], "Jaina")
        self.assertTrue(rows[1]["favourite"])
        p["social"].toggleFavourite(jaina["id"])
        self.assertNotIn("Favorites", [r["title"] for r in self.rows(p) if r["kind"] == "header"])
        p["social"].removeFriend(jaina["id"])
        self.assertEqual(sorted(r["name"] for r in self.rows(p) if r["kind"] == "friend"), ["Arthas", "Thrall"])
        self.assertEqual(p["social"].copyText(next(r["id"] for r in self.rows(p) if r.get("name") == "Arthas")), "Arthas")

    def test_the_context_menu_has_exactly_the_conventional_entries(self):
        p = self.start()
        self.seed(p)
        menu = self.win.findChild(QObject, "friendMenu")
        entries = menu.property("entries")
        entries = entries.toVariant() if hasattr(entries, "toVariant") else entries
        self.assertEqual([e.get("label") for e in entries if not e.get("separator")],
                         ["Message", "Mute", "Favorite", "Rename", "Remove Friend"])

    def test_rename_fills_applies_reopens_and_clears(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        p = self.start()
        self.seed(p)
        fid = next(r for r in self.rows(p) if r.get("name") == "Jaina")["id"]
        row = lambda: next(r for r in self.rows(p) if r.get("id") == fid)          # noqa: E731

        def open_window():
            p["social"].openRename(fid)
            pump(250)
            return find(self.win, "renameField")

        self.assertEqual(open_window().property("text"), "")                         # not renamed: their name is only the hint
        for ch in "Proudmoore":
            QTest.keyClick(self.win, ch)
        QTest.keyClick(self.win, Qt.Key_Return)
        pump(150)
        self.assertEqual((row()["name"], row()["renamed"]), ("Proudmoore", True))
        self.assertEqual(open_window().property("text"), "Proudmoore")
        for _ in "Proudmoore":                                                       # typing works at once on reopening
            QTest.keyClick(self.win, Qt.Key_Backspace)
        QTest.keyClick(self.win, Qt.Key_Return)
        pump(150)
        self.assertEqual((row()["name"], row()["renamed"]), ("Jaina", False))
        self.assertEqual(self.qml_errors(), [])

    def test_friend_rows_and_dialogs_render_in_every_skin(self):
        p = self.start()
        self.seed(p)
        for sid in p["manager"].skins:
            p["settings_bridge"].setSkin(sid)
            pump(120)
            p["social"].openAdd()
            pump(120)
            p["social"].closeAdd()
            pump(60)
        self.assertEqual(self.qml_errors(), [])


class TestPresenceInTheInterface(Social):
    def fixture(self, data):
        path = os.path.join(tempfile.mkdtemp(prefix="equ-pres-"), "presence.json")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        with open(path, "w") as f:
            json.dump(data, f)
        os.environ["EQU3_PRESENCE_FIXTURE"] = path
        self.addCleanup(os.environ.pop, "EQU3_PRESENCE_FIXTURE", None)
        return path

    def click(self, item):
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtTest import QTest
        pt = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))

    def test_states_colours_and_status_lines_from_a_service(self):
        self.fixture({"thrall": {"game": "in_game", "launcher": "online", "realm": "nzoth"},
                      "jaina": {"launcher": "away"}, "arthas": {"game": "offline"},
                      "illidan": {"launcher": "dnd"}, "tyrande": {"launcher": "online"}})
        data = tempfile.mkdtemp(prefix="equ-soc-")
        self.addCleanup(shutil.rmtree, data, True)
        p = self.start(data_dir=data, skin="battle-net")
        self.seed(p, ("Thrall", "Jaina", "Arthas", "Illidan", "Tyrande"))
        p["social"].start()
        pump(until=lambda: p["presence_service"].requests > 0, limit=6000)
        pump(300)
        by = {r["name"]: r for r in self.rows(p) if r["kind"] == "friend"}
        self.assertEqual(by["Thrall"]["statusLine"], "In-game · N'Zoth")
        self.assertEqual(by["Thrall"]["dot"].lower(), "#3ddc84")
        self.assertEqual(by["Jaina"]["dot"].lower(), "#f2c744")
        self.assertEqual(by["Illidan"]["statusLine"], "DND")
        self.assertEqual(by["Illidan"]["dot"].lower(), "#ef5350")
        self.assertEqual(by["Tyrande"]["statusLine"], "In Launcher")
        self.assertEqual(by["Arthas"]["statusLine"], "Offline")
        self.assertEqual(p["social"].onlineText, "4 online")
        for r in by.values():
            for key in ("charClass", "level", "guild", "zone", "detail", "nameColour"):
                self.assertNotIn(key, r)
        self.assertEqual(self.qml_errors(), [])

    def test_the_status_dot_menu_has_the_four_choices_with_the_conventional_colours(self):
        p = self.start()
        p["account_service"].provider = FakeAuth()
        p["account"].signIn()
        pump(until=lambda: p["account"].signedIn, limit=5000)
        pump(150)
        choices = list(p["account"].statusChoices)
        self.assertEqual([c["label"] for c in choices], ["Online", "Away", "Do Not Disturb", "Invisible"])
        self.assertEqual([c["dot"].lower() for c in choices], ["#3ddc84", "#f2c744", "#ef5350", "#7d8590"])
        menu = self.win.findChild(QObject, "statusMenu")
        self.assertIsNotNone(menu)
        hit = find(self.win, "statusDotButton")
        self.assertTrue(hit.property("visible"))
        self.click(hit)
        pump(250)
        self.assertTrue(menu.property("visible"))                                          # clicking the dot opens it
        for choice, colour in (("away", "#f2c744"), ("dnd", "#ef5350"), ("invisible", "#7d8590"), ("online", "#3ddc84")):
            p["account"].setStatus(choice)
            pump(100)
            self.assertEqual(find(self.win, "accountStatusDot").property("color").name().lower(), colour)

    def test_invisible_is_published_as_invisible_and_everything_still_works(self):
        self.fixture({"thrall": {"launcher": "online"}})
        data = tempfile.mkdtemp(prefix="equ-soc-")
        self.addCleanup(shutil.rmtree, data, True)
        p = self.start(data_dir=data)
        self.seed(p, ("Thrall",))
        prov = p["presence_service"].provider
        type(prov).published.clear()
        p["social_service"].set_status("invisible")
        sent = type(prov).published[-1]
        self.assertEqual((sent.status, sent.activity, sent.realm), ("invisible", "launcher", ""))
        p["presence_service"].poll()                                                       # friends still load
        pump(100)
        self.assertEqual(next(r for r in self.rows(p) if r["kind"] == "friend")["statusLine"], "In Launcher")
        self.assertEqual(p["social_service"].status, "invisible")

    def test_a_service_outage_keeps_the_last_data(self):
        path = self.fixture({"thrall": {"game": "in_game", "realm": "nzoth"}})
        p = self.start(skin="battle-net")
        self.seed(p, ("Thrall",))
        p["social"].start()
        pump(until=lambda: p["presence_service"].last_ok > 0, limit=6000)
        with open(path, "w") as f:
            json.dump({"__fail__": True}, f)
        p["presence_service"].poll()
        pump(100)
        row = next(r for r in self.rows(p) if r.get("name") == "Thrall")
        self.assertEqual(row["state"], "in_game")


class TestNoSocialSettings(Social):
    def settings_texts(self):
        ov = find(self.win, "settingsOverlay")
        return [str(i.property("text")) for i in walk(ov) if i.property("text") not in (None, "")]

    def test_settings_has_no_social_section_or_controls(self):
        p = self.start()
        QMetaObject.invokeMethod(self.win, "openSettings")
        pump(250)
        texts = self.settings_texts()
        for banned in ("SOCIAL", "Enable social sidebar", "Show my launcher presence", "Show my in-game presence",
                       "Show my current character", "Show my realm", "Show my current zone",
                       "Friend login notifications", "Default presence status",
                       "Set Away automatically when EqUpdater is idle", "Refresh friends every"):
            self.assertNotIn(banned, texts, banned)
        for name in ("socialEnabledToggle", "showLauncherToggle", "showGameToggle", "showCharacterToggle",
                     "showRealmToggle", "showZoneToggle", "notifyToggle", "settingsSignOut"):
            self.assertIsNone(find(self.win, name), name)

    def test_old_social_preferences_are_gone_after_start_up_and_change_nothing(self):
        data = tempfile.mkdtemp(prefix="equ-soc-")
        self.addCleanup(shutil.rmtree, data, True)
        with open(os.path.join(data, "settings.json"), "w") as f:
            json.dump({"_schema": 1, "imported_from_2x": True, "social_enabled": False, "sidebar_collapsed": True,
                       "show_character": True, "show_zone": True, "default_status": "dnd", "friends_realm": "nzoth",
                       "friend_notifications": True, "presence_interval": 900}, f)
        p = self.start(data_dir=data)
        pump(100)
        self.assertTrue(find(self.win, "socialSidebar").property("visible"))            # social_enabled: false is ignored
        self.assertEqual(p["social_service"].status, "online")                           # default_status ignored
        self.assertEqual(p["presence_service"].interval, 5.0)
        for key in ("social_enabled", "sidebar_collapsed", "show_character", "show_zone", "default_status",
                    "friends_realm", "friend_notifications", "presence_interval"):
            self.assertNotIn(key, p["settings"].data, key)



class TestTemporaryLoginAndSharedFriends(Social):
    """The interface against a real test backend (the local Python twin): sign-in by username alone,
    live friends and presence by push."""

    def setUp(self):
        from tests.social_harness import PythonBackend
        self.server = PythonBackend(ttl=3.0, register_per_ip_hour=1000, friend_adds_hour=1000)
        self.addCleanup(self.server.stop)
        os.environ["EQU3_SOCIAL_URL"] = self.server.url
        self.addCleanup(os.environ.pop, "EQU3_SOCIAL_URL", None)

    def other(self, name, **kw):
        from tests.social_harness import Client
        c = Client(self.server, **kw)
        self.addCleanup(c.stop)
        self.assertTrue(c.login(name))
        return c

    def type_into(self, name, text):
        field = find(self.win, name)
        field.setProperty("text", text)
        QMetaObject.invokeMethod(field, "edited", Qt.DirectConnection, Q_ARG(str, text))
        pump(60)

    def sign_in(self, p, name):
        self.type_into("loginNameField", name)
        QMetaObject.invokeMethod(find(self.win, "loginConfirm"), "clicked")
        pump(until=lambda: p["account"].signedIn or p["account"].message != "", limit=8000)
        pump(250)

    def open_login(self, p):
        p["account"].openLogin()
        pump(400)

    def test_the_sign_in_is_a_username_and_a_button_and_nothing_else(self):
        p = self.start()
        pump(100)
        self.assertTrue(p["account"].usernameLogin)
        self.assertFalse(find(self.win, "createAccountLink").property("visible"))      # no accounts to create
        QMetaObject.invokeMethod(find(self.win, "signInButton"), "clicked")
        pump(500)
        overlay = find(self.win, "loginOverlay")
        self.assertTrue(overlay.property("visible"))
        fields = [i for i in walk(overlay) if i.objectName().endswith("Field")]
        self.assertEqual([i.objectName() for i in fields], ["loginNameField"])         # one input
        for gone in ("loginKeyField", "loginRecoveryField", "recoveryToggle", "recoveryDone", "recoveryCodeText"):
            self.assertIsNone(find(self.win, gone), gone)
        buttons = [i for i in walk(overlay) if i.metaObject().className().startswith("SkinButton") and i.isVisible()]
        self.assertEqual([b.property("text") for b in buttons], ["Sign in"])           # one button, no Cancel
        for banned in ("password", "email", "key", "code", "recovery"):
            self.assertFalse([i for i in walk(overlay) if banned in str(i.property("placeholder") or "").lower()
                              or banned in str(i.property("text") or "").lower() and i.objectName() != "loginNameField"], banned)
        for attr in ("requiresKey", "recoveryCode", "showRecovery", "dismissRecovery"):
            self.assertFalse(hasattr(p["account"], attr), attr)
        self.sign_in(p, "Thrallfan")
        self.assertTrue(p["account"].signedIn)
        self.assertEqual(p["account"].username, "Thrallfan")
        self.assertFalse(find(self.win, "loginOverlay").property("visible"))             # straight back to the launcher
        self.assertEqual(self.qml_errors(), [])

    def test_pressing_enter_signs_in(self):
        p = self.start()
        self.open_login(p)
        field = find(self.win, "loginNameField")
        field.setProperty("text", "Entername")
        QMetaObject.invokeMethod(field, "edited", Qt.DirectConnection, Q_ARG(str, "Entername"))
        QMetaObject.invokeMethod(field, "accepted")
        pump(until=lambda: p["account"].signedIn, limit=8000)
        self.assertEqual(p["account"].username, "Entername")

    def test_a_taken_name_is_refused_in_any_case_and_stays_taken(self):
        owner = self.other("Thrallfan")
        owner.logout()                                                                     # offline: still reserved
        p = self.start()
        self.open_login(p)
        for variant in ("THRALLFAN", "thrallfan"):
            self.sign_in(p, variant)
            self.assertFalse(p["account"].signedIn)
            self.assertTrue(find(self.win, "loginOverlay").property("visible"))
            self.assertIn("already registered", find(self.win, "loginError").property("text"))
        self.assertTrue(owner.login("Thrallfan"))                                          # the owner's computer still has it

    def test_the_account_is_remembered_on_this_computer_across_sign_out_and_switching(self):
        p = self.start()
        self.open_login(p)
        self.sign_in(p, "FirstName")
        self.open_login(p)
        self.sign_in(p, "SecondName")
        pump(until=lambda: p["account"].username == "SecondName", limit=6000)
        self.assertEqual(p["account"].username, "SecondName")
        self.open_login(p)
        self.type_into("loginNameField", "firstname")                                     # back, in another case, nothing else typed
        QMetaObject.invokeMethod(find(self.win, "loginConfirm"), "clicked")
        pump(until=lambda: p["account"].username == "FirstName", limit=8000)
        self.assertEqual(p["account"].username, "FirstName")                              # the saved credentials were used

    def test_friends_arrive_by_push_and_show_what_they_are_doing(self):
        from tests.social_harness import SimActivity
        sim = SimActivity(tempfile.mkdtemp(prefix="equ-sim-"))
        self.addCleanup(shutil.rmtree, os.path.dirname(sim.path), True)
        friend = self.other("Jainaprb", activity=sim)
        p = self.start()
        p["social"].start()
        self.open_login(p)
        self.sign_in(p, "Thrallfan")
        added = []
        p["social"].addFinished.connect(added.append)
        p["social"].addFriendAsync("jainaprb")                                            # any case finds the user
        pump(until=lambda: bool(added), limit=8000)
        self.assertEqual(added, [""])                                                     # a request is sent, not a friend added
        self.assertEqual(p["social"].friendCount, 0)
        pump(until=lambda: friend.svc.requests["incoming"] == ["Thrallfan"], limit=6000)
        self.assertEqual(friend.svc.answer_request("Thrallfan", True), "")               # the friend accepts
        pump(until=lambda: p["social"].friendCount == 1, limit=6000)
        pump(until=lambda: any(r.get("statusLine") == "In Launcher" for r in self.rows(p) if r["kind"] == "friend"), limit=6000)
        before = len(friend.http.log)
        sim.set("in_game", "yshaarj")
        friend.svc.refresh_activity()
        pump(until=lambda: any(r.get("statusLine", "") == "In-game · Y'Shaarj" for r in self.rows(p) if r["kind"] == "friend"), limit=6000)
        row = next(r for r in self.rows(p) if r["kind"] == "friend")
        self.assertEqual((row["name"], row["statusLine"]), ("Jainaprb", "In-game · Y'Shaarj"))
        for key in ("charClass", "level", "guild", "zone", "detail"):
            self.assertNotIn(key, row)
        self.assertEqual(p["social"].onlineText, "1 online")
        self.assertEqual(len(friend.http.log), before)                                    # pushed: the friend made no request for it
        # and the other direction: this player changes status, the friend sees it
        pump(until=lambda: friend.names() == ["Thrallfan"], limit=5000)                  # mutual: they see each other
        p["account"].setStatus("dnd")
        self.assertTrue(wait_for_ui(lambda: friend.dot("Thrallfan") == "#ef5350", p))

    def test_adding_an_unknown_user_reports_it_in_the_add_dialog(self):
        p = self.start()
        self.open_login(p)
        self.sign_in(p, "Thrallfan")
        p["social"].openAdd()
        pump(250)
        self.type_into("friendNameField", "Nobodyhere")
        QMetaObject.invokeMethod(find(self.win, "addFriendConfirm"), "clicked")
        pump(until=lambda: find(self.win, "addFriendError").property("visible"), limit=6000)
        self.assertIn("No user", find(self.win, "addFriendError").property("text"))
        self.assertTrue(find(self.win, "addFriendOverlay").property("visible"))

    def test_a_click_on_a_window_never_reaches_what_is_behind_it(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest
        from tests.test_v3_qt import walk
        p = self.start()
        pump(400)
        tabs = [i for i in walk(find(self.win, "navRow")) if i.property("selected") is not None]
        over_tab = tabs[1].mapToScene(QPointF(tabs[1].width() / 2, tabs[1].height() / 2))
        at = QPoint(int(over_tab.x()), int(over_tab.y()))
        p["app"].setProperty("tab", "news")
        p["app"].debugAction.emit("settings")
        pump(900)
        box = find(self.win, "settingsBox")
        self.assertTrue(box.contains(box.mapFromScene(QPointF(at))), "the tab is not under the window: the test proves nothing")
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, at)
        pump(250)
        self.assertEqual(p["app"].property("tab"), "news")
        self.assertTrue(find(self.win, "settingsOverlay").property("shown"))

    def test_the_add_dialog_says_to_sign_in_when_signed_out(self):
        p = self.start()
        p["social"].openAdd()
        pump(250)
        shown = find(self.win, "addFriendError")
        self.assertTrue(shown.property("visible"))
        self.assertEqual(shown.property("text"), "You must sign in to add friends")
        self.type_into("friendNameField", "da")                  # not even a valid name
        pump(100)
        self.assertEqual(shown.property("text"), "You must sign in to add friends")
        self.assertFalse(find(self.win, "addFriendConfirm").property("enabled"))
        self.assertEqual(p["social_service"].add_friend("da"), "You must sign in to add friends")

    def test_when_the_backend_goes_away_the_launcher_carries_on_and_reconnects(self):
        friend = self.other("Jainaprb")
        p = self.start()
        p["social"].start()
        self.open_login(p)
        self.sign_in(p, "Thrallfan")
        self.assertEqual(p["social_service"].add_friend("Jainaprb"), "")
        pump(until=lambda: friend.svc.requests["incoming"] == ["Thrallfan"], limit=6000)
        self.assertEqual(friend.svc.answer_request("Thrallfan", True), "")
        pump(until=lambda: p["social"].friendCount == 1, limit=6000)
        self.server.outage()
        pump(until=lambda: not p["presence_service"].provider.link.connected, limit=6000)
        self.assertEqual(p["social"].friendCount, 1)                                       # the list stays on screen
        self.assertTrue(p["account"].signedIn)
        p["launch"].refresh()
        pump(150)
        self.assertTrue(p["launch"].playText)                                              # the launcher itself is unaffected
        self.server.start()
        pump(until=lambda: p["presence_service"].provider.link.connected, limit=20000)
        self.assertTrue(p["presence_service"].provider.link.connected)
        self.assertEqual(self.qml_errors(), [])


def wait_for_ui(cond, p, timeout=6.0):
    end = time.time() + timeout
    while time.time() < end:
        pump(50)
        if cond():
            return True
    return cond()


if __name__ == "__main__":
    unittest.main()
