"""owner/name instead of a full address, in the custom mod and addon windows.

The network is a table of answers behind ``secure_urlopen``: what a host is asked, and what the player is then shown, are the
real code.
"""

import io
import json
import threading
import time
import unittest
import urllib.error
from unittest import mock

from equpdater.core import repo_lookup
from equpdater.core.custom_service import CustomSourceService
from equpdater.core.repo_lookup import shorthand
from equpdater.core.tasks import TaskManager
from tests.test_v3_core import Pump
from tests.test_v3_qt import HAVE_QT, Base, pump, walk

GITHUB = "https://api.github.com/repos/{}"
GITLAB = "https://gitlab.com/api/v4/projects/{}"
GITEA = "https://gitea.com/api/v1/repos/{}"
CODEBERG = "https://codeberg.org/api/v1/repos/{}"
OCTOWOW = "https://octowow.st/git/api/v1/repos/{}"
CHALLENGE = b"<html><head><title>Just a moment...</title></head><body>DDoS protection by BlazingFast</body></html>"


def repo(name, **more):
    return {"full_name": name, "description": "A bag addon", "pushed_at": "2026-11-02T10:00:00Z", "fork": False, **more}


class Web:
    """``answers``: URL -> dict (JSON), bytes, an HTTP status, an exception, or an Event to hang on. Anything else is a 404."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __call__(self, req, timeout=None, allowed_hosts=None):
        url = req.full_url
        self.asked.append(url)
        answer = self.answers.get(url, 404)
        if isinstance(answer, threading.Event):
            answer.wait(10)
            answer = 404
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            raise urllib.error.HTTPError(url, answer, "no", {}, io.BytesIO())
        response = io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())
        response.headers = {}
        return response


def on_web(test, answers):
    web = Web(answers)
    patch = mock.patch("equpdater.core.errors.secure_urlopen", web)
    patch.start()
    test.addCleanup(patch.stop)
    return web


class TestShorthand(unittest.TestCase):
    def test_only_an_owner_and_a_name(self):
        for text in ("Equadis/EqUI", " Equadis/EqUI/ ", "Equadis/EqUI.git"):
            self.assertEqual(shorthand(text), "Equadis/EqUI", text)
        for text in ("", "EqUI", "Equadis/", "a/b/c", "https://github.com/Equadis/EqUI", "github.com/Equadis", "www.codeberg.org/me",
                     "octowow.st/git", "Equadis/Eq UI", "Equadis/..", "Equadis/EqUI?x=1", "Equadis/EqUI#x", "Equadis\\EqUI", "me@host/x"):
            self.assertIsNone(shorthand(text), text)


class LookUp(unittest.TestCase):
    def setUp(self):
        self.pump = Pump()
        self.tasks = TaskManager(2, self.pump)
        self.addCleanup(self.tasks.shutdown)
        self.svc = CustomSourceService(mock.Mock(), self.tasks)
        self.went = []

    def look_up(self, answers, name="me/Bags", kind="addon"):
        self.web = on_web(self, answers)
        self.assertTrue(self.svc.look_up(name, kind, self.went.append))
        self.assertTrue(self.svc.busy)
        self.pump.drain(self.tasks)
        self.assertFalse(self.svc.busy)

    def places(self):
        return [r.ref.url for r in self.svc.repos]


class TestLookUp(LookUp):
    def test_an_addon_is_looked_for_on_every_host_and_a_mod_where_mods_can_come_from(self):
        self.look_up({})
        self.assertCountEqual(self.web.asked, [u.format("me/Bags") for u in (GITHUB, GITEA, CODEBERG, OCTOWOW)]
                              + [GITLAB.format("me%2FBags")])
        self.look_up({}, kind="mod")
        self.assertCountEqual(self.web.asked, [u.format("me/Bags") for u in (GITHUB, CODEBERG, OCTOWOW)])

    def test_the_only_match_goes_on_as_its_full_address_spelled_as_its_owner_spells_it(self):
        self.look_up({OCTOWOW.format("me/bags"): repo("Me/Bags")}, name="me/bags")
        self.assertEqual(self.went, ["https://octowow.st/git/Me/Bags"])
        self.assertEqual(self.svc.repos, [])

    def test_several_matches_are_never_decided_for_the_player(self):
        self.look_up({GITHUB.format("me/Bags"): repo("me/Bags", parent={"full_name": "shagu/Bags"}),
                      GITLAB.format("me%2FBags"): {"path_with_namespace": "me/Bags", "description": None,
                                                    "last_activity_at": "2025-01-05T00:00:00Z"}})
        self.assertEqual(self.went, [])
        self.assertEqual(self.places(), ["https://github.com/me/Bags", "https://gitlab.com/me/Bags"])
        first, second = self.svc.repos
        self.assertEqual((first.description, first.updated, first.fork_of), ("A bag addon", "2026-11-02", "shagu/Bags"))
        self.assertEqual((second.description, second.updated, second.fork_of), ("", "2025-01-05", ""))

    def test_no_match_says_where_it_looked(self):
        self.look_up({})
        self.assertEqual((self.went, self.svc.repos, self.svc.unchecked), ([], [], ""))
        self.assertEqual(self.svc.status[1], "err")
        for host in ("me/Bags", "GitHub", "GitLab", "Gitea", "Codeberg", "OctoWoW Git"):
            self.assertIn(host, self.svc.status[0])

    def test_hosts_that_cannot_be_checked_are_named_and_the_match_waits_for_a_yes(self):
        self.look_up({GITHUB.format("me/Bags"): 429, GITLAB.format("me%2FBags"): OSError("cut"), GITEA.format("me/Bags"): ["odd"],
                      OCTOWOW.format("me/Bags"): CHALLENGE, CODEBERG.format("me/Bags"): repo("me/Bags")})
        self.assertEqual(self.went, [])
        self.assertEqual(self.places(), ["https://codeberg.org/me/Bags"])
        self.assertIn("GitHub is limiting requests", self.svc.unchecked)
        for host in ("GitLab", "Gitea", "OctoWoW Git"):
            self.assertIn(f"{host} could not be checked.", self.svc.unchecked)
        self.assertNotIn("Codeberg", self.svc.unchecked)
        self.assertEqual(len(self.web.asked), 5, "a host that refused was asked again")

    def test_a_host_that_could_not_be_checked_is_not_said_to_lack_the_repository(self):
        self.look_up({GITHUB.format("me/Bags"): 429})
        self.assertNotIn("GitHub", self.svc.status[0])
        self.assertIn("GitHub", self.svc.unchecked)
        with mock.patch("equpdater.core.errors.secure_urlopen", side_effect=OSError("offline")):
            self.svc.look_up("me/Bags", "addon", self.went.append)
            self.pump.drain(self.tasks)
        self.assertIn("could not be looked up", self.svc.status[0])

    def test_a_host_that_hangs_does_not_hold_the_others_back(self):
        hang = threading.Event()
        self.addCleanup(hang.set)
        on_web(self, {GITHUB.format("me/Bags"): repo("me/Bags"), CODEBERG.format("me/Bags"): hang})
        began = time.monotonic()
        result = repo_lookup.search("me/Bags", limit=0.5)
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual([f.ref.url for f in result.found], ["https://github.com/me/Bags"])
        self.assertEqual(result.unchecked, ["Codeberg did not answer in time. Try again later."])

    def test_a_repository_that_now_has_another_name_is_shown_first(self):
        self.look_up({GITHUB.format("me/Bags"): repo("someone-else/Bags2")})
        self.assertEqual(self.went, [])
        self.assertEqual(self.places(), ["https://github.com/someone-else/Bags2"])

    def test_an_answer_cannot_point_somewhere_else(self):
        self.look_up({GITHUB.format("me/Bags"): repo("../../evil.example/x", html_url="https://evil.example/x"),
                      CODEBERG.format("me/Bags"): repo("me/Bags", html_url="https://evil.example/me/Bags",
                                                       clone_url="https://evil.example/me/Bags.git")})
        self.assertEqual(self.places(), ["https://codeberg.org/me/Bags"])

    def test_an_answer_to_a_name_that_was_since_changed_is_dropped(self):
        on_web(self, {GITHUB.format("me/Bags"): repo("me/Bags")})
        self.svc.look_up("me/Bags", "addon", self.went.append)
        self.svc.link_changed("me/Bag", "addon")
        self.pump.drain(self.tasks)
        self.assertEqual((self.went, self.svc.repos), ([], []))

    def test_a_release_found_for_a_link_that_was_since_changed_is_dropped(self):
        svc = CustomSourceService(mock.Mock(), self.tasks, release=lambda src: {"assets": [{"name": src["repo"] + ".dll"}]})
        svc.find("https://github.com/o/Old")
        svc.link_changed("https://github.com/o/New")
        svc.find("https://github.com/o/New")
        self.pump.drain(self.tasks)
        self.assertEqual((svc.src["repo"], svc.choices), ("New", ["New.dll"]))


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestWindow(Base):
    TWO = {GITHUB.format("me/Bags"): repo("me/Bags", description="<img src='https://evil.example/x.png'>bags"),
           CODEBERG.format("me/Bags"): repo("me/Bags")}

    def open(self, kind, answers):
        p = self.start()
        self.settle_news()
        on_web(self, answers)
        self.bridge, self.host = p["custom"], p["custom"].host
        self.installed = []
        self.host._addon_apply = lambda recs, force=False: self.installed.append(recs[0]["git"])
        self.bridge.open(kind)
        pump(300)

    def look_up(self, text="me/Bags"):
        self.bridge.linkChanged(text)
        self.bridge.submit(text)
        pump(until=lambda: not self.bridge.busy, limit=8000)
        pump(200)

    def shown(self, name):
        return [i for i in walk(self.win.property("contentItem")) if i.objectName() == name and i.isVisible()]

    def test_one_match_installs_like_a_typed_address(self):
        self.open("addon", {GITHUB.format("me/Bags"): repo("me/Bags")})
        self.look_up()
        self.assertEqual(self.installed, ["https://github.com/me/Bags"])
        self.assertFalse(self.bridge.isOpen)
        self.assertEqual(self.qml_errors(), [])

    def test_the_player_picks_one_of_several_in_the_same_window(self):
        self.open("addon", self.TWO)
        self.look_up()
        self.assertEqual((self.installed, self.bridge.isOpen), ([], True))
        self.assertEqual((len(self.shown("repoCard")), len(self.shown("customSubmit"))), (2, 0))
        self.shown("useRepo")[1].metaObject().invokeMethod(self.shown("useRepo")[1], "clicked")
        pump(200)
        self.assertEqual(self.installed, ["https://codeberg.org/me/Bags"])
        self.assertFalse(self.bridge.isOpen)
        self.assertEqual(self.qml_errors(), [])

    def test_typing_again_puts_the_list_away(self):
        self.open("addon", self.TWO)
        self.look_up()
        self.bridge.linkChanged("me/Bag")
        pump(200)
        self.assertEqual((len(self.shown("repoCard")), len(self.shown("customSubmit"))), (0, 1))

    def test_a_window_closed_during_the_lookup_installs_nothing(self):
        self.open("addon", {GITHUB.format("me/Bags"): repo("me/Bags")})
        self.bridge.submit("me/Bags")
        self.bridge.close()
        self.settle_news()
        self.assertEqual(self.installed, [])

    def test_a_mod_goes_on_to_the_warning_with_its_release(self):
        self.open("mod", self.TWO)
        self.bridge.service._release = lambda src: {"tag_name": "v1", "assets": [{"name": "Bags.dll"}]}
        asked = []
        self.host.dialogs.ask_yes_no = lambda title, body, **k: asked.append(body)
        self.look_up()
        self.assertEqual(asked, [])
        self.bridge.useRepo("https://codeberg.org/me/Bags")
        pump(until=lambda: bool(asked), limit=8000)
        self.assertIn("codeberg.org/me/Bags", asked[0])
        self.assertEqual(self.shown("repoCard"), [])
        self.assertEqual(self.lst("customLink").property("text"), "https://codeberg.org/me/Bags")


if __name__ == "__main__":
    unittest.main()
