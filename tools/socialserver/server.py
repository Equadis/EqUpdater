"""The EqUpdater social TEST backend, reference implementation (protocol v4): accounts, friends and real-time
presence over WebSockets. Standard library only (sqlite3 + http.server).

    python tools/socialserver/server.py --port 8787 [--host 0.0.0.0] [--db social-test.sqlite]

This is the local twin of the hosted Cloudflare Worker (cloudflare/social): the same protocol, the same rules,
so one test suite runs against both (tests/test_v3_social_backend.py). It is for development and testing, not
production authentication; see docs/v3/SOCIAL_TEST_BACKEND.md.

Protocol v4 (JSON; ``Authorization: Bearer <session token>`` except info/register)
  GET    /v1/info                       -> {"protocol":4}
  POST   /v1/register {username}        -> 200 {username,token} | 400 | 409 taken | 429
  POST   /v1/logout                     -> 204 (the connection ends; the account and its session stay yours)
  GET    /v1/me                         -> 200 {username}
  POST   /v1/friends {username}         -> 200 {username,state:"requested"|"friends"} | 400 | 404 | 409
                                           (a friend REQUEST; if that user already asked you it is an acceptance)
  POST   /v1/requests/<name>/accept     -> 204 | 404   (an incoming request)
  POST   /v1/requests/<name>/decline    -> 204 | 404
  DELETE /v1/requests/<name>            -> 204 | 404   (withdraw one you sent)
  PUT    /v1/friends/<name> {favourite} -> 204 | 404   (a personal preference, never shown to the other side)
  DELETE /v1/friends/<name>             -> 204 | 404   (ends the friendship for both)
  GET    /v1/ws  (Upgrade: websocket)   -> presence stream, below
  GET    /v1/admin/metrics (admin key)  -> private counters

WebSocket messages (text, JSON; the text "ping" is answered "pong" and is the heartbeat):
  server -> client  {"t":"friends","friends":[{username,favourite,state,activity,realm}]}   (on connect and on edits)
                    {"t":"requests","incoming":[name],"outgoing":[name]}                    (on connect; at once to both sides on a change)
                    {"t":"presence","u":name,"state","activity","realm"}                   (only to friends of the changer)
                    {"t":"bye","reason"}                                                   (replaced / lapsed / signed out)
  client -> server  {"t":"state","status":"online|away|dnd|invisible","activity":"launcher|in_game","realm":""}
A name belongs to its account for good: nobody else can take it, online or not (names are unique ignoring
case). The one secret is a random session token, made at registration, stored here only as a SHA-256 hash and kept
by the launcher in the OS credential manager; there is no password, recovery or transfer (a lost token loses the
name, which is fine for a test system that is wiped before real sign-in). Presence lives in memory: one connection per account (a new
one replaces the old), offline the moment the connection closes or goes quiet for ``ttl`` seconds. An invisible
player is reported to others as offline and their activity and realm are never kept or sent.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import re
import secrets
import socket
import sqlite3
import struct
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

NAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,20}$")
STATUSES = ("online", "away", "dnd", "invisible")
ACTIVITIES = ("launcher", "in_game")
REALMS = ("nzoth", "yshaarj", "cthun")
TTL = 120.0                    # seconds of silence before a connection is dropped (clients ping every 45)
MAX_BODY = 4096
MAX_FRAME = 4096
MAX_STATE = 1024                 # every message but a chat message
MAX_TEXT = 500                   # characters in one chat message
MAX_WAITING = 100                # undelivered messages from one sender to one friend
INBOX_BATCH = 20
MESSAGE_DAYS = 30                # an undelivered message is dropped after this
MAX_FRIENDS = 200
MAX_REQUESTS = 50                # pending outgoing friend requests per account
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Limiter:
    """Sliding-window counters: ``hit(key, limit, window)`` is True while under the limit."""

    def __init__(self, now):
        self.now, self.hits, self.lock = now, {}, threading.Lock()

    def hit(self, key, limit, window) -> bool:
        with self.lock:
            t = self.now()
            q = [x for x in self.hits.get(key, []) if t - x < window]
            if len(q) >= limit:
                self.hits[key] = q
                return False
            q.append(t)
            self.hits[key] = q
            return True


class Conn:
    """One WebSocket connection."""

    def __init__(self, sock, account, name):
        self.sock, self.account, self.name = sock, account, name
        self.status, self.activity, self.realm = "online", "launcher", ""
        self.pending = 0                      # 1: no status received yet (shown as offline); 2: status inherited from the connection this one replaced
        self.born = time.time()
        self.last_rx = time.time()
        self.lock = threading.Lock()
        self.open = True
        self.tokens = 20.0
        self.refilled = time.time()

    def send(self, obj) -> bool:
        data = (obj if isinstance(obj, str) else json.dumps(obj, separators=(",", ":"))).encode()
        head = b"\x81" + (bytes([len(data)]) if len(data) < 126 else b"\x7e" + struct.pack(">H", len(data)))
        try:
            with self.lock:
                self.sock.sendall(head + data)
            return True
        except OSError:
            self.open = False
            return False

    def close(self, code=1000):
        if not self.open:
            return
        self.open = False
        try:
            with self.lock:
                self.sock.sendall(b"\x88\x02" + struct.pack(">H", code))
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class Hub:
    def __init__(self, path=":memory:", ttl=TTL, now=time.time, admin_key="", caps=None):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.RLock()
        self.ttl, self.now = ttl, now
        self.admin_hash = sha(admin_key) if admin_key else ""
        self.caps = {"register_per_ip_hour": 20, "ws_per_account_10min": 40,
                     "friend_adds_hour": 120, "accounts": 500, "messages_minute": 30, **(caps or {})}
        self.limits = Limiter(now)
        self.conns: dict = {}                       # account id -> Conn
        self.counters = {"http": 0, "errors": 0, "ws_connects": 0, "ws_in": 0, "ws_out": 0}
        self.peak = {"conn": 0, "game": 0}
        self.last_seen = {}                                                 # account id -> ms; in memory (a test server)
        with self.lock:
            self.db.executescript("""
                create table if not exists accounts (id text primary key, name text not null, key text not null unique,
                    session_hash text not null, recovery_hash text not null default '',   -- recovery_hash: unused, kept so older databases still load
                    created real not null, last_day integer not null);
                create index if not exists accounts_session on accounts(session_hash);
                create table if not exists friends (owner text not null, friend text not null,
                    favourite integer not null default 0, primary key (owner, friend));
                create index if not exists friends_friend on friends(friend);
                create table if not exists requests (from_id text not null, to_id text not null, created real not null,
                    primary key (from_id, to_id));
                create index if not exists requests_to on requests(to_id);
                create table if not exists messages (id integer primary key autoincrement, from_id text not null,
                    to_id text not null, body text not null, ts integer not null);
                create index if not exists messages_to on messages(to_id, id);
            """)
            # Protocol v4: a friendship is mutual. A one-way row from an earlier test version is not one: it becomes
            # a pending request from its owner, which the other side may accept.
            self.db.execute("insert or ignore into requests (from_id, to_id, created) select owner, friend, ? from friends f "
                            "where not exists (select 1 from friends g where g.owner=f.friend and g.friend=f.owner)", (self.now(),))
            self.db.execute("delete from friends where not exists (select 1 from friends g where g.owner=friends.friend and g.friend=friends.owner)")
            self.db.commit()
        self.stop_reaper = threading.Event()
        threading.Thread(target=self._reaper, daemon=True).start()

    # -- helpers ---------------------------------------------------------------------------------
    def day(self) -> int:
        return int(self.now() // 86400)

    def account_for_token(self, token: str):
        if not token:
            return None
        with self.lock:
            row = self.db.execute("select id, name, key, last_day from accounts where session_hash=?", (sha(token),)).fetchone()
            if row and row[3] != self.day():
                self.db.execute("update accounts set last_day=? where id=?", (self.day(), row[0]))
                self.db.commit()
        return row[:3] if row else None

    # -- accounts ----------------------------------------------------------------------------------
    def register(self, name, ip):
        if not isinstance(name, str) or not NAME_RE.match(name):
            return 400, {"error": "A username is 3 to 20 letters, numbers, dashes or underscores."}
        if not self.limits.hit("reg:" + ip, self.caps["register_per_ip_hour"], 3600):
            return 429, {"error": "Too many attempts from here. Try again later."}
        with self.lock:
            if self.db.execute("select count(*) from accounts").fetchone()[0] >= self.caps["accounts"]:
                return 503, {"error": "The test environment is full."}
            if self.db.execute("select 1 from accounts where key=?", (name.lower(),)).fetchone():
                return 409, {"error": "That username is taken."}
            token = secrets.token_urlsafe(32)
            self.db.execute("insert into accounts (id, name, key, session_hash, recovery_hash, created, last_day) values (?,?,?,?,'',?,?)",
                            (uuid.uuid4().hex, name, name.lower(), sha(token), self.now(), self.day()))
            self.db.commit()
        return 200, {"username": name, "token": token}

    def logout(self, account_id):
        conn = self.conns.get(account_id)
        if conn:
            conn.send({"t": "bye", "reason": "signed out"})
            conn.close(1000)

    # -- friends and friend requests -----------------------------------------------------------------
    def _account(self, name):
        return self.db.execute("select id, name from accounts where key=?", ((name or "").lower(),)).fetchone()

    def add_friend(self, owner, name):
        """Send a friend request (or accept the one that is waiting from the other side)."""
        if not isinstance(name, str) or not NAME_RE.match(name):
            return 400, {"error": "That is not a valid username."}
        if not self.limits.hit("add:" + owner, self.caps["friend_adds_hour"], 3600):
            return 429, {"error": "Too many friend requests. Try again later."}
        with self.lock:
            row = self._account(name)
            if not row:
                return 404, {"error": "No user has that name."}
            other = row[0]
            if other == owner:
                return 400, {"error": "You cannot add yourself."}
            if self.db.execute("select 1 from friends where owner=? and friend=?", (owner, other)).fetchone():
                return 409, {"error": "You are already friends."}
            if self.db.execute("select 1 from requests where from_id=? and to_id=?", (owner, other)).fetchone():
                return 409, {"error": "You already sent a friend request to this user."}
            if self.db.execute("select count(*) from friends where owner=?", (owner,)).fetchone()[0] >= MAX_FRIENDS:
                return 400, {"error": "The friends list is full."}
            if self.db.execute("select count(*) from requests where from_id=?", (owner,)).fetchone()[0] >= MAX_REQUESTS:
                return 400, {"error": "Too many pending friend requests. Withdraw one first."}
            if self.db.execute("select 1 from requests where from_id=? and to_id=?", (other, owner)).fetchone():
                self._befriend(owner, other)                                   # both asked: that is an acceptance
                state = "friends"
            else:
                self.db.execute("insert into requests (from_id, to_id, created) values (?,?,?)", (owner, other, self.now()))
                state = "requested"
            self.db.commit()
        self.push_social(owner, other)
        return 200, {"username": row[1], "state": state}

    def _befriend(self, a, b):
        self.db.execute("delete from requests where (from_id=? and to_id=?) or (from_id=? and to_id=?)", (a, b, b, a))
        self.db.execute("insert or ignore into friends(owner, friend) values (?,?)", (a, b))
        self.db.execute("insert or ignore into friends(owner, friend) values (?,?)", (b, a))

    def answer_request(self, me, name, accept):
        """Accept or decline an incoming request."""
        with self.lock:
            row = self._account(name)
            n = self.db.execute("select 1 from requests where from_id=? and to_id=?", (row[0] if row else "", me)).fetchone()
            if not n:
                return 404
            if accept:
                self._befriend(me, row[0])
            else:
                self.db.execute("delete from requests where from_id=? and to_id=?", (row[0], me))
            self.db.commit()
        self.push_social(me, row[0])
        return 204

    def withdraw_request(self, me, name):
        with self.lock:
            row = self._account(name)
            cur = self.db.execute("delete from requests where from_id=? and to_id=?", (me, row[0] if row else ""))
            self.db.commit()
        if cur.rowcount:
            self.push_social(me, row[0])
        return 204 if cur.rowcount else 404

    def set_favourite(self, owner, name, value):
        with self.lock:
            row = self.db.execute("select id from accounts where key=?", ((name or "").lower(),)).fetchone()
            cur = self.db.execute("update friends set favourite=? where owner=? and friend=?",
                                  (1 if value else 0, owner, row[0] if row else ""))
            self.db.commit()
        if cur.rowcount:
            self.push_friends(owner)
        return 204 if cur.rowcount else 404

    def remove_friend(self, owner, name):
        """Ending a friendship ends it for both."""
        with self.lock:
            row = self.db.execute("select id from accounts where key=?", ((name or "").lower(),)).fetchone()
            other = row[0] if row else ""
            cur = self.db.execute("delete from friends where owner=? and friend=?", (owner, other))
            self.db.execute("delete from friends where owner=? and friend=?", (other, owner))
            self.db.execute("delete from messages where (from_id=? and to_id=?) or (from_id=? and to_id=?)", (owner, other, other, owner))
            self.db.commit()
        if cur.rowcount:
            self.push_social(owner, other)
        return 204 if cur.rowcount else 404

    def requests_view(self, me):
        with self.lock:
            inc = self.db.execute("select a.name from requests r join accounts a on a.id=r.from_id where r.to_id=? order by r.created", (me,)).fetchall()
            out = self.db.execute("select a.name from requests r join accounts a on a.id=r.to_id where r.from_id=? order by r.created", (me,)).fetchall()
        return {"incoming": [r[0] for r in inc], "outgoing": [r[0] for r in out]}

    def push_requests(self, me):
        c = self.conns.get(me)
        if c and c.open:
            self.send(c, {"t": "requests", **self.requests_view(me)})

    def push_social(self, *accounts):
        """After a request or a friendship changed: tell each side, at once, its own lists."""
        for acct in dict.fromkeys(accounts):
            self.push_friends(acct)
            self.push_requests(acct)

    # -- messages: held only until the friend's launcher has taken them -------------------------------
    def message(self, conn, msg: dict):
        cid = str(msg.get("cid") or "")[:32]

        def refuse(why):
            self.send(conn, {"t": "unsent", "cid": cid, "error": why})
        body = msg.get("body")
        body = body.strip() if isinstance(body, str) else ""
        if not body or len(body) > MAX_TEXT:
            return refuse("A message is 1 to 500 characters.")
        if not self.limits.hit("msg:" + conn.account, self.caps["messages_minute"], 60):
            return refuse("You are sending messages too fast. Wait a moment.")
        now = int(self.now() * 1000)
        with self.lock:
            row = self._account(str(msg.get("to") or ""))
            if not row or not self.db.execute("select 1 from friends where owner=? and friend=?", (conn.account, row[0])).fetchone():
                return refuse("You can only message friends.")
            self.db.execute("delete from messages where ts < ?", (now - MESSAGE_DAYS * 86400000,))
            if self.db.execute("select count(*) from messages where from_id=? and to_id=?", (conn.account, row[0])).fetchone()[0] >= MAX_WAITING:
                return refuse("This friend has too many messages waiting.")
            mid = self.db.execute("insert into messages (from_id, to_id, body, ts) values (?,?,?,?)",
                                  (conn.account, row[0], body, now)).lastrowid
            self.db.commit()
        self.send(conn, {"t": "sent", "cid": cid, "id": mid, "ts": now})
        other = self.conns.get(row[0])
        if other and other.open:
            self.send(other, {"t": "msg", "id": mid, "from": conn.name, "body": body, "ts": now})

    def inbox(self, conn):
        """What is waiting, a batch at a time: the next one follows the acknowledgement."""
        with self.lock:
            rows = self.db.execute("select m.id, a.name, m.body, m.ts from messages m join accounts a on a.id=m.from_id "
                                   "where m.to_id=? and m.ts >= ? order by m.id limit ?",
                                   (conn.account, int(self.now() * 1000) - MESSAGE_DAYS * 86400000, INBOX_BATCH)).fetchall()
        self.send(conn, {"t": "inbox", "messages": [{"id": i, "from": n, "body": b, "ts": ts} for i, n, b, ts in rows]})

    def ack(self, conn, msg: dict):
        ids = [i for i in (msg.get("ids") or [])[:INBOX_BATCH] if isinstance(i, int)]
        if not ids:
            return
        with self.lock:
            for i in ids:
                self.db.execute("delete from messages where id=? and to_id=?", (i, conn.account))
            self.db.commit()
            more = self.db.execute("select 1 from messages where to_id=? limit 1", (conn.account,)).fetchone()
        if more and len(ids) == INBOX_BATCH:
            self.inbox(conn)

    # -- presence ---------------------------------------------------------------------------------------
    def seen_view(self, acct):
        """What others see of an account: its connection, or offline plus when it was last seen visible (never moved while Invisible)."""
        view = self.shown(self.conns.get(acct))
        if view["state"] == "offline" and self.last_seen.get(acct):
            view["lastSeen"] = self.last_seen[acct]
        return view

    @staticmethod
    def shown(conn):
        """How others see a connection. Invisible and absent both read as offline, with nothing else."""
        if conn is None or not conn.open or conn.status == "invisible":
            return {"state": "offline", "activity": "", "realm": ""}
        return {"state": conn.status, "activity": conn.activity, "realm": conn.realm if conn.activity == "in_game" else ""}

    def friends_view(self, owner):
        with self.lock:
            rows = self.db.execute("select a.id, a.name, f.favourite from friends f join accounts a on a.id=f.friend "
                                   "where f.owner=? order by a.name", (owner,)).fetchall()
        return [{"username": n, "favourite": bool(fav), **self.seen_view(i)} for i, n, fav in rows]

    def push_friends(self, owner):
        c = self.conns.get(owner)
        if c and c.open:
            self.send(c, {"t": "friends", "friends": self.friends_view(owner)})

    def send(self, conn, obj):
        if conn.send(obj):
            self.counters["ws_out"] += 1

    def broadcast_presence(self, conn_or_acct, name):
        """Tell exactly the accounts that have this one as a friend, if they are connected."""
        acct = conn_or_acct.account if isinstance(conn_or_acct, Conn) else conn_or_acct
        with self.lock:
            owners = [r[0] for r in self.db.execute("select owner from friends where friend=?", (acct,)).fetchall()]
        msg = {"t": "presence", "u": name, **self.seen_view(acct)}
        for o in owners:
            c = self.conns.get(o)
            if c and c.open:
                self.send(c, msg)

    def connected(self, conn: Conn):
        old = self.conns.get(conn.account)
        # A new connection is never shown as Online just because it exists: until its first status message it takes the state of the
        # connection it replaces (the same account, so nothing new is revealed and a hand-over does not blink), or, with none,
        # reads as offline (Invisible). The client's first frame is its status. There is deliberately no timeout that turns a silent connection
        # Online: the server cannot know whether that player chose Invisible.
        if old and old.open:
            conn.status, conn.activity, conn.realm, conn.pending = old.status, old.activity, old.realm, 2
        else:
            conn.status, conn.activity, conn.realm, conn.pending = "invisible", "launcher", "", 1
        self.conns[conn.account] = conn
        if old and old.open:
            old.send({"t": "bye", "reason": "replaced"})
            old.close(4000)
        self.counters["ws_connects"] += 1
        self.peak["conn"] = max(self.peak["conn"], sum(1 for c in self.conns.values() if c.open))
        self.send(conn, {"t": "friends", "friends": self.friends_view(conn.account)})     # restore on every (re)connect
        self.send(conn, {"t": "requests", **self.requests_view(conn.account)})
        self.inbox(conn)
        self.broadcast_presence(conn, conn.name)

    def state(self, conn: Conn, msg: dict):
        status = msg.get("status") if msg.get("status") in STATUSES else "online"
        activity = msg.get("activity") if msg.get("activity") in ACTIVITIES else "launcher"
        realm = msg.get("realm") if msg.get("realm") in REALMS and activity == "in_game" else ""
        if status == "invisible":
            activity, realm = "launcher", ""                    # never kept, never sent
        first = bool(conn.pending)
        conn.pending = 0
        if not first and (status, activity, realm) == (conn.status, conn.activity, conn.realm):
            return
        if status == "invisible" and conn.status != "invisible":
            self.last_seen[conn.account] = int(time.time() * 1000)             # friends see them vanish now
        conn.status, conn.activity, conn.realm = status, activity, realm
        self.peak["game"] = max(self.peak["game"], sum(1 for c in self.conns.values() if c.open and c.activity == "in_game"))
        self.broadcast_presence(conn, conn.name)

    def disconnected(self, conn: Conn):
        conn.open = False
        if self.conns.get(conn.account) is conn:
            del self.conns[conn.account]
            if conn.status != "invisible":
                self.last_seen[conn.account] = int(time.time() * 1000)         # they were visible until now
            self.broadcast_presence(conn.account, conn.name)

    def _reaper(self):
        while not self.stop_reaper.wait(max(0.2, self.ttl / 4)):
            t = time.time()
            for c in list(self.conns.values()):
                if c.open and t - c.last_rx > self.ttl:
                    c.send({"t": "bye", "reason": "no heartbeat"})
                    c.close(1001)

    # -- private metrics ----------------------------------------------------------------------------------
    def metrics(self):
        with self.lock:
            accounts = self.db.execute("select count(*) from accounts").fetchone()[0]
            dau = self.db.execute("select count(*) from accounts where last_day=?", (self.day(),)).fetchone()[0]
        live = [c for c in self.conns.values() if c.open]
        return {"accounts": accounts, "daily_active": dau, "connected": len(live),
                "in_game": sum(1 for c in live if c.activity == "in_game" and c.status != "invisible"),
                "peak": dict(self.peak), **self.counters}


def make_handler(hub: Hub):
    class Handler(BaseHTTPRequestHandler):
        server_version = "EqUpdaterSocialTest/2"
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def ip(self):
            return self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()

        def _send(self, code, body=None, headers=None):
            raw = b"" if body is None else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)
            hub.counters["http"] += 1
            if code >= 400:
                hub.counters["errors"] += 1

        def _json(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("too large")
            data = json.loads(self.rfile.read(n).decode() or "{}") if n else {}
            if not isinstance(data, dict):
                raise ValueError("not an object")
            return data

        def _token(self):
            h = self.headers.get("Authorization") or ""
            return h[7:] if h.startswith("Bearer ") else ""

        def _route(self, method):
            path = urlsplit(self.path).path
            try:
                body = self._json() if method in ("POST", "PUT") else {}
            except (ValueError, UnicodeDecodeError):
                return self._send(400, {"error": "bad request"})
            if method == "GET" and path == "/v1/info":
                return self._send(200, {"protocol": 4})
            if method == "POST" and path == "/v1/register":
                code, out = hub.register(body.get("username"), self.ip())
                return self._send(code, out)
            if method == "GET" and path == "/v1/admin/metrics":
                if not hub.admin_hash or not hmac.compare_digest(sha(self._token()), hub.admin_hash):
                    return self._send(401, {"error": "no"})
                return self._send(200, hub.metrics())
            me = hub.account_for_token(self._token())
            if me is None:
                return self._send(401, {"error": "sign in again"})
            acct, name, _key = me
            if method == "GET" and path == "/v1/ws":
                if (self.headers.get("Upgrade") or "").lower() != "websocket":
                    return self._send(426, {"error": "a WebSocket connection is required"})
                return self._websocket(acct, name)
            if method == "GET" and path == "/v1/me":
                return self._send(200, {"username": name})
            if method == "POST" and path == "/v1/logout":
                hub.logout(acct)
                return self._send(204)
            if method == "POST" and path == "/v1/friends":
                code, out = hub.add_friend(acct, body.get("username"))
                return self._send(code, out)
            if path.startswith("/v1/requests/"):                                  # /v1/requests/<name>[/accept|/decline]
                rest = unquote(path[len("/v1/requests/"):])
                name, _, action = rest.partition("/")
                if method == "POST" and action in ("accept", "decline"):
                    return self._send(hub.answer_request(acct, name, action == "accept"))
                if method == "DELETE" and not action:
                    return self._send(hub.withdraw_request(acct, name))
            if path.startswith("/v1/friends/"):
                target = unquote(path[len("/v1/friends/"):])
                if method == "DELETE":
                    return self._send(hub.remove_friend(acct, target))
                if method == "PUT":
                    return self._send(hub.set_favourite(acct, target, bool(body.get("favourite"))))
            return self._send(404, {"error": "not found"})

        # -- the WebSocket ----------------------------------------------------------------------------
        def _websocket(self, acct, name):
            if not hub.limits.hit("ws:" + acct, hub.caps["ws_per_account_10min"], 600):
                return self._send(429, {"error": "Too many reconnections. Slow down."}, {"Retry-After": "30"})
            key = self.headers.get("Sec-WebSocket-Key") or ""
            accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept)
            self.end_headers()
            self.close_connection = True
            conn = Conn(self.connection, acct, name)
            self.connection.settimeout(0.5)
            hub.connected(conn)
            try:
                self._frames(conn)
            except (OSError, ValueError):
                pass
            finally:
                hub.disconnected(conn)
                try:
                    self.connection.close()
                except OSError:
                    pass

        def _read(self, n, conn):
            """Read exactly n bytes; wakes every half second to notice that the connection was closed from elsewhere
            (a blocked recv is not reliably interrupted by shutdown on every platform)."""
            buf = b""
            while len(buf) < n:
                if not conn.open:
                    raise OSError("closed")
                try:
                    chunk = self.connection.recv(n - len(buf))
                except socket.timeout:
                    continue
                if not chunk:
                    raise OSError("closed")
                buf += chunk
            return buf

        def _frames(self, conn):
            while conn.open:
                b1, b2 = self._read(2, conn)
                opcode, masked, ln = b1 & 0x0F, bool(b2 & 0x80), b2 & 0x7F
                if ln == 126:
                    ln = struct.unpack(">H", self._read(2, conn))[0]
                elif ln == 127:
                    ln = struct.unpack(">Q", self._read(8, conn))[0]
                if ln > MAX_FRAME or not masked:
                    conn.close(1009 if ln > MAX_FRAME else 1002)
                    return
                mask = self._read(4, conn)
                data = bytes(c ^ mask[i % 4] for i, c in enumerate(self._read(ln, conn)))
                conn.last_rx = time.time()
                if opcode == 8:
                    conn.close(1000)
                    return
                if opcode == 9:
                    with conn.lock:
                        conn.sock.sendall(b"\x8a" + bytes([len(data)]) + data)
                    continue
                if opcode != 1:
                    continue
                hub.counters["ws_in"] += 1
                text = data.decode("utf-8", "replace")
                if text == "ping":
                    conn.send("pong")
                    continue
                t = time.time()
                conn.tokens = min(20.0, conn.tokens + (t - conn.refilled) * 2.0)      # 20 messages, refilled at 2 per second
                conn.refilled = t
                if conn.tokens < 1:
                    conn.send({"t": "bye", "reason": "too many messages"})
                    conn.close(1008)
                    return
                conn.tokens -= 1
                try:
                    msg = json.loads(text)
                except ValueError:
                    continue
                if len(text) > MAX_STATE and not (isinstance(msg, dict) and msg.get("t") == "msg"):
                    conn.close(1009)
                    return
                if isinstance(msg, dict) and msg.get("t") == "msg":
                    hub.message(conn, msg)
                elif isinstance(msg, dict) and msg.get("t") == "ack":
                    hub.ack(conn, msg)
                elif isinstance(msg, dict) and msg.get("t") == "state":
                    hub.state(conn, msg)
                elif isinstance(msg, dict) and msg.get("t") == "sync":
                    hub.push_friends(conn.account)

        def do_GET(self):      # noqa: N802
            self._route("GET")

        def do_POST(self):     # noqa: N802
            self._route("POST")

        def do_PUT(self):      # noqa: N802
            self._route("PUT")

        def do_DELETE(self):   # noqa: N802
            self._route("DELETE")
    return Handler


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass                                      # a client that vanishes mid-request is normal, not news


def make_server(host="127.0.0.1", port=0, db=":memory:", ttl=TTL, now=time.time, **kw):
    """(server, hub). ``server.serve_forever()`` in a thread; ``server.server_address`` has the port."""
    hub = Hub(db, ttl, now, **kw)
    srv = QuietServer((host, port), make_handler(hub))
    srv.daemon_threads = True
    return srv, hub


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--db", default="social-test.sqlite")
    ap.add_argument("--admin-key", default="")
    a = ap.parse_args()
    srv, _ = make_server(a.host, a.port, a.db, admin_key=a.admin_key)
    print(f"EqUpdater social test backend on http://{a.host}:{srv.server_address[1]}  (db: {a.db})", flush=True)
    print("Development/testing only.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
