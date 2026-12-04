"""Messages between EqUpdater friends. Qt-free.

The service only carries a message: it holds one until the friend's launcher has taken it, then deletes it. The history
lives on this computer (``<app data>/v3/chats.json``, per account), with what has not been read and which friends are
muted. Everything is stored under the lower-case name.
"""

from __future__ import annotations

import datetime as _dt
import os
import threading
import time
import uuid

from ..i18n import N_, tr
from .store import JsonStore

MAX_LENGTH = 500              # characters in one message
KEEP = 500                    # messages kept per friend
BADGE_MAX = 99
MONTHS = (N_("January"), N_("February"), N_("March"), N_("April"), N_("May"), N_("June"), N_("July"),
          N_("August"), N_("September"), N_("October"), N_("November"), N_("December"))


def open_store(directory: str) -> JsonStore:
    return JsonStore(os.path.join(directory, "chats.json"), {"accounts": {}}, schema=1, delay=0.5)


def clean_text(text) -> str:
    """What is sent: no control characters but line breaks, no outer space, never longer than the limit."""
    out = "".join(c for c in str(text or "") if c == "\n" or c.isprintable())
    return out.strip()[:MAX_LENGTH]


def clock_text(ts: float, twelve_hour: bool) -> str:
    """The user's own local time: "14:05", or "2:05 PM"."""
    t = time.localtime(ts)
    if not twelve_hour:
        return "%02d:%02d" % (t.tm_hour, t.tm_min)
    return "%d:%02d %s" % (t.tm_hour % 12 or 12, t.tm_min, "AM" if t.tm_hour < 12 else "PM")


def day_text(ts: float, now: float | None = None) -> str:
    """The line that starts a day: "24 November", with the year only when it is not this one."""
    d = _dt.date.fromtimestamp(ts)
    text = f"{d.day} {tr(MONTHS[d.month - 1])}"
    return text if d.year == _dt.date.fromtimestamp(time.time() if now is None else now).year else f"{text} {d.year}"


class ChatService:
    """One account's conversations. ``who`` returns the signed-in name ("" for nobody: nothing is kept or shown)."""

    def __init__(self, store: JsonStore, who, provider=None, now=time.time):
        self.store, self.who, self.provider, self.now = store, who, provider, now
        self.on_change = lambda: None
        self.on_incoming = lambda name: None          # a new message that should be noticed
        self.viewing = lambda: ""                     # the lower-case name whose conversation is being looked at
        self._lock = threading.RLock()
        self._pending: dict = {}                      # cid -> friend key, awaiting the service's answer

    # -- storage ---------------------------------------------------------------------------------
    def _account(self) -> dict:
        me = (self.who() or "").casefold()
        if not me:
            return {}
        return (self.store.get("accounts") or {}).get(me) or {}

    def _edit(self, mutator) -> bool:
        me = (self.who() or "").casefold()
        if not me:
            return False

        def apply(accounts):
            mutator(accounts.setdefault(me, {"chats": {}, "unread": {}, "muted": []}))
        self.store.update("accounts", apply)
        return True

    @property
    def available(self) -> bool:
        """The service this launcher is connected to can carry messages."""
        return bool(getattr(self.provider, "chat_ready", False))

    def messages(self, name: str) -> list:
        return list((self._account().get("chats") or {}).get(name.casefold()) or [])

    def unread(self, name: str) -> int:
        return int((self._account().get("unread") or {}).get(name.casefold()) or 0)

    def muted(self, name: str) -> bool:
        return name.casefold() in (self._account().get("muted") or [])

    def set_muted(self, name: str, value: bool):
        key = name.casefold()

        def edit(a):
            muted = [m for m in a.get("muted") or [] if m != key]
            a["muted"] = muted + [key] if value else muted
        if self._edit(edit):
            self.on_change()

    def mark_read(self, name: str):
        if self.unread(name):
            self._edit(lambda a: a.setdefault("unread", {}).pop(name.casefold(), None))
            self.on_change()

    def _append(self, a: dict, key: str, entry: dict):
        chats = a.setdefault("chats", {})
        chats[key] = (chats.get(key) or [])[-(KEEP - 1):] + [entry]

    # -- sending ---------------------------------------------------------------------------------
    def send(self, name: str, text: str) -> str:
        """"" on success, else why not. The message shows at once and is marked until the service has it."""
        text = clean_text(text)
        if not text:
            return ""
        if not self.who():
            return tr("Sign in to send messages.")
        if not self.available:
            return tr("Not connected. The message was not sent.")
        cid = uuid.uuid4().hex[:16]
        key = name.casefold()
        entry = {"id": "c:" + cid, "mine": True, "text": text, "ts": self.now(), "state": "sending"}
        with self._lock:
            self._pending[cid] = key
            self._edit(lambda a: self._append(a, key, entry))
        if not self.provider.send_message(name, text, cid):
            self.failed(cid)
        else:
            self.on_change()
        return ""

    def _settle(self, cid: str, **change):
        with self._lock:
            key = self._pending.pop(cid, None)
            if key is None:
                return

            def edit(a):
                for m in (a.get("chats") or {}).get(key) or []:
                    if m.get("id") == "c:" + cid:
                        m.update(change)
            self._edit(edit)
        self.on_change()

    def sent(self, cid: str):
        self._settle(cid, state="sent")

    def failed(self, cid: str, why: str = ""):
        self._settle(cid, state="failed", why=str(why)[:200])

    def link_lost(self):
        """The connection dropped: whatever was not confirmed is shown as not sent."""
        for cid in list(self._pending):
            self.failed(cid)

    # -- receiving -------------------------------------------------------------------------------
    def receive(self, messages: list) -> list:
        """Store what the service delivered; return the ids to acknowledge (only once they are written down)."""
        ids, noticed, added = [], [], False
        for m in messages:
            try:
                mid, name = int(m["id"]), str(m["from"])
                text, ts = clean_text(m["body"]), float(m["ts"]) / 1000.0
            except (KeyError, TypeError, ValueError):
                continue
            key = name.casefold()
            with self._lock:
                if not self.who():
                    return []                                     # nobody to keep it for: leave it with the service
                ids.append(mid)
                if not text or any(x.get("id") == mid and not x.get("mine") for x in self.messages(name)):
                    continue                                      # seen before: delivered again after a lost ack
                seen = self.viewing() == key

                def edit(a, key=key, entry={"id": mid, "mine": False, "text": text, "ts": ts}, seen=seen):
                    self._append(a, key, entry)
                    if not seen:
                        unread = a.setdefault("unread", {})
                        unread[key] = int(unread.get(key) or 0) + 1
                self._edit(edit)
            added = True
            if not seen and not self.muted(name):
                noticed.append(name)
        if ids:
            self.store.flush()
        if added:
            self.on_change()
        if noticed:
            self.on_incoming(noticed[-1])                          # one sound for a batch, not one each
        return ids

    # -- the view --------------------------------------------------------------------------------
    def rows(self, name: str, twelve_hour: bool) -> list:
        """The conversation as shown: a day line before the first message of each local day."""
        out, day = [], None
        for m in self.messages(name):
            ts = float(m.get("ts") or 0)
            this = _dt.date.fromtimestamp(ts)
            if this != day:
                day = this
                out.append({"kind": "day", "text": day_text(ts, self.now())})
            out.append({"kind": "message", "mine": bool(m.get("mine")), "text": str(m.get("text") or ""),
                        "time": clock_text(ts, twelve_hour), "state": str(m.get("state") or ""),
                        "why": str(m.get("why") or "")})
        return out
