"""GitHub's anonymous allowance: asked once, not asked while spent, a limit told apart from a refusal."""

import email.message
import io
import time
import unittest
import urllib.error
from unittest import mock

from tests import backend as app
from equpdater.core import ghlimit
from tests.ns import patch_all

URL = "https://api.github.com/repos/a/b/releases/latest"


def headers(**values):
    h = email.message.Message()
    for k, v in values.items():
        h[k.replace("_", "-")] = str(v)
    return h


class Ok(io.BytesIO):
    def __init__(self, body=b"{}", **h):
        super().__init__(body)
        self.headers = headers(**h)


def refuse(code, body=b"", **h):
    return mock.Mock(side_effect=urllib.error.HTTPError(URL, code, "no", headers(**h), io.BytesIO(body)))


class TestGate(unittest.TestCase):
    def setUp(self):
        ghlimit.reset()
        self.addCleanup(ghlimit.reset)

    def code_of(self, url, send):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            ghlimit.fetch(url, send)
        return cm.exception.code

    def test_the_same_request_is_sent_once(self):
        send = mock.Mock(side_effect=lambda: Ok(b'{"a":1}'))
        self.assertEqual(ghlimit.fetch(URL, send).read(), b'{"a":1}')
        self.assertEqual(ghlimit.fetch(URL, send).read(), b'{"a":1}')
        self.assertEqual(send.call_count, 1)

    def test_a_spent_allowance_stops_every_request_until_it_resets(self):
        reset_at = int(time.time()) + 600
        self.assertEqual(self.code_of(URL, refuse(403, X_RateLimit_Remaining=0, X_RateLimit_Reset=reset_at)), 429)
        other = mock.Mock(side_effect=lambda: Ok())
        self.assertEqual(self.code_of(URL + "?x", other), 429)
        other.assert_not_called()
        with mock.patch.object(ghlimit.time, "time", return_value=reset_at + 1):
            ghlimit.fetch(URL + "?x", other)
        self.assertEqual(other.call_count, 1)

    def test_retry_after_is_respected(self):
        self.code_of(URL, refuse(403, Retry_After=90))
        self.assertAlmostEqual(ghlimit.blocked_until(), time.time() + 90, delta=3)

    def test_the_last_allowed_answer_closes_the_gate(self):
        ghlimit.fetch(URL, lambda: Ok(X_RateLimit_Remaining=0, X_RateLimit_Reset=int(time.time()) + 60))
        self.assertTrue(ghlimit.blocked_until())

    def test_an_ordinary_403_is_a_refusal_not_a_limit(self):
        self.assertEqual(self.code_of(URL, refuse(403, b'{"message":"Repository access blocked"}')), 403)
        self.assertEqual(ghlimit.blocked_until(), 0)

    def test_unnamed_limits_back_off_further_each_time(self):
        self.code_of(URL, refuse(403, b"secondary rate limit"))
        first = ghlimit.blocked_until() - time.time()
        ghlimit._until = 0
        self.code_of(URL, refuse(403, b"secondary rate limit"))
        self.assertGreater(ghlimit.blocked_until() - time.time(), first * 1.5)


class TestUnchangedTag(unittest.TestCase):
    ASSET = {"name": "ClassicAPI.dll", "size": 1, "browser_download_url": "https://github.com/x"}

    def setUp(self):
        self.mod = next(m for m in app.MODS_REGISTRY if m["id"] == "ClassicAPI")
        old = time.time() - 600
        self.cfg = {"mod_release_cache": {"ClassicAPI": {
            "timestamp": old, "fetched": old, "release": {"tag_name": "v1", "assets": [self.ASSET]}}}}
        self.api = mock.Mock(return_value={"tag_name": "v2", "assets": [self.ASSET]})
        for p in (patch_all(app, "load_config", lambda *a, **k: self.cfg),
                  patch_all(app, "update_config", lambda fn: fn(self.cfg)),
                  patch_all(app, "_release_latest", self.api)):
            p.start()
            self.addCleanup(p.stop)

    def check(self, tag):
        with patch_all(app, "_github_latest_tag", return_value=tag):
            return app.fetch_mod_latest_version_cached(self.mod, max_age=300)

    def test_an_unchanged_tag_costs_no_api_request(self):
        self.assertEqual(self.check("v1"), "v1")
        self.api.assert_not_called()

    def test_a_new_tag_reads_the_release(self):
        self.assertEqual(self.check("v2"), "v2")
        self.assertEqual(self.api.call_count, 1)


if __name__ == "__main__":
    unittest.main()
