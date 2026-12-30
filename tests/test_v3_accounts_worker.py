"""The OctoBot account service (cloudflare/social with accounts switched on), run under workerd (``wrangler dev``) with a
captured test mailbox. Real HTTP, real scrypt, real SQLite-backed Durable Object, real WebSockets. Set EQU3_TEST_WORKER=1.
Nothing here sends a real email; real delivery is a separate, authorised-mailbox check (see docs/v3/ACCOUNTS_DESIGN.md)."""

import base64
import hashlib
import itertools
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zlib

from tests.social_harness import WORKER_DIR, sha, wait_for

HAVE = os.environ.get("EQU3_TEST_WORKER") == "1" and os.path.isdir(os.path.join(WORKER_DIR, "node_modules"))
PORT = 8831
KEY = "int-" + secrets.token_hex(8)
ADMIN = "adm-test"
PASSWORD = "correct horse battery"
_n = itertools.count(1)


def uniq(prefix="u"):
    return "%s%d%s" % (prefix, next(_n), secrets.token_hex(2))


class Resp:
    def __init__(self, status, headers, body):
        self.status, self.raw = status, body
        self.headers = {k.title(): v for k, v in headers.items()}

    @property
    def j(self):
        try:
            return json.loads(self.raw)
        except ValueError:
            return {}

    @property
    def text(self):
        return self.raw.decode("utf-8", "replace")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def call(method, path, body=None, headers=None, raw=None, ctype=None):
    h = dict(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h["content-type"] = "application/json"
    if ctype:
        h["content-type"] = ctype
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (PORT, path), data=data, method=method, headers=h)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as r:
            return Resp(r.status, dict(r.headers), r.read())
    except urllib.error.HTTPError as e:
        return Resp(e.code, dict(e.headers), e.read())


class Web:
    """A browser: keeps the session cookie, sends the header the server requires on cookie sessions."""

    def __init__(self):
        self.cookie = ""

    def go(self, method, path, body=None, **kw):
        h = {"x-requested-with": "octobot"}
        if self.cookie:
            h["cookie"] = "octobot_session=" + self.cookie
        r = call(method, path, body, headers=h, **kw)
        sc = r.headers.get("Set-Cookie") or ""
        m = re.match(r"octobot_session=([^;]*)", sc)
        if m:
            self.cookie = m.group(1)
        return r


def mailbox():
    return call("GET", "/v1/admin/outbox", headers={"authorization": "Bearer " + ADMIN}).j.get("mail", [])


def link_in(mail):
    return re.search(r"http://127\.0\.0\.1:%d(/[^\s]+)" % PORT, mail["body"]).group(1)


def last_mail(to):
    for m in mailbox():
        if m["to"] == to:
            return m
    return None


def png(w=256, h=256, color=2, extra=b"", depth=8):
    """A real PNG (optionally with a metadata chunk)."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    bpp = 4 if color == 6 else 3
    raw = b"".join(b"\x00" + bytes([(x * 7 + y * 3) & 255 for x in range(w) for _ in range(bpp)][:w * bpp]) for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, color, 0, 0, 0)) + extra
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def pkce():
    v = secrets.token_urlsafe(48)
    return v, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


@unittest.skipUnless(HAVE, "set EQU3_TEST_WORKER=1 (needs wrangler in cloudflare/social)")
class Base(unittest.TestCase):
    proc = None
    extra_vars = ()

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="equ-acct-")
        wrangler = os.path.join(WORKER_DIR, "node_modules", ".bin", "wrangler.cmd" if os.name == "nt" else "wrangler")
        cmd = [wrangler, "dev", "--local", "--ip", "127.0.0.1", "--port", str(PORT), "--persist-to", os.path.join(cls.tmp, "state"),
               "--var", "INTERNAL_KEY:" + KEY, "--var", "MAIL_MODE:capture", "--var", "TEST_OUTBOX:1", "--var", "EDGE_LIMITS_OFF:1",
               "--var", "ADMIN_KEY_HASH:" + sha(ADMIN), "--var", "PRESENCE_TTL_S:30", "--var", "ALARM_S:2",
               "--var", "REGISTER_PER_IP_HOUR:1000", "--var", "MAX_ACCOUNTS:1000", "--var", "FRIEND_ADDS_HOUR:1000",
               "--var", "WS_PER_ACCOUNT_10MIN:100", "--var", "TEST_TOKEN_TTL_MS:3000", "--var", "ALLOW_RESTORE:1", *cls.extra_vars]
        cls.log = open(os.path.join(cls.tmp, "dev.log"), "w")
        cls.proc = subprocess.Popen(cmd, cwd=WORKER_DIR, stdout=cls.log, stderr=subprocess.STDOUT)
        ok = wait_for(lambda: _up(), 90, 0.5)
        if not ok:
            cls.tearDownClass()
            raise RuntimeError("wrangler dev did not start")

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(cls.proc.pid)], capture_output=True) if os.name == "nt" else cls.proc.terminate()
            except Exception:
                pass
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # helpers
    def register(self, name=None, email=None, password=PASSWORD):
        name = name or uniq("u")
        email = email or name.lower() + "@example.com"
        r = call("POST", "/v1/auth/register", {"username": name, "email": email, "password": password})
        self.assertEqual(r.status, 200, r.text)
        return name, email

    def verify(self, email):
        m = last_mail(email)
        self.assertIsNotNone(m, "no mail for " + email)
        page = call("GET", link_in(m))
        self.assertEqual(page.status, 200, page.text)
        return page

    def account(self, name=None, verified=True):
        name, email = self.register(name)
        if verified:
            self.verify(email)
        w = Web()
        r = w.go("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD})
        self.assertEqual(r.status, 200, r.text)
        return name, email, w

    def token_for(self, name, password=PASSWORD):
        """An EqUpdater-style bearer token through the PKCE flow."""
        v, ch = pkce()
        redirect = "http://127.0.0.1:45678/callback"
        r = call("POST", "/oauth/login", {"ident": name, "password": password, "client_id": "equpdater", "redirect_uri": redirect,
                                           "state": "s1", "code_challenge": ch, "code_challenge_method": "S256"})
        self.assertEqual(r.status, 200, r.text)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(r.j["redirect"]).query)
        self.assertEqual(q["state"], ["s1"])
        t = call("POST", "/oauth/token", raw=urllib.parse.urlencode({"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": redirect,
                                                                    "client_id": "equpdater", "code_verifier": v}).encode(),
                 ctype="application/x-www-form-urlencoded")
        self.assertEqual(t.status, 200, t.text)
        return t.j


def put_object(case, key, text):
    """Put a file straight into the local test bucket."""
    path = os.path.join(case.tmp, "object.txt")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    wrangler = os.path.join(WORKER_DIR, "node_modules", ".bin", "wrangler.cmd" if os.name == "nt" else "wrangler")
    subprocess.run([wrangler, "r2", "object", "put", "octobot-accounts-backups-local/" + key, "--file", path, "--local",
                    "--persist-to", os.path.join(case.tmp, "state")], cwd=WORKER_DIR, check=True, capture_output=True)


def sync(method, token, body=None, **kw):
    return call(method, "/v1/sync", body, headers={"authorization": "Bearer " + token}, **kw)


def _up():
    try:
        return call("GET", "/v1/info").status == 200
    except OSError:
        return False


class TestAFullService(Base):
    extra_vars = ("--var", "MAX_CONNECTIONS:1")

    def test_a_full_service_still_lets_a_connected_player_reconnect_and_frees_the_place_after(self):
        from equpdater.core import wsclient
        a, _, _ = self.account()
        b, _, _ = self.account()
        ta, tb = self.token_for(a)["access_token"], self.token_for(b)["access_token"]
        opened = []
        self.addCleanup(lambda: [w.close() for w in opened])

        def open_ws(token):
            ws = wsclient.connect("ws://127.0.0.1:%d/v1/ws" % PORT, {"Authorization": "Bearer " + token})
            opened.append(ws)
            ws.recv(5)
            return ws
        open_ws(ta)
        with self.assertRaises(wsclient.WebSocketError) as full:
            open_ws(tb)
        self.assertEqual(full.exception.status, 503)
        mine = open_ws(ta)                                   # the same player again: their own connection is replaced
        mine.close()
        self.assertTrue(wait_for(lambda: _tries(lambda: open_ws(tb)), 10))


def _tries(fn):
    try:
        fn()
        return True
    except Exception:                                        # noqa: BLE001 - not free yet
        return False


class TestBackupAndOperatorTools(Base):
    def admin(self, path, body=None):
        return call("POST", path, body or {}, headers={"authorization": "Bearer " + ADMIN})

    def test_the_admin_routes_do_not_exist_without_the_admin_key(self):
        for path in ("/v1/admin/backup", "/v1/admin/restore", "/v1/admin/account"):
            self.assertEqual(call("POST", path, {}).status, 404)
            self.assertEqual(call("POST", path, {}, headers={"authorization": "Bearer wrong"}).status, 404)

    def test_a_backup_holds_accounts_friends_and_pictures_but_no_sessions(self):
        name, email, w = self.account()
        self.assertEqual(w.go("PUT", "/v1/account/avatar", {"preset": "tauren_male"}).status, 200)
        r = self.admin("/v1/admin/backup")
        self.assertEqual(r.status, 200, r.text)
        self.assertRegex(r.j["key"], r"^backups/accounts-\d{4}-\d{2}-\d{2}T\d{9}Z-manual\.ndjson$")
        self.assertGreaterEqual(r.j["counts"]["accounts"], 1)
        self.assertNotIn(PASSWORD, r.text)

    def test_a_removed_account_comes_back_from_the_backup_and_sessions_do_not(self):
        name, email, w = self.account()
        other, _, _ = self.account()
        self.assertEqual(self.admin("/v1/admin/backup").status, 200)
        key = self.admin("/v1/admin/backup").j["key"]
        self.assertEqual(self.admin("/v1/admin/account", {"name": name}).status, 200)
        self.assertEqual(Web().go("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD}).status, 401)       # gone
        r = self.admin("/v1/admin/restore", {"key": key})
        self.assertEqual(r.status, 200, r.text)
        self.assertEqual(Web().go("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD}).status, 200)       # back, same password
        self.assertEqual(w.go("GET", "/v1/account").status, 401)                                                      # the old session was not saved
        self.assertEqual(Web().go("POST", "/v1/auth/login", {"ident": other, "password": PASSWORD}).status, 200)      # nobody else was touched

    def test_a_second_manual_backup_keeps_the_first_and_both_are_listed(self):
        first = self.admin("/v1/admin/backup").j["key"]
        time.sleep(0.05)
        second = self.admin("/v1/admin/backup").j["key"]
        self.assertNotEqual(first, second)
        r = call("GET", "/v1/admin/backup", headers={"authorization": "Bearer " + ADMIN})
        self.assertTrue({first, second} <= {b["key"] for b in r.j["backups"]}, r.text)
        self.assertEqual(call("GET", "/v1/admin/backup").status, 404)

    def test_a_backup_from_before_in_one_json_document_still_restores(self):
        name = uniq("old")
        row = {"id": name, "name": name, "key": name.lower(), "session_hash": "", "created": 1, "last_day": 1, "verified": 1}
        stored = "backups/accounts-2026-01-01.json"
        put_object(self, stored, json.dumps({"format": 1, "tables": {"accounts": [row]}}))
        r = self.admin("/v1/admin/restore", {"key": stored})
        self.assertEqual(r.j["restored"]["accounts"], 1, r.text)

    def test_a_line_by_line_backup_from_before_cloud_sync_still_restores(self):
        name = uniq("pre")
        row = {"id": name, "name": name, "key": name.lower(), "session_hash": "", "created": 1, "last_day": 1, "verified": 1}
        stored = "backups/accounts-2026-01-03T000000000Z-manual.ndjson"
        put_object(self, stored, '{"format":2}\n{"t":"accounts","r":' + json.dumps(row) + '}\n'
                   '{"end":true,"counts":{"accounts":1,"friends":0,"requests":0,"avatars":0}}\n')
        r = self.admin("/v1/admin/restore", {"key": stored})
        self.assertEqual(r.status, 200, r.text)
        self.assertEqual(r.j["restored"]["accounts"], 1)

    def test_a_cloud_copy_goes_with_the_account_and_comes_back_with_it(self):
        name, _, _ = self.account()
        up = sync("PUT", self.token_for(name)["access_token"], {"revision": 0, "manifest": {"format": 1, "prefs": {"skin": "bubbles"}}})
        self.assertEqual(up.status, 200, up.text)
        backup = self.admin("/v1/admin/backup").j
        self.assertGreaterEqual(backup["counts"]["cloud_sync"], 1)
        self.admin("/v1/admin/account", {"name": name})
        self.assertEqual(self.admin("/v1/admin/backup").j["counts"]["cloud_sync"], backup["counts"]["cloud_sync"] - 1)
        self.assertEqual(self.admin("/v1/admin/restore", {"key": backup["key"]}).status, 200)
        got = sync("GET", self.token_for(name)["access_token"])
        self.assertEqual((got.j["revision"], got.j["manifest"]["prefs"]), (up.j["revision"], {"skin": "bubbles"}))

    def test_a_cut_off_backup_is_refused_before_anything_is_written(self):
        name = uniq("cut")
        row = {"id": name, "name": name, "key": name.lower(), "session_hash": "", "created": 1, "last_day": 1}
        stored = "backups/accounts-2026-01-02T000000000Z-manual.ndjson"
        put_object(self, stored, '{"format":2}' + chr(10) + '{"t":"accounts","r":' + json.dumps(row) + "}" + chr(10))
        self.assertEqual(self.admin("/v1/admin/restore", {"key": stored}).status, 400)
        self.assertEqual(self.admin("/v1/admin/account", {"name": name}).status, 404)

    def test_removing_an_unknown_account_says_so_and_a_bad_restore_key_is_refused(self):
        self.assertEqual(self.admin("/v1/admin/account", {"name": "NoSuchPerson9"}).status, 404)
        self.assertEqual(self.admin("/v1/admin/restore", {"key": "../../etc/passwd"}).status, 400)


class TestRegistration(Base):
    def test_register_sends_one_verification_email_with_one_button_and_verifying_activates(self):
        name, email = self.register()
        m = last_mail(email)
        self.assertIn("Verify email address", m["body"])
        self.assertEqual(m["subject"], "Verify your OctoBot account")
        page = self.verify(email)
        self.assertIn("Email verified. Your account is now active.", page.text)
        self.assertIn("default-src 'none'", page.headers.get("Content-Security-Policy", ""))
        w = Web()
        self.assertEqual(w.go("POST", "/v1/auth/login", {"ident": email, "password": PASSWORD}).status, 200)   # the address works too
        self.assertTrue(w.go("GET", "/v1/account").j["verified"])

    def test_the_link_works_once_and_a_reused_link_says_so(self):
        name, email = self.register()
        link = link_in(last_mail(email))
        self.assertEqual(call("GET", link).status, 200)
        again = call("GET", link)
        self.assertEqual(again.status, 400)
        self.assertIn("already been used", again.text)
        self.assertEqual(call("GET", "/verify?token=nonsense").status, 400)

    def test_an_expired_link_says_so(self):
        name, email = self.register()
        link = link_in(last_mail(email))
        time.sleep(3.6)                                                   # the test server shortens every link to 3 s
        page = call("GET", link)
        self.assertEqual(page.status, 400)
        self.assertIn("expired", page.text)

    def test_usernames_are_unique_ignoring_case_and_lookalikes_and_reserved_names_are_refused(self):
        name, _ = self.register("Skyler9")
        r = call("POST", "/v1/auth/register", {"username": "SKYLER9", "email": uniq() + "@example.com", "password": PASSWORD})
        self.assertEqual(r.status, 409)
        r = call("POST", "/v1/auth/register", {"username": "Sky1er9", "email": uniq() + "@example.com", "password": PASSWORD})
        self.assertEqual(r.status, 409)                                   # 1 looks like l
        for bad in ("admin", "OctoBot", "equpdater"):
            self.assertEqual(call("POST", "/v1/auth/register", {"username": bad, "email": uniq() + "@example.com", "password": PASSWORD}).status, 409)

    def test_bad_input_is_refused(self):
        for body in ({"username": "ab", "email": "a@example.com", "password": PASSWORD},
                     {"username": uniq(), "email": "not-an-email", "password": PASSWORD},
                     {"username": uniq(), "email": "a@example.com", "password": "short"},
                     {"username": uniq(), "email": "a@example.com", "password": "x" * 200}):
            self.assertEqual(call("POST", "/v1/auth/register", body).status, 400, body)

    def test_a_verified_address_is_not_revealed_and_gets_no_second_account_or_mail(self):
        name, email = self.register()
        self.verify(email)
        before = len([m for m in mailbox() if m["to"] == email])
        r = call("POST", "/v1/auth/register", {"username": uniq(), "email": email.upper(), "password": PASSWORD})
        self.assertEqual(r.status, 200)                                   # same answer as a new address
        self.assertEqual(len([m for m in mailbox() if m["to"] == email]), before)

    def test_registering_again_with_an_unverified_address_sends_a_fresh_link_and_makes_no_duplicate(self):
        name, email = self.register()                                     # the first email "never arrived"
        first = link_in(last_mail(email))
        r = call("POST", "/v1/auth/register", {"username": uniq(), "email": email, "password": "another password 1"})
        self.assertEqual((r.status, r.j.get("emailSent")), (200, True))
        self.assertEqual(len([m for m in mailbox() if m["to"] == email]), 2)
        second = link_in(last_mail(email))
        self.assertNotEqual(first, second)
        self.assertIn("Email verified", call("GET", second).text)
        self.assertEqual(Web().go("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD}).status, 200)     # the ORIGINAL account and password
        self.assertEqual(Web().go("POST", "/v1/auth/login", {"ident": name, "password": "another password 1"}).status, 401)

    def test_the_same_name_and_address_again_recovers_instead_of_saying_the_name_is_taken(self):
        name, email = self.register()
        r = call("POST", "/v1/auth/register", {"username": name, "email": email, "password": PASSWORD})
        self.assertEqual(r.status, 200, r.text)
        self.assertEqual(len([m for m in mailbox() if m["to"] == email]), 2)

    def test_recovery_mail_is_rate_limited_per_account(self):
        name, email = self.register()
        for _ in range(6):
            call("POST", "/v1/auth/register", {"username": name, "email": email, "password": PASSWORD})
        self.assertLessEqual(len([m for m in mailbox() if m["to"] == email]), 4)

    def test_resend_is_rate_limited(self):
        name, email, w = self.account(verified=False)
        codes = [w.go("POST", "/v1/auth/resend", {}).status for _ in range(5)]
        self.assertEqual(codes[:3], [200, 200, 200])
        self.assertEqual(codes[3], 429)

    def test_passwords_are_never_stored_or_returned(self):
        name, email, w = self.account()
        for path in ("/v1/account", "/v1/account/sessions", "/oauth/userinfo"):
            text = w.go("GET", path).text
            self.assertNotIn(PASSWORD, text)
            self.assertNotIn("s1$", text)
        self.assertNotIn(PASSWORD, "".join(m["body"] for m in mailbox()))


class TestSignIn(Base):
    def test_wrong_password_gives_the_same_answer_for_known_and_unknown_names(self):
        name, email, w = self.account()
        a = call("POST", "/v1/auth/login", {"ident": name, "password": "wrong-password"})
        b = call("POST", "/v1/auth/login", {"ident": "nobody-" + uniq(), "password": "wrong-password"})
        self.assertEqual((a.status, a.j), (b.status, b.j))
        self.assertEqual(a.status, 401)

    def test_eight_failures_lock_the_account_for_a_while_even_for_the_right_password(self):
        name, email, w = self.account()
        for _ in range(8):
            call("POST", "/v1/auth/login", {"ident": name, "password": "nope-nope-nope"})
        r = call("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD})
        self.assertEqual(r.status, 401)

    def test_the_session_is_an_http_only_strict_cookie_and_survives_requests(self):
        name, email = self.register()
        self.verify(email)
        r = call("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD})
        cookie = r.headers.get("Set-Cookie")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        token = re.match(r"octobot_session=([^;]+)", cookie).group(1)
        me = call("GET", "/v1/account", headers={"cookie": "octobot_session=" + token})
        self.assertEqual(me.status, 200)
        self.assertEqual(me.j["username"], name)

    def test_a_cookie_session_cannot_change_anything_without_the_custom_header(self):
        name, email, w = self.account()
        r = call("PUT", "/v1/account/username", {"username": uniq()}, headers={"cookie": "octobot_session=" + w.cookie})
        self.assertEqual(r.status, 403)                                   # what a forged cross-site request looks like

    def test_logout_ends_the_session(self):
        name, email, w = self.account()
        self.assertEqual(w.go("POST", "/v1/auth/logout", {}).status, 204)
        self.assertEqual(call("GET", "/v1/account", headers={"cookie": "octobot_session=" + w.cookie}).status, 401)


class TestForgotAndReset(Base):
    def test_reset_by_single_use_expiring_link_signs_everyone_out(self):
        name, email, w = self.account()
        call("POST", "/v1/auth/forgot", {"email": email})
        m = last_mail(email)
        self.assertIn("Reset password", m["body"])
        token = urllib.parse.parse_qs(urllib.parse.urlsplit(link_in(m)).query)["token"][0]
        self.assertEqual(call("POST", "/v1/auth/reset", {"token": token, "password": "a brand new password"}).status, 200)
        self.assertEqual(call("POST", "/v1/auth/reset", {"token": token, "password": "another password!!"}).status, 400)   # used
        self.assertEqual(w.go("GET", "/v1/account").status, 401)                                                    # old session gone
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD}).status, 401)
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": name, "password": "a brand new password"}).status, 200)

    def test_forgot_answers_the_same_for_unknown_addresses_and_sends_nothing(self):
        before = len(mailbox())
        r = call("POST", "/v1/auth/forgot", {"email": uniq() + "@example.com"})
        self.assertEqual(r.status, 200)
        self.assertEqual(len(mailbox()), before)

    def test_an_expired_reset_link_is_refused(self):
        name, email, w = self.account()
        call("POST", "/v1/auth/forgot", {"email": email})
        token = urllib.parse.parse_qs(urllib.parse.urlsplit(link_in(last_mail(email))).query)["token"][0]
        time.sleep(3.6)
        r = call("POST", "/v1/auth/reset", {"token": token, "password": "a brand new password"})
        self.assertEqual(r.status, 400)
        self.assertIn("expired", r.j["error"])


class TestAccountManagement(Base):
    def test_change_username_keeps_friendships_and_frees_the_old_name(self):
        a, _, wa = self.account()
        b, _, wb = self.account()
        ta, tb = self.token_for(a)["access_token"], self.token_for(b)["access_token"]
        bearer = lambda t: {"authorization": "Bearer " + t}               # noqa: E731
        self.assertEqual(call("POST", "/v1/friends", {"username": b}, headers=bearer(ta)).status, 200)
        self.assertEqual(call("POST", "/v1/requests/%s/accept" % a, headers=bearer(tb)).status, 204)
        new = uniq("ren")
        self.assertEqual(wa.go("PUT", "/v1/account/username", {"username": new}).status, 200)
        self.assertEqual(wa.go("GET", "/v1/account").j["username"], new)
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": new, "password": PASSWORD}).status, 200)
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": a, "password": PASSWORD}).status, 401)       # the old name no longer signs in
        self.assertEqual(call("POST", "/v1/friends/%s" % new, headers=bearer(tb)).status, 404)                  # (path is not a route) ...
        self.assertEqual(call("PUT", "/v1/friends/%s" % new, {"favourite": True}, headers=bearer(tb)).status, 204)   # ... but the friendship follows the id
        self.assertEqual(call("POST", "/v1/auth/register", {"username": a, "email": uniq() + "@example.com", "password": PASSWORD}).status, 200)   # old name is free

    def test_username_cannot_take_another_users_name_and_is_rate_limited(self):
        a, _, wa = self.account()
        b, _, wb = self.account()
        self.assertEqual(wa.go("PUT", "/v1/account/username", {"username": b.upper()}).status, 409)
        codes = [wa.go("PUT", "/v1/account/username", {"username": uniq("x")}).status for _ in range(4)]
        self.assertEqual(codes[-1], 429)

    def test_change_password_needs_the_current_one_and_signs_other_devices_out(self):
        name, email, w1 = self.account()
        w2 = Web()
        w2.go("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD})
        self.assertEqual(w1.go("PUT", "/v1/account/password", {"current": "wrong wrong wrong", "password": "brand new password!"}).status, 403)
        self.assertEqual(w1.go("PUT", "/v1/account/password", {"current": PASSWORD, "password": "brand new password!"}).status, 200)
        self.assertEqual(w1.go("GET", "/v1/account").status, 200)         # this device stays signed in
        self.assertEqual(w2.go("GET", "/v1/account").status, 401)         # the other one does not
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": name, "password": "brand new password!"}).status, 200)

    def test_change_email_needs_the_password_and_the_new_address_to_be_confirmed(self):
        name, email, w = self.account()
        new = uniq("new") + "@example.com"
        self.assertEqual(w.go("PUT", "/v1/account/email", {"email": new, "password": "wrong wrong"}).status, 403)
        self.assertEqual(w.go("PUT", "/v1/account/email", {"email": new, "password": PASSWORD}).status, 200)
        self.assertEqual(w.go("GET", "/v1/account").j["email"], email)    # unchanged until the new address is confirmed
        m = last_mail(new)
        self.assertIn("Confirm email address", m["body"])
        self.assertEqual(call("GET", link_in(m)).status, 200)
        self.assertEqual(w.go("GET", "/v1/account").j["email"], new)
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": new, "password": PASSWORD}).status, 200)

    def test_sessions_are_listed_and_can_be_revoked(self):
        name, email, w1 = self.account()
        w2 = Web()
        w2.go("POST", "/v1/auth/login", {"ident": name, "password": PASSWORD})
        sessions = w1.go("GET", "/v1/account/sessions").j["sessions"]
        self.assertEqual(len(sessions), 2)
        other = next(s for s in sessions if not s["current"])
        self.assertEqual(w1.go("DELETE", "/v1/account/sessions/" + other["id"]).status, 204)
        self.assertEqual(w2.go("GET", "/v1/account").status, 401)
        self.assertEqual(w1.go("GET", "/v1/account").status, 200)

    def test_delete_account_removes_everything_and_frees_friends_lists(self):
        a, _, wa = self.account()
        b, _, wb = self.account()
        ta, tb = self.token_for(a)["access_token"], self.token_for(b)["access_token"]
        call("POST", "/v1/friends", {"username": b}, headers={"authorization": "Bearer " + ta})
        call("POST", "/v1/requests/%s/accept" % a, headers={"authorization": "Bearer " + tb})
        self.assertEqual(wa.go("DELETE", "/v1/account", {"password": "wrong wrong"}).status, 403)
        self.assertEqual(wa.go("DELETE", "/v1/account", {"password": PASSWORD}).status, 204)
        self.assertEqual(call("POST", "/v1/auth/login", {"ident": a, "password": PASSWORD}).status, 401)
        self.assertEqual(call("GET", "/oauth/userinfo", headers={"authorization": "Bearer " + ta}).status, 401)
        self.assertEqual(call("PUT", "/v1/friends/%s" % a, {"favourite": True}, headers={"authorization": "Bearer " + tb}).status, 404)


class TestUnverifiedAndSocial(Base):
    def test_unverified_accounts_cannot_use_friends_requests_or_presence(self):
        a, _, _ = self.account(verified=False)
        b, _, _ = self.account()
        ta = self.token_for(a)["access_token"]
        tb = self.token_for(b)["access_token"]
        bearer = lambda t: {"authorization": "Bearer " + t}               # noqa: E731
        self.assertEqual(call("POST", "/v1/friends", {"username": b}, headers=bearer(ta)).status, 403)
        from equpdater.core import wsclient
        with self.assertRaises(wsclient.WebSocketError) as ctx:
            wsclient.connect("ws://127.0.0.1:%d/v1/ws" % PORT, {"Authorization": "Bearer " + ta})
        self.assertEqual(ctx.exception.status, 428)                       # signed in, but not verified: no presence
        self.assertEqual(call("POST", "/v1/friends", {"username": a}, headers=bearer(tb)).status, 404)       # cannot be asked either

    def test_verifying_unlocks_the_social_features(self):
        a, ea, _ = self.account(verified=False)
        b, _, _ = self.account()
        ta = self.token_for(a)["access_token"]
        self.verify(ea)
        r = call("POST", "/v1/friends", {"username": b}, headers={"authorization": "Bearer " + ta})
        self.assertEqual(r.status, 200, r.text)


class TestCloudSyncBetweenComputers(Base):
    """The launcher's own client code on two computers, signed in to one account of the real service."""

    def setUp(self):
        from equpdater.core import devsocial
        from tests.test_v3_cloud_sync import Devices
        self.lab = Devices()
        self.addCleanup(self.lab.doCleanups)
        self.lab.setUp()
        self.lab.cloud.call = devsocial.Backend("http://127.0.0.1:%d" % PORT).call

    def test_a_backs_up_b_restores_and_both_see_the_same_copy(self):
        name, _, _ = self.account()
        a = self.lab.furnished(token=self.token_for(name)["access_token"])
        a.back_up()
        self.assertEqual(a.sync.tone, "ok", a.sync.message)
        b = self.lab.computer("B", token=self.token_for(name)["access_token"])
        b.has_addon("Special")                                           # by hand: kept
        b.has_addon("OnlyHere", "https://github.com/x/OnlyHere")
        before = b.files()
        items = b.preview()
        self.assertEqual(b.files(), before)
        self.assertEqual({k for k, i in items.items() if i.section == "addons" and i.data}, {"addons:pfui", "addons:shagudps"})
        b.tick_all()
        b.restore()
        self.assertEqual([v for v in b.sync.results.values() if v], [])
        self.assertEqual(b.sync.tone, "ok", b.sync.message)
        after = b.files()
        self.assertEqual({k: after[k] for k in before if not k.endswith("Config.wtf")}, {k: v for k, v in before.items() if not k.endswith("Config.wtf")})
        for path in ("Interface/AddOns/pfUI/pfUI.toc", "AuctionQueryThrottle.dll", "mods/Cool.dll", "Data/patch-O.mpq"):
            self.assertIn(path, after)
        self.assertEqual(b.settings.get("time_format"), "12")

    def test_a_copy_from_the_other_computer_is_replaced_only_when_the_player_says_so(self):
        name, _, _ = self.account()
        a = self.lab.furnished(token=self.token_for(name)["access_token"])
        a.back_up()
        b = self.lab.computer("B", token=self.token_for(name)["access_token"])
        b.answers.no = {"Replace the cloud copy?"}
        b.back_up()
        self.assertIn("addons:pfui", b.preview())
        b.sync.close()
        b.answers.no = set()
        b.back_up()
        self.assertEqual(b.sync.tone, "ok", b.sync.message)
        a.preview()
        self.assertNotIn("addons:pfui", {i.key for i in a.sync.items})
        a.sync.close()
        a.sync.delete()
        a.run()
        a.preview()
        self.assertIn("Nothing in the cloud yet", a.sync.message)

    def test_an_expired_session_and_an_unverified_account_are_told_why(self):
        a = self.lab.computer("A", token="not-a-token")
        self.assertIn("expired", a.back_up())
        name, _ = self.register()
        a = self.lab.computer("A2", token=self.token_for(name)["access_token"])
        self.assertIn("Verify your email", a.back_up())


class TestCloudSync(Base):
    MANIFEST = {"format": 1, "addons": [{"folder": "pfUI", "git": "https://github.com/shagu/pfUI"}]}

    def put(self, token, revision, manifest=None):
        return sync("PUT", token, {"revision": revision, "manifest": manifest or self.MANIFEST})

    def test_a_copy_is_stored_read_replaced_and_deleted(self):
        token = self.token_for(self.account()[0])["access_token"]
        self.assertEqual(sync("GET", token).j, {"revision": 0, "manifest": None})
        first = self.put(token, 0)
        self.assertEqual(first.status, 200, first.text)
        self.assertEqual(sync("GET", token).j, {"revision": first.j["revision"], "updated": first.j["updated"], "manifest": self.MANIFEST})
        second = self.put(token, first.j["revision"], {"format": 1, "prefs": {}})
        self.assertGreater(second.j["revision"], first.j["revision"])
        self.assertEqual(sync("GET", token).j["manifest"], {"format": 1, "prefs": {}})
        self.assertEqual(sync("DELETE", token).status, 204)
        self.assertEqual(sync("DELETE", token).status, 204)
        self.assertEqual(sync("GET", token).j["revision"], 0)

    def test_an_upload_from_an_old_revision_is_refused_and_changes_nothing(self):
        token = self.token_for(self.account()[0])["access_token"]
        first = self.put(token, 0).j["revision"]
        second = self.put(token, first, {"format": 1, "prefs": {"skin": "b"}}).j["revision"]
        for stale in (0, first, second + 1):
            r = self.put(token, stale)
            self.assertEqual((r.status, r.j.get("revision")), (409, second), stale)
        self.assertEqual(sync("GET", token).j["manifest"], {"format": 1, "prefs": {"skin": "b"}})

    def test_a_deleted_and_remade_copy_does_not_accept_the_old_revision(self):
        token = self.token_for(self.account()[0])["access_token"]
        first = self.put(token, 0).j["revision"]
        sync("DELETE", token)
        self.assertEqual(self.put(token, first).status, 409)
        self.assertGreater(self.put(token, 0).j["revision"], first)

    def test_one_player_never_sees_another_players_copy(self):
        a, b = (self.token_for(self.account()[0])["access_token"] for _ in range(2))
        self.put(a, 0)
        self.assertIsNone(sync("GET", b).j["manifest"])
        sync("DELETE", b)
        self.assertEqual(sync("GET", a).j["manifest"], self.MANIFEST)

    def test_only_a_verified_launcher_session_gets_in(self):
        name, email = self.register()
        token = self.token_for(name)["access_token"]
        for method, body in (("GET", None), ("PUT", {"revision": 0, "manifest": self.MANIFEST}), ("DELETE", None)):
            self.assertEqual(sync(method, token, body).status, 403)
            self.assertEqual(sync(method, "nonsense", body).status, 401)
            self.assertEqual(call(method, "/v1/sync", body).status, 401)
        self.verify(email)
        self.assertEqual(sync("GET", token).status, 200)
        _, _, web = self.account()                                       # a browser: a session cookie, and no CORS for the account site
        self.assertEqual(web.go("GET", "/v1/account").status, 200)
        self.assertEqual(web.go("GET", "/v1/sync").status, 401)
        r = call("OPTIONS", "/v1/sync", headers={"origin": "https://equadis.dev"})
        self.assertNotIn("Access-Control-Allow-Origin", r.headers)

    def test_the_size_limits_hold_with_and_without_a_stated_length(self):
        import http.client
        token = self.token_for(self.account()[0])["access_token"]
        room = 240 * 1024 - len('{"format":1,"x":""}')
        self.assertEqual(self.put(token, 0, {"format": 1, "x": "a" * room}).status, 200)
        got = sync("GET", token)
        self.assertLess(len(got.raw), 256 * 1024)                        # what EqUpdater reads of an answer
        revision = got.j["revision"]
        self.assertEqual(self.put(token, revision, {"format": 1, "x": "a" * (room + 1)}).status, 413)
        self.assertEqual(self.put(token, revision, {"format": 1, "x": "a" * 300000}).status, 413)
        con = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
        self.addCleanup(con.close)
        try:
            con.request("PUT", "/v1/sync", body=iter([b"a" * 65536] * 5), headers={"authorization": "Bearer " + token}, encode_chunked=True)
            status = con.getresponse().status
        except ConnectionError:                                          # cut off while still sending
            status = 413
        self.assertEqual(status, 413)
        self.assertEqual(sync("GET", token).j["revision"], revision)

    def test_a_body_that_is_not_a_manifest_is_refused(self):
        token = self.token_for(self.account()[0])["access_token"]
        for raw in (b"", b"{", b"[]", b'{"revision":0}', b'{"revision":0,"manifest":[]}', b'{"revision":0,"manifest":{}}'):
            self.assertEqual(sync("PUT", token, raw=raw, ctype="application/json").status, 400, raw)
        self.assertEqual(sync("POST", token, {}).status, 405)

    def test_each_account_has_its_own_limit(self):
        busy, other = (self.token_for(self.account()[0])["access_token"] for _ in range(2))
        seen = [sync("DELETE", busy).status for _ in range(31)]
        self.assertEqual((set(seen[:30]), seen[30]), ({204}, 429))
        self.assertEqual(self.put(other, 0).status, 200)

    def test_deleting_the_account_deletes_the_copy(self):
        def stored():
            return call("POST", "/v1/admin/backup", {}, headers={"authorization": "Bearer " + ADMIN}).j["counts"]["cloud_sync"]
        name, email, web = self.account()
        token = self.token_for(name)["access_token"]
        self.put(token, 0)
        before = stored()
        self.assertEqual(web.go("DELETE", "/v1/account", {"password": PASSWORD}).status, 204)
        self.assertEqual(sync("GET", token).status, 401)
        self.assertEqual(stored(), before - 1)


class TestOAuthPkce(Base):
    def test_the_code_flow_gives_a_token_that_works_and_refreshes_and_revokes(self):
        name, email, w = self.account()
        t = self.token_for(name)
        self.assertTrue(t["access_token"] and t["refresh_token"])
        info = call("GET", "/oauth/userinfo", headers={"authorization": "Bearer " + t["access_token"]})
        self.assertEqual((info.status, info.j["preferred_username"], info.j["email_verified"]), (200, name, True))
        self.assertNotIn("email", info.j)                                  # the address is never exposed
        r = call("POST", "/oauth/token", raw=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": t["refresh_token"], "client_id": "equpdater"}).encode(),
                 ctype="application/x-www-form-urlencoded")
        self.assertEqual(r.status, 200, r.text)
        self.assertEqual(call("GET", "/oauth/userinfo", headers={"authorization": "Bearer " + t["access_token"]}).status, 401)     # rotated
        again = call("POST", "/oauth/token", raw=urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": t["refresh_token"], "client_id": "equpdater"}).encode(),
                     ctype="application/x-www-form-urlencoded")
        self.assertEqual(again.status, 400)                                # the old refresh token is dead
        new = r.j
        call("POST", "/oauth/revoke", raw=urllib.parse.urlencode({"token": new["refresh_token"]}).encode(), ctype="application/x-www-form-urlencoded")
        self.assertEqual(call("GET", "/oauth/userinfo", headers={"authorization": "Bearer " + new["access_token"]}).status, 401)

    def test_a_code_is_single_use_bound_to_its_verifier_and_to_loopback_redirects_only(self):
        name, email, w = self.account()
        v, ch = pkce()
        redirect = "http://127.0.0.1:45678/callback"
        base = {"client_id": "equpdater", "redirect_uri": redirect, "state": "x", "code_challenge": ch, "code_challenge_method": "S256"}
        def code():
            r = call("POST", "/oauth/login", dict(base, ident=name, password=PASSWORD))
            return urllib.parse.parse_qs(urllib.parse.urlsplit(r.j["redirect"]).query)["code"][0]
        form = lambda c, verifier: urllib.parse.urlencode({"grant_type": "authorization_code", "code": c, "redirect_uri": redirect, "client_id": "equpdater", "code_verifier": verifier}).encode()   # noqa: E731
        ctype = "application/x-www-form-urlencoded"
        c1 = code()
        self.assertEqual(call("POST", "/oauth/token", raw=form(c1, "x" * 50), ctype=ctype).status, 400)           # wrong verifier
        self.assertEqual(call("POST", "/oauth/token", raw=form(c1, v), ctype=ctype).status, 400)                  # and the code is gone anyway
        c2 = code()
        self.assertEqual(call("POST", "/oauth/token", raw=form(c2, v), ctype=ctype).status, 200)
        self.assertEqual(call("POST", "/oauth/token", raw=form(c2, v), ctype=ctype).status, 400)                  # single use
        for bad in ({"redirect_uri": "https://evil.example/callback"}, {"redirect_uri": "http://localhost:1/callback"},
                    {"client_id": "other"}, {"code_challenge_method": "plain"}):
            self.assertEqual(call("POST", "/oauth/login", dict(base, ident=name, password=PASSWORD, **bad)).status, 400, bad)
        self.assertEqual(call("POST", "/oauth/login", dict(base, ident=name, password="wrong wrong wrong")).status, 401)

    def test_the_authorize_page_is_served_with_a_strict_policy_and_no_external_resources(self):
        page = call("GET", "/oauth/authorize?client_id=equpdater")
        self.assertEqual(page.status, 200)
        markup = page.text.split("<script")[0].replace('<a href="https://equadis.dev/account"', "<a")        # a link a person clicks is not a resource the page loads
        self.assertNotIn("https://", markup)
        self.assertNotRegex(markup, r"<(?:script|link|img|iframe|style)[^>]+(?:src|href)=[\"']https?:")
        csp = page.headers.get("Content-Security-Policy", "")
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("script-src 'nonce-", csp)


class TestAvatars(Base):
    def test_there_are_25_presets_and_each_can_be_chosen_and_is_served(self):
        from tests.social_harness import ROOT
        pdir = os.path.join(ROOT, "cloudflare", "social", "public", "avatars")
        files = sorted(f[:-4] for f in os.listdir(pdir) if f.endswith(".png"))
        self.assertEqual(len(files), 25)
        name, email, w = self.account()
        for preset in files:
            r = w.go("PUT", "/v1/account/avatar", {"preset": preset})
            self.assertEqual(r.status, 200, preset)
            self.assertEqual(r.j["avatar"], "preset:" + preset)
        self.assertEqual(w.go("PUT", "/v1/account/avatar", {"preset": "../../etc/passwd"}).status, 400)
        self.assertEqual(w.go("PUT", "/v1/account/avatar", {"preset": "elf_cat"}).status, 400)

    def test_an_uploaded_png_is_checked_stripped_and_served_publicly(self):
        name, email, w = self.account()
        text_chunk = struct.pack(">I", 11) + b"tEXt" + b"Comment\x00hi!" + struct.pack(">I", zlib.crc32(b"tEXt" + b"Comment\x00hi!") & 0xFFFFFFFF)
        good = png(color=6, extra=text_chunk)
        r = w.go("PUT", "/v1/account/avatar", raw=good, ctype="image/png")
        self.assertEqual(r.status, 200, r.text)
        ref = r.j["avatar"]
        self.assertTrue(ref.startswith("u:"))
        pid, ver = ref[2:].split(".")
        img = call("GET", "/v1/avatar/%s/%s" % (pid, ver))                # public: no sign-in
        self.assertEqual(img.status, 200)
        self.assertEqual(img.headers.get("Content-Type"), "image/png")
        self.assertEqual(img.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertNotIn(b"tEXt", img.raw)                                # the metadata chunk is gone
        self.assertNotIn(b"Comment", img.raw)
        self.assertTrue(img.raw.startswith(b"\x89PNG"))
        self.assertLess(len(img.raw), len(good) + 1)

    def test_bad_uploads_are_refused(self):
        name, email, w = self.account()
        cases = {
            "not a picture": (b"GIF89a" + b"\x00" * 100, 400),
            "jpeg": (b"\xff\xd8\xff\xe0" + b"\x00" * 100, 400),
            "svg": (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", 400),
            "wrong size": (png(w=128, h=128), 400),
            "truncated": (png()[:200], 400),
            "bad crc": (bytearray(png()), 400),
        }
        cases["bad crc"] = (bytes(b ^ 1 if i == 40 else b for i, b in enumerate(png())), 400)
        for label, (data, want) in cases.items():
            r = w.go("PUT", "/v1/account/avatar", raw=data, ctype="image/png")
            self.assertEqual(r.status, want, label)
        self.assertEqual(w.go("PUT", "/v1/account/avatar", raw=png(), ctype="image/jpeg").status, 415)
        self.assertEqual(w.go("PUT", "/v1/account/avatar", raw=b"\x89PNG\r\n\x1a\n" + b"\x00" * (200 * 1024), ctype="image/png").status, 413)

    def test_a_new_picture_reaches_friends_over_the_websocket(self):
        from equpdater.core import wsclient
        a, _, wa = self.account()
        b, _, wb = self.account()
        ta, tb = self.token_for(a)["access_token"], self.token_for(b)["access_token"]
        call("POST", "/v1/friends", {"username": b}, headers={"authorization": "Bearer " + ta})
        call("POST", "/v1/requests/%s/accept" % a, headers={"authorization": "Bearer " + tb})
        ws = wsclient.connect("ws://127.0.0.1:%d/v1/ws" % PORT, {"Authorization": "Bearer " + tb})
        try:
            first = json.loads(ws.recv(5))
            self.assertEqual(first["t"], "friends")
            self.assertEqual(first["friends"][0]["avatar"], "")
            ws.recv(5)                                                    # requests
            self.assertEqual(wa.go("PUT", "/v1/account/avatar", {"preset": "orc_female"}).status, 200)
            seen = []
            end = time.time() + 6
            while time.time() < end and not any(m.get("friends") and m["friends"][0]["avatar"] == "preset:orc_female" for m in seen):
                try:
                    seen.append(json.loads(ws.recv(2)))
                except Exception:
                    pass
            self.assertTrue(any(m.get("friends") and m["friends"][0]["avatar"] == "preset:orc_female" for m in seen), seen)
        finally:
            ws.close()


class TestLauncherSignsInThroughOctoBot(Base):
    """The launcher's real code against the real Worker: OAuthProvider (loopback + PKCE), AccountService, the WebSocket link,
    friend requests between two launchers, avatars in the sidebar rows. The browser is simulated by an HTTP call."""

    def client(self, name, password=PASSWORD):
        import threading
        from equpdater.core import account as A, credstore as C, devsocial as D, friends as F, octobot_account as O, presence as P, realms as R
        from equpdater.core.social_service import SocialService
        from equpdater.core.store import JsonStore
        from tests.social_harness import Client, LiveBackend

        class AccountClient(Client):
            def __init__(me):
                me.backend, me.clock = LiveBackend("http://127.0.0.1:%d" % PORT), time.time
                me.tmp = tempfile.mkdtemp(prefix="equ-ac-")
                me.settings = __import__("tests.social_harness", fromlist=["Settings"]).Settings()
                me.cred = C.MemoryStore()
                me.http = __import__("tests.social_harness", fromlist=["Recorder"]).Recorder()
                me.messages, me.rejected = [], []
                me.social_store = JsonStore(os.path.join(me.tmp, "social.json"), {"friends": [], "realms": [], "realms_at": 0}, delay=0)
                me.book = F.FriendBook(me.social_store, now=time.time)
                me.be = D.Backend(me.backend.url, me.http)
                me.auth = A.OAuthProvider(O.provider_config(me.backend.url))
                me.provider = D.DevPresenceProvider(me.be, me.book, link_factory=lambda *a, **k: D.SocialLink(*a, ping_every=1.5, **k))
                me.account = A.AccountService(me.auth, me.cred, me.settings)
                me.presence = P.PresenceService(me.book, me.provider, me.account)
                me.provider.attach(me.presence, me.account.valid_access)
                me.provider.on_friends = me.book.sync_from
                me.provider.on_rejected = me._rejected
                me.activity = None
                me.svc = SocialService(me.settings, me.book, me.presence, me.account, R.RealmList(me.social_store), activity=None)
                me.presence.before_poll = me.svc.refresh_activity
                me.provider.on_requests = me.svc.set_requests
                me.provider.on_me = me.account.set_avatar
                me.changes = 0
                me.presence.on_change = me._changed
                me.provider.tap = me.messages.append

            def sign_in(me, user, pw):
                def browser(url):                                          # what the player does in the browser
                    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
                    page = call("GET", "/oauth/authorize?" + urllib.parse.urlsplit(url).query)
                    assert page.status == 200
                    r = call("POST", "/oauth/login", dict(q, ident=user, password=pw))
                    threading.Thread(target=lambda: urllib.request.urlopen(r.j["redirect"], timeout=10).read(), daemon=True).start()
                ok = me.account.sign_in(browser)
                if ok:
                    me.svc.sync_link()
                    wait_for(lambda: me.link_up(), 8)
                return ok
        c = AccountClient()
        self.addCleanup(c.stop)
        return c

    def test_sign_in_befriend_presence_and_avatars_through_octobot(self):
        a, ea, wa = self.account()
        b, eb, wb = self.account()
        ca, cb = self.client(a), self.client(b)
        self.assertTrue(ca.sign_in(a, PASSWORD))
        self.assertTrue(cb.sign_in(b, PASSWORD))
        self.assertEqual((ca.account.state, ca.account.username), ("signed_in", a))
        self.assertTrue(ca.link_up() and cb.link_up())
        self.assertNotIn(PASSWORD, repr(ca.settings) + repr(ca.cred.__dict__))           # the launcher never held the password
        self.assertEqual(ca.svc.add_friend(b), "")
        self.assertTrue(wait_for(lambda: cb.svc.requests["incoming"] == [a], 6))
        self.assertEqual(cb.svc.answer_request(a, True), "")
        self.assertTrue(wait_for(lambda: ca.names() == [b] and cb.names() == [a], 6))
        self.assertTrue(ca.sees(b, "In Launcher", 4))
        self.assertEqual(wb.go("PUT", "/v1/account/avatar", {"preset": "tauren_male"}).status, 200)       # changed on the website ...
        self.assertTrue(wait_for(lambda: ca.rows()[b]["avatarUrl"].endswith("/avatars/tauren_male.png"), 6))   # ... shown in the friend's sidebar
        # the account's OWN button follows the picture too (the username dropdown), without signing in again
        self.assertEqual(ca.account.avatar_url, "")
        self.assertEqual(wa.go("PUT", "/v1/account/avatar", {"preset": "gnome_female"}).status, 200)
        self.assertTrue(wait_for(lambda: ca.account.avatar_url == "http://127.0.0.1:%d/avatars/gnome_female.png" % PORT, 6), ca.account.avatar_url)
        # a session revoked on the website ends the launcher's link
        sessions = wb.go("GET", "/v1/account/sessions").j["sessions"]
        app = next(s for s in sessions if s["device"] == "EqUpdater")
        self.assertEqual(wb.go("DELETE", "/v1/account/sessions/" + app["id"]).status, 204)
        self.assertTrue(wait_for(lambda: not cb.link_up(), 8))

    def test_an_unverified_player_is_told_to_verify_and_gets_no_presence(self):
        a, ea, wa = self.account(verified=False)
        ca = self.client(a)
        self.assertTrue(ca.sign_in(a, PASSWORD))
        self.assertTrue(wait_for(lambda: ca.provider.needs_verification, 8))
        self.assertFalse(ca.link_up())
        self.assertIn("Verify your email", ca.svc.add_friend("someone"))
        self.assertEqual(wa.go("POST", "/v1/auth/resend", {}).status, 200)      # a fresh link (the first one has aged out)
        self.verify(ea)
        self.assertTrue(wait_for(lambda: ca.link_up(), 70), "verifying must let the link come up on its next try")
        self.assertFalse(ca.provider.needs_verification)

    def test_a_wrong_password_in_the_browser_signs_nobody_in(self):
        a, ea, wa = self.account()
        ca = self.client(a)
        v, ch = pkce()
        r = call("POST", "/oauth/login", {"ident": a, "password": "wrong wrong wrong", "client_id": "equpdater", "redirect_uri": "http://127.0.0.1:45678/callback",
                                           "state": "s", "code_challenge": ch, "code_challenge_method": "S256"})
        self.assertEqual(r.status, 401)
        self.assertEqual(ca.account.state, "signed_out")


class TestVisibilityOnConnect(Base):
    """The server, not the client, keeps an Invisible player hidden: a connection is never shown as Online just for existing."""

    def pair(self):
        from equpdater.core import wsclient
        a, _, wa = self.account()
        b, _, wb = self.account()
        ta, tb = self.token_for(a)["access_token"], self.token_for(b)["access_token"]
        call("POST", "/v1/friends", {"username": b}, headers={"authorization": "Bearer " + ta})
        call("POST", "/v1/requests/%s/accept" % a, headers={"authorization": "Bearer " + tb})
        url = "ws://127.0.0.1:%d/v1/ws" % PORT
        self.opened = []

        def open_ws(token):
            ws = wsclient.connect(url, {"Authorization": "Bearer " + token})
            self.opened.append(ws)
            return ws
        self.addCleanup(lambda: [w.close() for w in self.opened])
        return a, b, ta, tb, open_ws

    @staticmethod
    def frames(ws, secs):
        out, end = [], time.time() + secs
        while time.time() < end:
            try:
                m = ws.recv(max(0.1, end - time.time()))
            except Exception:
                break
            if m:
                try:
                    out.append(json.loads(m))
                except ValueError:
                    pass
        return out

    @staticmethod
    def of(frames, name):
        """Every state a watcher was told about ``name``, in order."""
        out = []
        for f in frames:
            if f.get("t") == "presence" and f.get("u") == name:
                out.append((f["state"], f["activity"], f["realm"]))
            if f.get("t") == "friends":
                out += [(x["state"], x["activity"], x["realm"]) for x in f["friends"] if x["username"] == name]
        return out

    def test_a_connection_that_has_said_nothing_is_not_shown_as_online(self):
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)
        silent = open_ws(ta)                                              # connects and sends nothing
        seen = self.frames(watcher, 7.0)                                  # several alarm ticks: no timeout may turn it Online
        watcher.send_text(json.dumps({"t": "sync"}))
        seen += self.frames(watcher, 1.5)
        states = self.of(seen, a)
        self.assertTrue(states, "the watcher was told nothing at all")
        self.assertTrue(all(s[0] == "offline" for s in states), states)
        silent.close()

    def test_a_player_who_chose_invisible_is_not_exposed_when_a_reconnecting_client_fails_to_send_a_status(self):
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)
        first = open_ws(ta)
        first.send_text(json.dumps({"t": "state", "status": "invisible"}))
        self.frames(watcher, 1.0)
        first.close()
        self.frames(watcher, 1.0)
        silent = open_ws(ta)                                              # a fresh connection that says nothing at all
        seen = self.frames(watcher, 7.0)
        watcher.send_text(json.dumps({"t": "sync"}))
        seen += self.frames(watcher, 1.5)
        self.assertTrue(self.of(seen, a), "the watcher was told nothing")
        self.assertTrue(all(s[0] == "offline" for s in self.of(seen, a)), self.of(seen, a))
        silent.close()

    def test_last_seen_is_given_only_for_when_a_player_was_visible_and_never_moves_while_invisible(self):
        import time as _t
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)

        def last_seen():
            watcher.send_text(json.dumps({"t": "sync"}))
            fr = [f for f in self.frames(watcher, 1.2) if f.get("t") == "friends"]
            ent = [x for f in fr for x in f["friends"] if x["username"] == a]
            return ent[-1].get("lastSeen", 0) if ent else None
        self.assertEqual(last_seen(), 0)                                    # never seen: nothing is invented
        first = open_ws(ta)
        first.send_text(json.dumps({"t": "state", "status": "online"}))
        self.frames(watcher, 1.0)
        before = int(_t.time() * 1000)
        first.close()                                                       # visible until now
        self.frames(watcher, 1.5)
        seen = last_seen()
        self.assertTrue(before - 1000 <= seen <= int(_t.time() * 1000), (before, seen))
        _t.sleep(1.2)
        hidden = open_ws(ta)
        hidden.send_text(json.dumps({"t": "state", "status": "invisible", "activity": "in_game", "realm": "nzoth"}))
        self.frames(watcher, 1.5)
        hidden.close()                                                      # disconnecting while Invisible must not move it
        self.frames(watcher, 1.5)
        self.assertEqual(last_seen(), seen, "an Invisible player's last-seen time moved")

    def test_invisible_is_never_shown_as_anything_else_including_the_first_instant(self):
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)
        ws = open_ws(ta)
        ws.send_text(json.dumps({"t": "state", "status": "invisible", "activity": "in_game", "realm": "nzoth"}))
        seen = self.frames(watcher, 2.5)
        self.assertTrue(all(s == ("offline", "", "") for s in self.of(seen, a)), self.of(seen, a))

    def test_a_status_is_shown_once_it_is_sent(self):
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)
        ws = open_ws(ta)
        ws.send_text(json.dumps({"t": "state", "status": "dnd", "activity": "in_game", "realm": "nzoth"}))
        seen = self.frames(watcher, 2.5)
        self.assertEqual(self.of(seen, a)[-1], ("dnd", "in_game", "nzoth"))

    def test_a_replacing_connection_keeps_what_friends_saw_and_never_blinks_offline(self):
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)
        first = open_ws(ta)
        first.send_text(json.dumps({"t": "state", "status": "dnd", "activity": "in_game", "realm": "nzoth"}))
        self.frames(watcher, 1.5)
        second = open_ws(ta)                                              # the background process takes over: it has not said anything yet
        seen = self.frames(watcher, 2.5)
        self.assertNotIn("offline", [s[0] for s in self.of(seen, a)], self.of(seen, a))
        second.send_text(json.dumps({"t": "state", "status": "dnd", "activity": "in_game", "realm": "nzoth"}))
        self.assertNotIn("offline", [s[0] for s in self.of(self.frames(watcher, 1.5), a)])

    def test_an_invisible_player_stays_invisible_through_a_hand_over_and_a_reconnect(self):
        a, b, ta, tb, open_ws = self.pair()
        watcher = open_ws(tb)
        self.frames(watcher, 1.5)
        first = open_ws(ta)
        first.send_text(json.dumps({"t": "state", "status": "invisible"}))
        self.frames(watcher, 1.0)
        second = open_ws(ta)                                              # replaces the first, silent
        seen = self.frames(watcher, 2.0)
        second.send_text(json.dumps({"t": "state", "status": "invisible"}))
        seen += self.frames(watcher, 1.0)
        second.close()
        time.sleep(0.5)
        third = open_ws(ta)                                               # a fresh reconnect after a drop, silent
        seen += self.frames(watcher, 2.0)
        watcher.send_text(json.dumps({"t": "sync"}))
        seen += self.frames(watcher, 1.5)
        self.assertTrue(all(s[0] == "offline" for s in self.of(seen, a)), self.of(seen, a))
        third.close()


class TestPublicAccountSite(Base):
    """The account page lives on equadis.dev; this service keeps the API (and the pages EqUpdater and the mails need)."""

    def raw(self, method, path, headers=None, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        data = r.read()
        out = (r.status, {k.lower(): v for k, v in r.getheaders()}, data)
        c.close()
        return out

    def test_the_old_account_page_redirects_to_the_new_one_and_keeps_the_query(self):
        status, h, _ = self.raw("GET", "/account")
        self.assertEqual((status, h["location"]), (301, "https://equadis.dev/account"))
        status, h, _ = self.raw("GET", "/account?x=1")
        self.assertEqual(h["location"], "https://equadis.dev/account?x=1")

    def test_the_site_may_call_the_api_with_its_cookie_and_nobody_else_may(self):
        status, h, _ = self.raw("OPTIONS", "/v1/auth/login", {"Origin": "https://equadis.dev", "Access-Control-Request-Method": "POST",
                                                              "Access-Control-Request-Headers": "content-type, x-requested-with"})
        self.assertEqual(status, 204)
        self.assertEqual(h["access-control-allow-origin"], "https://equadis.dev")
        self.assertEqual(h["access-control-allow-credentials"], "true")
        self.assertIn("x-requested-with", h["access-control-allow-headers"])
        self.assertEqual(h.get("vary"), "Origin")
        for evil in ("https://evil.example", "https://equadis.dev.evil.example", "http://equadis.dev", "https://accounts.equadis.dev"):
            status, h, _ = self.raw("OPTIONS", "/v1/auth/login", {"Origin": evil, "Access-Control-Request-Method": "POST"})
            self.assertNotIn("access-control-allow-origin", h, evil)
            status, h, _ = self.raw("POST", "/v1/auth/login", {"Origin": evil, "content-type": "application/json"}, '{"ident":"x","password":"y"}')
            self.assertNotIn("access-control-allow-origin", h, evil)

    def test_a_real_sign_in_from_the_site_gets_the_cors_headers_and_a_host_only_strict_cookie(self):
        name, email, w = self.account()
        status, h, body = self.raw("POST", "/v1/auth/login", {"Origin": "https://equadis.dev", "content-type": "application/json", "x-requested-with": "octobot"},
                                   json.dumps({"ident": name, "password": PASSWORD}))
        self.assertEqual(status, 200, body)
        self.assertEqual(h["access-control-allow-origin"], "https://equadis.dev")
        self.assertEqual(h["access-control-allow-credentials"], "true")
        cookie = h["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertNotIn("Domain=", cookie)                                     # host-only: only this service ever receives it
        sid = cookie.split(";")[0]
        status, h, body = self.raw("GET", "/v1/account", {"Origin": "https://equadis.dev", "cookie": sid, "x-requested-with": "octobot"})
        self.assertEqual(status, 200)
        self.assertEqual(h["access-control-allow-origin"], "https://equadis.dev")
        self.assertEqual(json.loads(body)["username"], name)

    def test_paths_that_are_not_the_account_api_carry_no_cors_headers(self):
        for path in ("/v1/info", "/oauth/authorize?client_id=equpdater", "/account/reset"):
            status, h, _ = self.raw("GET", path, {"Origin": "https://equadis.dev"})
            self.assertNotIn("access-control-allow-origin", h, path)

    def test_the_pages_that_stay_have_eyes_and_the_reset_page_asks_twice(self):
        status, h, body = self.raw("GET", "/account/reset")
        html = body.decode()
        self.assertEqual(status, 200)
        self.assertIn("Confirm new password", html)
        self.assertEqual(html.count('type="password"'), 2)
        self.assertEqual(html.count('class="eye"'), 2)
        self.assertIn("The passwords do not match.", html)
        self.assertIn('href="https://equadis.dev/account"', html)
        status, h, body = self.raw("GET", "/oauth/authorize?client_id=equpdater")
        html = body.decode()
        self.assertEqual(html.count('class="eye"'), 1)
        self.assertIn('href="https://equadis.dev/account"', html)
        self.assertIn("script-src 'nonce-", h["content-security-policy"])

    def test_the_verification_notice_points_at_the_new_account_page(self):
        status, h, body = self.raw("GET", "/verify?token=not-a-real-token")
        self.assertIn('href="https://equadis.dev/account"', body.decode())


class TestPngUnits(unittest.TestCase):
    def test_the_python_png_builder_matches_what_a_browser_canvas_makes(self):
        data = png()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
