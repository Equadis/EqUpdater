"""Qt bridges for the optional account and the social sidebar.

``AccountBridge`` is the header chip (signed out / signed in, status, sign-out);
``SocialBridge`` is the friends sidebar's model, its settings and its polling
timer. Both are thin: the rules live in ``core/account.py``, ``core/friends.py``,
``core/presence.py`` and ``core/social_service.py``. Nothing here blocks the GUI
thread: sign-in, session restore and presence polls run through the task manager.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from ..core import account as A
from ..core import presence as P
from ..core.social_service import SocialService
from ..i18n import tr
from . import desktop
from .models import KeyedListModel

_ROLES = ["key", "kind", "group", "title", "count", "id", "name", "favourite", "state", "stale", "dot", "statusLine", "statusName", "status", "suffix", "realm", "direction", "avatarUrl", "unread", "muted", "collapsed", "renamed"]


def _open_url(url: str) -> bool:
    from ..core.news_service import safe_url
    if safe_url(url):
        desktop.open_url(QUrl(url))
        return True
    return False


class AccountBridge(QObject):
    changed = Signal()

    def __init__(self, service: A.AccountService, social: SocialService, tasks, dialog, dispatcher=None):
        super().__init__()
        self.service, self.social, self.tasks, self.dialog, self.dispatcher = service, social, tasks, dialog, dispatcher
        service.on_change = lambda: self._post(self.changed.emit)

    def _post(self, fn):
        if self.dispatcher is not None:
            self.dispatcher.post(fn)
        else:
            fn()

    # -- state -----------------------------------------------------------------------------------
    @Property(bool, notify=changed)
    def available(self):
        return self.service.provider.available

    @Property(str, notify=changed)
    def state(self):
        return self.service.state

    @Property(bool, notify=changed)
    def signedIn(self):
        return self.service.state == A.SIGNED_IN

    @Property(bool, notify=changed)
    def busy(self):
        return self.service.state == A.SIGNING_IN

    @Property(str, notify=changed)
    def username(self):
        return self.service.username

    @Property(str, notify=changed)
    def initial(self):
        return (self.service.username[:1] or "?").upper()

    @Property(str, notify=changed)
    def avatarUrl(self):
        """The avatar address, only if it is https on a host the sign-in service named."""
        url = self.service.avatar_url
        parts = QUrl(url)
        hosts = self.service.provider.avatar_hosts
        return url if url and parts.scheme() == "https" and parts.host() in hosts else ""

    @Property(str, notify=changed)
    def message(self):
        return self.service.message

    @Property(bool, notify=changed)
    def verified(self):
        return self.service.verified

    @Property(bool, notify=changed)
    def persists(self):
        return self.service.persists

    @Property(str, notify=changed)
    def unavailableReason(self):
        return self.service.provider.unavailable_reason

    @Property(str, notify=changed)
    def status(self):
        return self.social.status

    @Property(str, notify=changed)
    def statusDot(self):
        return {"online": P.COLOURS[P.LAUNCHER], "away": P.COLOURS[P.AWAY], "dnd": P.COLOURS[P.DND],
                "invisible": P.COLOURS[P.OFFLINE]}[self.social.status]

    @Property(str, notify=changed)
    def statusText(self):
        return {"online": tr("Online"), "away": tr("Away"), "dnd": tr("Do Not Disturb"),
                "invisible": tr("Invisible")}[self.social.status]

    @Property("QVariantList", constant=True)
    def statusChoices(self):
        """The four choices of the presence menu, with their dot colours."""
        return [{"id": "online", "label": tr("Online"), "dot": P.COLOURS[P.LAUNCHER]},
                {"id": "away", "label": tr("Away"), "dot": P.COLOURS[P.AWAY]},
                {"id": "dnd", "label": tr("Do Not Disturb"), "dot": P.COLOURS[P.DND]},
                {"id": "invisible", "label": tr("Invisible"), "dot": P.COLOURS[P.OFFLINE]}]

    # -- actions ----------------------------------------------------------------------------------
    @Slot()
    def signIn(self):
        if self.usernameLogin:
            self.openLogin()
            return
        if not self.service.provider.available:
            self.dialog.ask("info", tr("Sign in to OctoWoW"), self.service.provider.unavailable_reason)
            return

        def open_browser(url):
            self._post(lambda: _open_url(url) or None)
        self.tasks.submit("account:signin", lambda: self.service.sign_in(open_browser),
                          on_done=lambda ok: self._signed_in(ok), on_error=lambda e: self.changed.emit())

    def _publish_later(self):
        self.tasks.submit("social:publish", self.social.publish, on_done=lambda _r: None, on_error=lambda e: None)

    def _signed_in(self, ok):
        self.changed.emit()
        if ok:
            self._publish_later()

    @Property(bool, constant=True)
    def usernameLogin(self):
        """The temporary test login: a username instead of a browser sign-in."""
        return bool(getattr(self.service.provider, "username_login", False))

    @Property(bool, notify=changed)
    def loginOpen(self):
        return self._login_open

    _login_open = False

    @Slot()
    def openLogin(self):
        self._login_open = True
        self.changed.emit()

    @Slot()
    def closeLogin(self):
        self._login_open = False
        self.changed.emit()

    @Slot(str)
    def signInAs(self, username):
        """Test login. The answer (a refusal, say a taken name) arrives as ``message``; the dialog stays open then."""
        self.service.provider.username = (username or "").strip()

        def done(ok):
            self.changed.emit()
            if ok:
                self._login_open = False
                self.changed.emit()
                self._publish_later()
        if self.service.state == A.SIGNED_IN:                      # switching accounts: end this session first
            def work():
                self.service.sign_out()
                self.social.presence.cache.clear()
                return self.service.sign_in(lambda url: None)
        else:
            def work():
                return self.service.sign_in(lambda url: None)
        self.tasks.submit("account:signin", work, on_done=done, on_error=lambda e: self.changed.emit())

    @Slot()
    def cancelSignIn(self):
        self.service.cancel_sign_in()

    @Slot()
    def signOut(self):
        def done(_r):
            self.social.presence.cache.clear()              # what was known about friends belonged to that session
            self.social.presence.failures, self.social.presence.error = 0, ""
            self.social.on_change()
            self.changed.emit()
        self.tasks.submit("account:signout", self.service.sign_out, on_done=done,
                          on_error=lambda e: self.changed.emit())

    @Slot()
    def createAccount(self):
        from ..core import octobot_account
        base = octobot_account.accounts_url()
        _open_url(octobot_account.account_page(base, register=True) if base else A.SIGN_UP_URL)

    @Slot()
    def viewProfile(self):
        url = self.service.profile_url
        _open_url(url or "https://octowow.st/")

    @Slot(str)
    def setStatus(self, status):
        self.social.set_status(status)
        self.changed.emit()
        self.tasks.submit("social:publish", self.social.publish, on_done=lambda _r: None, on_error=lambda e: None)

    dev_login = ""                  # development only (EQU3_DEV_LOGIN): sign in under this name if no session came back

    def restore(self):
        """At start, off the GUI thread."""
        def done(_r):
            self.changed.emit()
            if self.dev_login and self.usernameLogin and self.service.state != A.SIGNED_IN:
                self.signInAs(self.dev_login)
        if self.service.provider.available:
            self.tasks.submit("account:restore", self.service.restore, on_done=done,
                              on_error=lambda e: self.changed.emit())


class ChatBridge(QObject):
    """The chat window: which conversation is open, its lines, sending, muting, the time format and the sound.
    The rules are in ``core/chat.py``."""
    changed = Signal()
    rowsChanged = Signal()
    formatChanged = Signal()
    refreshRequested = Signal()          # emitted from any thread; handled on the GUI thread

    def __init__(self, chat, social: SocialService, settings, social_bridge, play=lambda: None):
        super().__init__()
        self.chat, self.social, self.settings, self.social_bridge, self.play = chat, social, settings, social_bridge, play
        self._peer = ""                                  # the friend id whose conversation is open
        self._name = ""
        self._rows: list = []
        self._error = ""
        self.minimized = False
        self.refreshRequested.connect(self._refresh)
        chat.on_change = self.refreshRequested.emit
        chat.on_incoming = self._incoming
        chat.viewing = lambda: "" if self.minimized else self._name.casefold()
        social_bridge.changed.connect(self._friends_changed)

    def _incoming(self, _name):
        if self.social.status != "dnd":                  # Do Not Disturb is quiet
            self.play()

    @Slot()
    def _refresh(self):
        rows = self.chat.rows(self._name, self.twelveHour) if self._name else []
        if rows != self._rows:
            self._rows = rows
            self.rowsChanged.emit()
        self.changed.emit()
        self.social_bridge.refreshRequested.emit()       # the unread marks

    @Slot()
    def _friends_changed(self):
        """The friend list or someone's status changed: the header follows; a friend who is gone closes the window."""
        if self._peer:
            if self.social._signed_out_held() or self.social.book.get(self._peer) is None:
                self.close()
            else:
                self.changed.emit()

    def _row(self) -> dict:
        f = self.social.book.get(self._peer) if self._peer else None
        return self.social._row(f) if f else {}

    @Property(bool, notify=changed)
    def open(self):
        return bool(self._peer)

    @Property(str, notify=changed)
    def name(self):
        return self._name

    @Property(str, notify=changed)
    def shownName(self):
        """The player's nickname for them when there is one, as the friends list shows it."""
        return self._row().get("name", self._name)

    @Property(bool, notify=changed)
    def renamed(self):
        return bool(self._row().get("renamed"))

    @Property(str, notify=changed)
    def statusLine(self):
        return self._row().get("statusLine", "")

    @Property(str, notify=changed)
    def dot(self):
        return self._row().get("dot", "#7d8590")

    @Property(bool, notify=changed)
    def offline(self):
        return self._row().get("state") == P.OFFLINE

    @Property(bool, notify=changed)
    def available(self):
        return self.chat.available

    @Property(bool, notify=changed)
    def muted(self):
        return bool(self._name) and self.chat.muted(self._name)

    @Property(str, notify=changed)
    def error(self):
        return self._error

    @Property("QVariantList", notify=rowsChanged)
    def rows(self):
        return self._rows

    @Property(bool, notify=formatChanged)
    def twelveHour(self):
        return self.settings.get("time_format") == "12"

    @Slot(str)
    def setTimeFormat(self, value):
        if value in ("12", "24") and value != self.settings.get("time_format"):
            self.settings.set("time_format", value)
            self.formatChanged.emit()
            self._refresh()

    @Slot(str)
    def openChat(self, friend_id):
        f = self.social.book.get(friend_id)
        if f is None:
            return
        self._peer, self._name, self._error = friend_id, f.label, ""
        self.chat.mark_read(f.label)
        self._refresh()

    @Slot()
    def close(self):
        if self._peer:
            self._peer, self._name, self._error = "", "", ""
            self._refresh()

    @Slot(str, result=bool)
    def send(self, text):
        """True when the line can be cleared."""
        if not self._name or not (text or "").strip():
            return False
        self._error = self.chat.send(self._name, text)
        self._refresh()
        return not self._error

    @Slot(str)
    def toggleMute(self, friend_id):
        f = self.social.book.get(friend_id or self._peer)
        if f:
            self.chat.set_muted(f.label, not self.chat.muted(f.label))

    def window_state(self, minimized: bool, active: bool):
        self.minimized = minimized
        if not minimized and self._name:
            self.chat.mark_read(self._name)


class SocialBridge(QObject):
    changed = Signal()
    idleChanged = Signal()               # the 15-minute rule changed what is shown
    settingsChanged = Signal()
    refreshRequested = Signal()          # emitted from any thread; handled on the GUI thread
    addFinished = Signal(str)            # "" or the reason a friend was not added
    renameChanged = Signal()

    def __init__(self, service: SocialService, tasks, realm_fetch=None):
        super().__init__()
        self.service, self.tasks = service, tasks
        self.lm = KeyedListModel(_ROLES)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)
        self._idle = QTimer(self)              # the 15-minute Away rule: checked every few seconds, not per event
        self._idle.setInterval(10_000)
        self._idle.timeout.connect(self._check_idle)
        self._busy = False
        self._started = False
        self.refreshRequested.connect(self._refresh)
        service.on_change = self.refreshRequested.emit
        service.presence.on_change = self.refreshRequested.emit
        service.book.on_change = self.refreshRequested.emit
        service.presence.before_poll = service.refresh_activity
        if service.realms:
            service.realms.on_change = lambda: self.settingsChanged.emit()
        self._refresh()

    # -- model ---------------------------------------------------------------------------------------
    @Slot()
    def _refresh(self):
        """A social failure must never reach the launcher: keep what is shown and carry on."""
        try:
            full = [{**{k: None for k in _ROLES}, **row} for row in self.service.rows()]
            self.lm.set_items(full)
        except Exception as e:                                          # noqa: BLE001
            from ..core.logsink import log
            log(f"Friends list could not be refreshed: {e}", "dim")
        self.changed.emit()

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    # -- state for the view -------------------------------------------------------------------------------
    @Property(str, notify=changed)
    def onlineText(self):
        n = self.service.online_count()
        return tr("{n} online", n=n)

    @Property(int, notify=changed)
    def friendCount(self):
        return self.service.friend_count()

    @Property(str, notify=changed)
    def sourceNote(self):
        """Why statuses are unavailable, or how fresh they are."""
        return self.service.presence.status_text()

    @Property(bool, notify=changed)
    def presenceAvailable(self):
        return self.service.presence.provider.available

    # -- actions --------------------------------------------------------------------------------------------
    _add_open = False

    @Property(bool, constant=True)
    def addNeedsAccount(self):
        """The service keeps the friends list, so adding one takes a signed-in account."""
        return bool(self.service._held())

    @Property(bool, notify=settingsChanged)
    def addOpen(self):
        return self._add_open

    @Slot()
    def openAdd(self):
        self._add_open = True
        self.settingsChanged.emit()

    @Slot()
    def closeAdd(self):
        self._add_open = False
        self.settingsChanged.emit()

    @Slot(str)
    def setSearch(self, text):
        self.service.search = text or ""
        self._refresh()

    # -- the rename window -------------------------------------------------
    @Property(bool, notify=renameChanged)
    def renameOpen(self):
        return self.service.book.get(getattr(self, "_renaming", "")) is not None

    @Property(str, notify=renameChanged)
    def renameDefault(self):
        f = self.service.book.get(getattr(self, "_renaming", ""))
        return f.label if f else ""

    @Property(str, notify=renameChanged)
    def renameCurrent(self):
        f = self.service.book.get(getattr(self, "_renaming", ""))
        return f.nickname if f else ""

    @Slot(str)
    def openRename(self, friend_id):
        self._renaming = friend_id
        self.renameChanged.emit()

    @Slot()
    def closeRename(self):
        self._renaming = ""
        self.renameChanged.emit()

    @Slot(str)
    def applyRename(self, text):
        self.service.book.set_nickname(getattr(self, "_renaming", ""), text)
        self.closeRename()
        self._refresh()

    @Slot(str)
    def toggleGroup(self, group):
        self.service.toggle_group(group)
        self._refresh()

    @Slot(str, result=str)
    def addFriend(self, username):
        """Blocking when the service keeps the list: the interface uses addFriendAsync."""
        err = self.service.add_friend(username)
        if not err:
            self._schedule(0.4)
        return err

    @Slot(str)
    def addFriendAsync(self, username):
        def done(err):
            self.addFinished.emit(err)
            if not err:
                self._schedule(0.2)
        self.tasks.submit("social:add", lambda: self.service.add_friend(username), on_done=done,
                          on_error=lambda e: self.addFinished.emit(tr("The account service could not be reached.")))

    def _edit(self, key, fn):
        """Remove / favourite: instant for a local list, a worker when the service holds the list."""
        if not self.service._held():
            fn()
            return
        self.tasks.submit(key, fn, on_done=lambda err: (self._refresh(), self._schedule(0.2)),
                          on_error=lambda e: None)

    @Slot(str)
    def removeFriend(self, friend_id):
        self._edit("social:remove", lambda: self.service.remove_friend(friend_id))

    @Slot(str)
    def toggleFavourite(self, friend_id):
        self._edit("social:favourite", lambda: self.service.toggle_favourite(friend_id))

    @Slot(str)
    def acceptRequest(self, name):
        self._edit("social:request", lambda: self.service.answer_request(name, True))

    @Slot(str)
    def declineRequest(self, name):
        self._edit("social:request", lambda: self.service.answer_request(name, False))

    @Slot(str)
    def withdrawRequest(self, name):
        self._edit("social:request", lambda: self.service.withdraw_request(name))

    @Property(bool, notify=changed)
    def needsVerification(self):
        return self.service.needs_verification

    @Property(int, notify=changed)
    def requestCount(self):
        return self.service.request_count()

    @Property(int, notify=changed)
    def attentionCount(self):
        return self.service.attention_count()

    @Slot(str, result=str)
    def copyText(self, friend_id):
        f = self.service.book.get(friend_id)
        return f.label if f else ""

    # -- polling -------------------------------------------------------------------------------------------------
    def start(self):
        if self._started:
            return
        self._started = True
        self.service.sync_link()
        self._idle.start()
        self.service.note_activity()
        if self.service.realms and self.service.realms.due():
            self.tasks.submit("realms:refresh", self.service.realms.refresh, on_done=lambda _r: self.settingsChanged.emit(),
                              on_error=lambda e: None)
        self._schedule()

    def _schedule(self, delay=None):
        if not self._started:
            return
        if delay is None:
            delay = self.service.presence.delay()
        if delay is None:
            self._timer.stop()
            return
        self._timer.start(int(delay * 1000))

    @Slot()
    def _tick(self):
        if self._busy or not self._started:
            return
        self._busy = True

        def done(_changed):
            self._busy = False
            self._refresh()
            self._schedule()
        self.tasks.submit("presence:poll", self.service.presence.poll, on_done=done, on_error=lambda e: done(False))

    @Slot()
    def kick(self):
        """Something changed that decides whether presence flows (sign-in, sign-out): look again."""
        self.service.sync_link()
        if self._started and not self._busy:
            self._schedule(0.3 if self.service.presence.delay() is not None else None)

    def window_state(self, minimized: bool, active: bool):
        pres = self.service.presence
        was = pres.minimized
        pres.minimized = minimized
        if not self._started:
            return
        if active and self.service.needs_verification:
            pres.provider.retry_verification()
        if minimized:
            self._timer.stop()
        elif was:
            self._schedule(0.5)

    # -- the 15-minute Away rule -----------------------------------------------------------------------------
    _INPUT = None

    def eventFilter(self, obj, event):
        """Any key, click, wheel or mouse movement is activity. Only a timestamp is stored."""
        if self._INPUT is None:
            from PySide6.QtCore import QEvent
            SocialBridge._INPUT = {QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress,
                                   QEvent.Type.Wheel, QEvent.Type.TouchBegin}
        if event.type() in self._INPUT:
            self.service.note_activity()
        return False

    @Slot()
    def _check_idle(self):
        try:
            if self.service.check_idle():
                self.changed.emit()
                self.idleChanged.emit()
                self.tasks.submit("social:publish", self.service.publish, on_done=lambda _r: None, on_error=lambda e: None)
        except Exception:                                              # noqa: BLE001 - never reaches the launcher
            pass
