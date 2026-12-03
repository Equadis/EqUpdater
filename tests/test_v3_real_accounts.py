"""3.0.1: the build signs in with real accounts; the passwordless test service is only used when a developer names it."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equpdater.core import devsocial, octobot_account as O          # noqa: E402


class TestRealAccounts(unittest.TestCase):
    def test_a_plain_install_uses_the_account_service(self):
        self.assertEqual(O.accounts_url({}), "https://accounts.equadis.dev")
        self.assertEqual(devsocial.backend_url({}), "")                         # no passwordless service built in

    def test_overrides_and_offline(self):
        self.assertEqual(O.accounts_url({"EQU3_ACCOUNTS_URL": "off"}), "")
        self.assertEqual(O.accounts_url({"EQU3_OFFLINE": "1"}), "")
        self.assertEqual(O.accounts_url({"EQUPDATER_OFFLINE": "1"}), "")
        self.assertEqual(O.accounts_url({"EQU3_SOCIAL_URL": "http://127.0.0.1:9"}), "")      # a named test backend wins
        self.assertEqual(O.accounts_url({"EQU3_ACCOUNTS_URL": "http://127.0.0.1:8"}), "http://127.0.0.1:8")

    def test_background_presence_signs_in_the_same_way_as_the_launcher(self):
        import tempfile
        from unittest import mock
        from equpdater.core import account, presence_daemon
        with mock.patch.dict(os.environ, {}, clear=False):
            for k in ("EQU3_ACCOUNTS_URL", "EQU3_SOCIAL_URL", "EQU3_OFFLINE", "EQUPDATER_OFFLINE"):
                os.environ.pop(k, None)
            built = presence_daemon.build(tempfile.mkdtemp(prefix="equ-acc-"))      # builds objects only: nothing is sent
        self.assertIsNotNone(built)
        self.assertIsInstance(built[1].provider, account.OAuthProvider)


if __name__ == "__main__":
    unittest.main()
