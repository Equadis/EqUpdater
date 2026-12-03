"""A small smoke test of the DEPLOYED account service (the staging Worker). Needs EQU3_ACCOUNTS_LIVE_URL, and
EQU3_ACCOUNTS_LIVE_ADMIN (the admin key) to read the test mailbox of a staging Worker running with MAIL_MODE=capture. It creates
two accounts and deletes both before it ends, so the restricted trial's account cap is not used up. Real email delivery (Resend)
is not exercised here: that needs an authorised mailbox and a verified sender domain."""

import json
import os
import re
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

from tests.test_v3_accounts_worker import PASSWORD, Resp, pkce, uniq

URL = os.environ.get("EQU3_ACCOUNTS_LIVE_URL", "").rstrip("/")
ADMIN = os.environ.get("EQU3_ACCOUNTS_LIVE_ADMIN", "")


def call(method, path, body=None, headers=None, raw=None, ctype=None):
    h = {"user-agent": "EqUpdater-test", **(headers or {})}
    data = raw
    if body is not None:
        data, h["content-type"] = json.dumps(body).encode(), "application/json"
    if ctype:
        h["content-type"] = ctype
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + path, data=data, method=method, headers=h), timeout=40) as r:
            return Resp(r.status, dict(r.headers), r.read())
    except urllib.error.HTTPError as e:
        return Resp(e.code, dict(e.headers), e.read())


@unittest.skipUnless(URL and ADMIN, "set EQU3_ACCOUNTS_LIVE_URL and EQU3_ACCOUNTS_LIVE_ADMIN")
class TestDeployedAccounts(unittest.TestCase):
    def test_register_verify_sign_in_pkce_friends_avatar_and_delete(self):
        names = [uniq("live"), uniq("live")]
        cookies = []
        try:
            for n in names:
                r = call("POST", "/v1/auth/register", {"username": n, "email": n + "@example.com", "password": PASSWORD})
                self.assertEqual(r.status, 200, r.text)
            mail = call("GET", "/v1/admin/outbox", headers={"authorization": "Bearer " + ADMIN}).j["mail"]
            for n in names:
                m = next(x for x in mail if x["to"] == n + "@example.com")
                link = re.search(r"https://[^\s]+/verify\?token=[^\s]+", m["body"]).group(0)
                page = call("GET", link[len(URL):])
                self.assertEqual(page.status, 200)
                self.assertIn("Email verified. Your account is now active.", page.text)
            tokens = []
            for n in names:
                t0 = time.time()
                r = call("POST", "/v1/auth/login", {"ident": n, "password": PASSWORD}, headers={"x-requested-with": "octobot"})
                self.assertEqual(r.status, 200, r.text)                      # real scrypt inside the deployed Worker (Workers Paid CPU)
                self.assertLess(time.time() - t0, 8.0)
                cookies.append(re.match(r"octobot_session=([^;]+)", r.headers["Set-Cookie"]).group(1))
                v, ch = pkce()
                redirect = "http://127.0.0.1:45678/callback"
                r = call("POST", "/oauth/login", {"ident": n, "password": PASSWORD, "client_id": "equpdater", "redirect_uri": redirect, "state": "s",
                                                   "code_challenge": ch, "code_challenge_method": "S256"})
                code = urllib.parse.parse_qs(urllib.parse.urlsplit(r.j["redirect"]).query)["code"][0]
                t = call("POST", "/oauth/token", raw=urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect,
                                                                            "client_id": "equpdater", "code_verifier": v}).encode(),
                         ctype="application/x-www-form-urlencoded")
                self.assertEqual(t.status, 200, t.text)
                tokens.append(t.j["access_token"])
            bearer = lambda t: {"authorization": "Bearer " + t}              # noqa: E731
            self.assertEqual(call("POST", "/v1/friends", {"username": names[1]}, headers=bearer(tokens[0])).status, 200)
            self.assertEqual(call("POST", "/v1/requests/%s/accept" % names[0], headers=bearer(tokens[1])).status, 204)
            h = {"cookie": "octobot_session=" + cookies[0], "x-requested-with": "octobot"}
            self.assertEqual(call("PUT", "/v1/account/avatar", {"preset": "human_female"}, headers=h).status, 200)
            info = call("GET", "/oauth/userinfo", headers=bearer(tokens[0])).j
            self.assertEqual(info["preferred_username"], names[0])
            self.assertNotIn("email", info)
            self.assertEqual(call("GET", "/avatars/human_female.png").status, 200)
            self.assertIn("default-src 'none'", call("GET", "/account").headers.get("Content-Security-Policy", ""))
        finally:
            for n, c in zip(names, cookies):
                call("DELETE", "/v1/account", {"password": PASSWORD}, headers={"cookie": "octobot_session=" + c, "x-requested-with": "octobot"})
            for n in names:
                self.assertEqual(call("POST", "/v1/auth/login", {"ident": n, "password": PASSWORD}).status, 401)   # gone


if __name__ == "__main__":
    unittest.main()
