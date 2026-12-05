"""The account picture reaches the launcher. Cause of "the letter E forever": a launcher pointed at the workers.dev address refused every picture
because the service links them on accounts.equadis.dev (its configured public address), and pictures are only loaded from a host the sign-in
service named. These tests cover the allowed hosts, a new picture arriving over the connection (no sign-out needed), a stale cache entry never
beating a newer picture, and the placeholder only when there is no valid picture."""
import unittest

from equpdater.core import account as A
from equpdater.core import octobot_account as O
from tests.test_v3_qt import HAVE_QT, pump
from tests.test_v3_social_qt import Social

OLD = "https://octobot-accounts-staging.eqvoice.workers.dev"
NEW = "https://accounts.equadis.dev"


class TestAccountLinks(unittest.TestCase):
    def test_every_account_link_goes_to_the_public_page_on_equadis_dev(self):
        for base in (OLD, NEW):
            self.assertEqual(O.account_page(base), "https://equadis.dev/account")
            self.assertEqual(O.account_page(base, register=True), "https://equadis.dev/account#register")
        self.assertEqual(O.account_page("http://127.0.0.1:8787"), "http://127.0.0.1:8787/account")           # a local test server keeps its own

    @unittest.skipUnless(HAVE_QT, "needs PySide6")
    def test_create_account_in_the_launcher_opens_it_when_a_service_is_configured(self):
        from unittest import mock
        from equpdater.qtui import social_bridge
        bridge = social_bridge.AccountBridge.__new__(social_bridge.AccountBridge)
        with mock.patch.dict("os.environ", {"EQU3_ACCOUNTS_URL": OLD}), mock.patch.object(social_bridge, "_open_url") as opened:
            social_bridge.AccountBridge.createAccount(bridge)
        opened.assert_called_once_with("https://equadis.dev/account#register")


class TestAllowedHosts(unittest.TestCase):
    def test_the_service_at_either_official_address_may_serve_pictures_from_both(self):
        for base in (OLD, NEW):
            hosts = O.provider_config(base)["avatar_hosts"]
            self.assertIn("accounts.equadis.dev", hosts, base)
            self.assertIn("octobot-accounts-staging.eqvoice.workers.dev", hosts, base)

    def test_any_other_service_only_serves_pictures_from_itself(self):
        self.assertEqual(O.provider_config("http://127.0.0.1:8787")["avatar_hosts"], ["127.0.0.1"])
        self.assertEqual(O.provider_config("https://example.test")["avatar_hosts"], ["example.test"])

    def test_the_account_page_for_people_is_on_equadis_dev(self):
        self.assertEqual(O.provider_config(NEW)["profile_url"], "https://equadis.dev/account")
        self.assertEqual(O.provider_config(OLD)["profile_url"], "https://equadis.dev/account")
        self.assertEqual(O.provider_config("http://127.0.0.1:8787")["profile_url"], "http://127.0.0.1:8787/account")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestPictureInTheLauncher(Social):
    def signed_in(self, base):
        p = self.start()
        svc = p["account_service"]
        svc.provider = A.OAuthProvider(O.provider_config(base))
        svc.profile = A.Profile("Thrallfan", "1", "")
        svc.state = A.SIGNED_IN
        p["account"].changed.emit()
        pump(50)
        return p, svc

    def test_a_picture_on_the_public_address_shows_for_a_launcher_pointed_at_the_old_address(self):
        p, svc = self.signed_in(OLD)
        svc.set_avatar(NEW + "/avatars/nzoth.png")                              # what the service sends: its public address
        pump(100)
        self.assertEqual(p["account"].avatarUrl, NEW + "/avatars/nzoth.png")

    def test_a_new_picture_arrives_without_signing_out_and_an_uploaded_one_has_its_own_address(self):
        p, svc = self.signed_in(NEW)
        svc.set_avatar(NEW + "/avatars/nzoth.png")
        pump(80)
        first = p["account"].avatarUrl
        svc.set_avatar(NEW + "/v1/avatar/AbCdEf123456/3")                       # the website changed it: a new address, so no cached copy can stand in
        pump(80)
        self.assertNotEqual(p["account"].avatarUrl, first)
        self.assertEqual(p["account"].avatarUrl, NEW + "/v1/avatar/AbCdEf123456/3")
        svc.set_avatar(NEW + "/v1/avatar/AbCdEf123456/4")                       # and again: the version is part of the address
        pump(80)
        self.assertTrue(p["account"].avatarUrl.endswith("/4"))

    def test_the_placeholder_is_for_no_valid_picture_only(self):
        p, svc = self.signed_in(NEW)
        for bad in ("", "http://accounts.equadis.dev/avatars/x.png", "https://evil.example.test/a.png", "file:///C:/x.png"):
            svc.profile.avatar_url = bad
            p["account"].changed.emit()
            pump(40)
            self.assertEqual(p["account"].avatarUrl, "", bad)
        self.assertEqual(p["account"].initial, "T")

    def test_a_saved_picture_address_survives_a_restart_and_is_replaced_by_the_service_when_it_changed(self):
        p, svc = self.signed_in(NEW)
        svc.set_avatar(NEW + "/avatars/nzoth.png")
        self.assertEqual(svc.settings.get("account_avatar_url"), NEW + "/avatars/nzoth.png")      # remembered for the next start
        svc.set_avatar(NEW + "/avatars/cthun.png")                                                  # the service says it changed
        self.assertEqual(svc.settings.get("account_avatar_url"), NEW + "/avatars/cthun.png")        # the old one does not linger


if __name__ == "__main__":
    unittest.main()
