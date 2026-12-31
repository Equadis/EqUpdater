"""The Python <-> QML boundary.

QML sees exactly these objects (context properties) and nothing else:

    app       shell state: tab, status line, version, what may animate
    skin      the resolved theme (read-only data)
    settings  skin choice and animation options
    news      two sections, each a list model plus a few actions
    launch    what PLAY starts, and PLAY

Each is a thin QObject over a Qt-free core service. They hold no business
rules: they translate signals/slots to service calls, and service events to
Qt model notifications. All run on the GUI thread; core results arrive there
through ``Dispatcher`` (queued signal), so no locking is needed anywhere.
"""

from __future__ import annotations

import os
import time

from PySide6.QtCore import (QAbstractListModel, QByteArray, QModelIndex, QObject,
                            QTimer, QUrl, Property, Qt, Signal, Slot)
from PySide6.QtGui import QFontDatabase

from .. import branding
from . import desktop
from ..core import settings as core_settings
from ..core import skin as core_skin
from ..core import loadingscreens
from ..core.launch import LaunchService
from ..core.news_service import NewsService, safe_url, SECTIONS
from ..core.server import age_text
from ..core.tasks import TaskManager
from ..core.tweaks_service import TweaksService
from ..i18n import tr

from ..version3 import APP_VERSION_V3          # noqa: E402  (one place for the version)


class Dispatcher(QObject):
    """Run a callable on the GUI thread, from any thread."""
    _call = Signal(object)

    def __init__(self):
        super().__init__()
        self._call.connect(self._run, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _run(self, fn):
        fn()

    def post(self, fn):
        self._call.emit(fn)


# ── news ─────────────────────────────────────────────────────────────────────

_ROLES = ["id", "title", "author", "dateText", "url", "isNew", "expanded", "full",
          "hasBody", "loadingBody", "bodyHtml", "error", "clamp"]


class NewsListModel(QAbstractListModel):
    """Rows are post ids; row data is read from the service and cached per id
    until the service says that entry changed. Insertions are reported as
    insertions (a new post at the top, 'Show more' at the bottom) so the view
    keeps its scroll position and no delegate is rebuilt unnecessarily."""

    def __init__(self, service: NewsService, key: str):
        super().__init__()
        self.service, self.key = service, key
        self._ids: list = []
        self._cache: dict = {}
        self.data_calls = 0

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + 1 + i: QByteArray(n.encode())
                for i, n in enumerate(_ROLES)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._ids)

    def data(self, index, role):
        if not index.isValid() or index.row() >= len(self._ids):
            return None
        self.data_calls += 1
        iid = self._ids[index.row()]
        e = self._cache.get(iid)
        if e is None:
            e = self._cache[iid] = self.service.entry(self.key, iid)
        return e.get(_ROLES[role - Qt.ItemDataRole.UserRole - 1])

    # -- driven by the service listener ---------------------------------
    def sync_list(self):
        new = self.service.visible_ids(self.key)
        old = self._ids
        if new == old:
            return
        # old is a contiguous run of new -> pure insertions around it
        k = next((i for i in range(len(new) - len(old) + 1)
                  if new[i:i + len(old)] == old), None) if old else 0
        if k is None:
            self.beginResetModel()
            self._ids, self._cache = list(new), {}
            self.endResetModel()
            return
        if k > 0:
            self.beginInsertRows(QModelIndex(), 0, k - 1)
            self._ids = new[:k] + self._ids
            self.endInsertRows()
        tail = new[k + len(old):]
        if tail:
            at = len(self._ids)
            self.beginInsertRows(QModelIndex(), at, at + len(tail) - 1)
            self._ids = self._ids + tail
            self.endInsertRows()

    def entries_changed(self, ids):
        for iid in ids:
            self._cache.pop(iid, None)
            if iid in self._ids:
                row = self._ids.index(iid)
                ix = self.index(row)
                self.dataChanged.emit(ix, ix)


class NewsSectionBridge(QObject):
    stateChanged = Signal()

    def __init__(self, service: NewsService, key: str):
        super().__init__()
        self.service, self.key = service, key
        self.lm = NewsListModel(service, key)

    # properties -------------------------------------------------------
    @Property(str, constant=True)
    def id(self):
        return self.key

    @Property(str, constant=True)
    def title(self):
        return SECTIONS[self.key]["title"]

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property(bool, notify=stateChanged)
    def loading(self):
        return self.service.sections[self.key].loading

    @Property(str, notify=stateChanged)
    def error(self):
        return self.service.sections[self.key].error

    @Property(str, notify=stateChanged)
    def note(self):
        return self.service.sections[self.key].note

    @Property(bool, notify=stateChanged)
    def hasMore(self):
        return self.service.has_more(self.key)

    # actions ----------------------------------------------------------
    @Slot()
    def refresh(self):
        self.service.refresh(self.key)

    @Slot()
    def loadMore(self):
        self.service.load_more(self.key)

    @Slot(str)
    def toggle(self, iid):
        self.service.toggle(self.key, iid)

    @Slot(str)
    def toggleFull(self, iid):
        self.service.toggle_full(self.key, iid)

    @Slot(str)
    def openUrl(self, url):
        if safe_url(url):
            desktop.open_url(QUrl(url))



class NewsBridge(QObject):
    """Also the listener the NewsService reports to."""

    def __init__(self, store, tasks, fetcher, settings_store, now=time.time):
        super().__init__()
        self.service = NewsService(store, tasks, fetcher, self, now=now,
                                   seen_store=settings_store)
        self._sections = {k: NewsSectionBridge(self.service, k) for k in SECTIONS}
        for sec in self._sections.values():
            sec.lm.sync_list()

    @Property(QObject, constant=True)
    def announcements(self):
        return self._sections["announcements"]

    @Property(QObject, constant=True)
    def changelog(self):
        return self._sections["changelog"]

    def start(self):
        self.service.start()

    # -- NewsService listener ------------------------------------------
    def list_changed(self, key, first):
        self._sections[key].lm.sync_list()

    def entries_changed(self, key, ids):
        self._sections[key].lm.entries_changed(ids)

    def state_changed(self, key):
        sec = self._sections[key]
        sec.lm.sync_list()          # a page may have been shown/loaded
        sec.stateChanged.emit()


# ── launch ───────────────────────────────────────────────────────────────────

class LaunchBridge(QObject):
    changed = Signal()

    def __init__(self, service: LaunchService, tasks: TaskManager, app_bridge, host=None):
        super().__init__()
        self.service, self.tasks, self.app, self.host = service, tasks, app_bridge, host
        self._options, self._target = [], None
        self._mode, self._label = "play", ""
        self.before_play = None                  # the client update check (never waited for)

    @Property(str, notify=changed)
    def playText(self):
        return self._label or tr("PLAY")

    def setMode(self, mode: str, label: str = ""):
        """The host says what PLAY is right now: play | busy | update."""
        self._mode, self._label = mode, label
        self.changed.emit()

    @Property(bool, notify=changed)
    def canPlay(self):
        return self._target is not None and self._mode == "play"

    @Property(str, notify=changed)
    def heading(self):
        return (tr("Default – {file}", file=self._target) if self._target
                else tr("No launch files found"))

    @Property("QVariantList", notify=changed)
    def entries(self):
        return [{"label": n, "checked": n == self._target} for n in self._options]

    @Slot()
    def refresh(self):
        """Detect launch files (worker), then settle PLAY and the status line."""
        self._detect(settle=True)

    def reload_options(self):
        """The host redrew PLAY's menu: re-read the files only. (Settling again
        from here would make the host redraw the menu again, forever.)"""
        self._detect(settle=False)

    def _detect(self, settle: bool):
        """Detection runs on a worker: a slow disk never blocks the window."""
        def work():
            opts = self.service.options()
            return opts, self.service.target(opts)

        def done(res):
            self._options, self._target = res
            self.changed.emit()
            if settle and self.host is not None:
                self.host._refresh_ready_state()
        self.tasks.submit("launch:options", work, on_done=done)

    @Slot(str)
    def chooseDefault(self, name):
        if self.service.choose_default(name):
            self._target = self.service.target(self._options)
            self.changed.emit()

    @Slot()
    def play(self):
        """PLAY through the real pipeline (the lifted 2.x `_launch_game`): the
        dlls.txt check, Auto Loot, the launch record, preflight, the start and
        its watch. It runs on a worker; every question it asks is posted to
        the GUI thread and the worker waits for the answer."""
        if self._mode != "play" or self._target is None:
            return
        if self.before_play:
            self.before_play()
        if self.host is None:                         # service-only mode (tests)
            self.app.setStatus(tr("Launching…"), False)

            def done(res):
                self.app.setStatus(tr(res.message) if not res.ok else res.message,
                                   not res.ok)
            self.tasks.submit("launch:start", self.service.launch, on_done=done)
            return
        self.tasks.submit("launch:start", self.host._launch_game,
                          on_error=lambda e: self.app.setStatus(str(e), True))


# ── tweaks ───────────────────────────────────────────────────────────────────

_TW_ROLES = ["id", "label", "kind", "tip", "value", "min", "max", "step",
             "default", "changed", "choices", "first", "last"]


class TweaksModel(QAbstractListModel):
    def __init__(self, service: TweaksService):
        super().__init__()
        self.service, self._rows = service, service.rows()

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + 1 + i: QByteArray(n.encode())
                for i, n in enumerate(_TW_ROLES)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index, role):
        if not index.isValid():
            return None
        i, name = index.row(), _TW_ROLES[role - Qt.ItemDataRole.UserRole - 1]
        if name in ("first", "last"):                       # of its group: the page draws each group as one card
            j = i - 1 if name == "first" else i + 1
            return not 0 <= j < len(self._rows) or self._rows[j]["kind"] == "section"
        return self._rows[i].get(name)

    def reload(self):
        new = self.service.rows()
        if [r["id"] for r in new] != [r["id"] for r in self._rows]:
            self.beginResetModel()
            self._rows = new
            self.endResetModel()
            return
        for i, (old, cur) in enumerate(zip(self._rows, new)):
            if old != cur:
                self._rows[i] = cur
                ix = self.index(i)
                self.dataChanged.emit(ix, ix)


class TweaksBridge(QObject):
    changed = Signal()

    def __init__(self, service: TweaksService, app_bridge):
        super().__init__()
        self.service, self.app = service, app_bridge
        self.lm = TweaksModel(service)
        self._opened = False
        self.on_applied = lambda: None      # e.g. offer the language restart

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property(bool, notify=changed)
    def dirty(self):
        return self.service.dirty()

    @Property(bool, notify=changed)
    def busy(self):
        return self.service.busy

    @Property(bool, notify=changed)
    def hasGame(self):
        return self.service.has_game()

    @Property(str, notify=changed)
    def message(self):
        return tr(self.service.message) if self.service.message else ""

    @Property(str, notify=changed)
    def missingText(self):
        return tr(self.service.missing_text)

    @Property(bool, notify=changed)
    def messageIsError(self):
        return self.service.message_error

    @Property(int, notify=changed)
    def fovHint(self):
        return self.service.fov_hint()

    # -- Language (shown in Settings; the stored value is still the game-language tweak) -------------
    #: how each game language is shown in Settings: (name in its own language, flag file in qml/flags)
    LANGUAGES = {"enUS": ("English", "gb"), "deDE": ("Deutsch", "de"), "ruRU": ("Русский", "ru"),
                 "zhCN": ("简体中文", "cn"), "esES": ("Español", "es"),
                 "ptBR": ("Português (Brasil)", "br")}

    @Property("QVariantList", notify=changed)
    def languageChoices(self):
        from ..core import shared_prefs
        from ..core.tweaks import LOCALES
        current = shared_prefs.locale(self.service.settings)
        return [{"code": c, "id": c, "label": self.LANGUAGES.get(c, (label, ""))[0],
                 "flag": self.LANGUAGES.get(c, (label, ""))[1], "current": c == current}
                for c, (_i, label) in LOCALES.items()]

    def change(self, changes, done) -> bool:
        """Apply ``changes`` over the stored tweaks (a cloud restore); ``done(why not, or "")`` runs before any restart is offered."""
        def finished():
            done(self.message if self.service.message_error else "")
            self._applied()
        started = self.service.change(changes, "restore", finished)
        self._sync()
        return started

    @Slot(str)
    def setLanguage(self, code):
        if self.service.set_language(code, self._applied):
            if self.service.busy:
                self.app.setStatus(tr("Applying tweaks…"), False)
            self._sync()

    def _sync(self):
        self.lm.reload()
        self.changed.emit()

    def _applied(self):
        """An Apply/Reset finished: show it, and only now - with WoW.exe
        written - offer the restart a new Language needs."""
        self._sync()
        if not self.service.busy:
            self.app.clearStatus(tr("Applying tweaks…"))
            self.on_applied()

    @Slot()
    def open(self):
        """First visit: read stored values on a worker."""
        if not self._opened:
            self._opened = True
            self.service.refresh(self._sync)

    @Slot(str, "QVariant", result="QVariant")
    def setValue(self, tid, raw):
        v = self.service.set_value(tid, raw)
        self._sync()
        return v

    @Slot()
    def apply(self):
        if self.service.apply(self._applied):
            self.app.setStatus(tr("Applying tweaks…"), False)
            self._sync()

    @Slot()
    def resetToDefaults(self):
        if self.service.reset(self._applied):
            self.app.setStatus(tr("Applying tweaks…"), False)
            self._sync()


# ── custom splash art ────────────────────────────────────────────────────────

class SplashBridge(QObject):
    """Tweaks > Graphics > Use Custom Load Screen Art (core/loadingscreens.py). Takes effect at once, no Apply."""
    changed = Signal()

    def __init__(self, settings, tasks, game_running=lambda folder: False, fetch=None):
        super().__init__()
        self.s, self.tasks, self.running = settings, tasks, game_running
        self.fetch = fetch
        self._busy, self._message = False, ""
        self._retry_due = False

    retry_ms = 30_000

    def _retry(self):
        self._retry_due = False
        self.sync()

    @Property(bool, notify=changed)
    def on(self):
        return bool(self.s.get("custom_splash"))

    @Property(bool, notify=changed)
    def busy(self):
        return self._busy

    @Property(str, notify=changed)
    def message(self):
        return self._message

    @Slot(bool)
    def setOn(self, on):
        if not self._busy:
            self.s.set("custom_splash", bool(on))
            self.sync()

    @Slot()
    def sync(self):
        """Make the game folder match the choice; with it on, pick up a new season. Also run at start and before PLAY."""
        game, on = (self.s.get("game_dir") or "").strip(), self.on
        if self._busy or not game or not os.path.isdir(game):
            self.changed.emit()
            return
        self._busy, self._message = True, ""
        self.changed.emit()

        waiting = []

        def work():
            from ..core.logsink import log
            have = loadingscreens.installed(game)
            if on and have and self.running(game):                # never replace an archive the game holds open
                waiting.append(True)
            elif on:
                try:
                    loadingscreens.update(game, **({"fetch": self.fetch} if self.fetch else {}))
                except Exception as e:
                    if not have:
                        raise                                     # offline with art already there is fine
                    log(f"Custom splash art not updated: {e!r}")
            loadingscreens.apply(game, on)

        def done(_result):
            self._busy = False
            if waiting and not self._retry_due:                   # a new season waits for the game to close
                self._retry_due = True
                QTimer.singleShot(self.retry_ms, self._retry)
            self.changed.emit()

        def failed(exc):
            from ..core.logsink import log
            log(f"Custom splash art: {exc!r}")
            self._busy, self._message = False, (tr("There is no splash art at the moment.") if isinstance(exc, loadingscreens.NoArt)
                                               else tr("Could not set up the splash art. Check your connection and try again."))
            self.changed.emit()

        self.tasks.submit(loadingscreens.TASK, work, on_done=done, on_error=failed)


# ── skins ────────────────────────────────────────────────────────────────────

class SkinBridge(QObject):
    themeChanged = Signal()

    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self._fonts = set()
        self._register_fonts()

    font_override = staticmethod(lambda: "")     # replaced by main (settings-backed)

    @Property("QVariantMap", notify=themeChanged)
    def theme(self):
        from ..core.settings_service import apply_font_override
        return apply_font_override(self.manager.current.theme, self.font_override())

    @Property(str, notify=themeChanged)
    def id(self):
        return self.manager.current.id

    @Property(str, notify=themeChanged)
    def nativeFont(self):
        """The current skin's own body face, whatever font override is active: the preview of
        'Skin default' in Settings."""
        fonts = (self.manager.current.theme or {}).get("fonts") or {}
        return str((fonts.get("body") or next(iter(fonts.values()), {}) or {}).get("family") or "")

    def refresh(self):
        self._register_fonts()
        self.themeChanged.emit()

    def _register_fonts(self):
        for path in self.manager.current.fonts:
            if path not in self._fonts:
                QFontDatabase.addApplicationFont(path)
                self._fonts.add(path)


class SkinManager:
    """Finds skins (official folder + the player's folder), keeps the current
    one, and falls back: chosen skin -> bubbles -> built-in flat theme."""

    DEFAULT = "bubbles"
    #: The official skins, in the order the selector shows them. Others follow by name.
    ORDER = ("bubbles", "classic-2004", "battle-net", "turtle-wow", "minimal-dark", "minimal-light")
    #: Skins that were removed -> the skin their players move to (the stored id is rewritten).
    RENAMED = {"minimal": "minimal-dark"}

    def __init__(self, official_dir: str, user_dir: str, settings):
        self.official_dir, self.user_dir, self.settings = official_dir, user_dir, settings
        self.skins: dict = {}
        self.scan()

    def scan(self):
        official = core_skin.discover(self.official_dir)
        for s in official.values():
            s.official = True
        found = dict(official)
        for sid, s in core_skin.discover(self.user_dir).items():
            if sid in official:
                s.problems.append(f"id '{sid}' is an official skin's; this copy "
                                  f"is ignored (change 'id' in manifest.json)")
                continue
            found[sid] = s
        self.skins = found
        wanted = self.settings.get("skin")
        if wanted in self.RENAMED and wanted not in self.skins:
            wanted = self.RENAMED[wanted]
            self.settings.set("skin", wanted)
        self.current = self.skins.get(wanted) or self.skins.get(self.DEFAULT) \
            or core_skin.builtin_skin()

    def select(self, sid: str) -> bool:
        if sid not in self.skins:
            return False
        self.settings.set("skin", sid)
        self.current = self.skins[sid]
        return True

    def restore_default(self):
        self.settings.set("skin", self.DEFAULT)
        self.scan()


class SettingsBridge(QObject):
    skinsChanged = Signal()          # the LIST of skins changed (a rescan found a difference)
    currentChanged = Signal()        # the chosen skin changed: the list itself is untouched
    optionsChanged = Signal()

    def __init__(self, settings, manager: SkinManager, skin_bridge: SkinBridge,
                 app_bridge):
        super().__init__()
        self.s, self.manager, self.skin_bridge, self.app = settings, manager, skin_bridge, app_bridge

    @Property("QVariantList", notify=skinsChanged)
    def skins(self):
        order = SkinManager.ORDER
        def rank(kv):
            k, v = kv
            return (0, order.index(k), "") if k in order else (1 if v.official else 2, 0, v.name.lower())
        return [{"id": k, "name": v.name, "author": "" if v.official else v.author,
                 "problems": list(v.problems), "official": v.official}
                for k, v in sorted(self.manager.skins.items(), key=rank)]

    @Property(str, notify=currentChanged)
    def currentSkin(self):
        return self.manager.current.id

    @Property("QStringList", notify=currentChanged)
    def skinProblems(self):
        return list(self.manager.current.problems)

    @Property(bool, notify=optionsChanged)
    def animatedBackground(self):
        return bool(self.s.get("animated_background"))

    @animatedBackground.setter
    def animatedBackground(self, v):
        self.s.set("animated_background", bool(v))
        self.optionsChanged.emit()
        self.app.animationChanged.emit()

    @Property(bool, notify=optionsChanged)
    def pauseWhenUnfocused(self):
        return bool(self.s.get("pause_when_unfocused"))

    @pauseWhenUnfocused.setter
    def pauseWhenUnfocused(self, v):
        self.s.set("pause_when_unfocused", bool(v))
        self.optionsChanged.emit()
        self.app.animationChanged.emit()

    @Property(bool, notify=optionsChanged)
    def friendsHidden(self):
        return bool(self.s.get("friends_hidden"))

    @friendsHidden.setter
    def friendsHidden(self, v):
        self.s.set("friends_hidden", bool(v))
        self.optionsChanged.emit()

    @Slot(str)
    def setSkin(self, sid):
        t0 = time.perf_counter()
        if self.manager.select(sid):
            self.skin_bridge.refresh()
            self.currentChanged.emit()
            self.app.lastSkinSwitchMs = (time.perf_counter() - t0) * 1000

    def _listing(self) -> list:
        return [(d["id"], d["name"], d["author"], tuple(d["problems"])) for d in self.skins]

    def _rescan(self):
        """Rescan, and tell the view about the *list* only if it differs. Replacing the list
        rebuilds every skin button, including the one being clicked: a click that rebuilt its own
        button used to fall through to the scrim behind the Settings window and close it."""
        before = self._listing()
        self.manager.scan()
        self.skin_bridge.refresh()
        if self._listing() != before:
            self.skinsChanged.emit()
        self.currentChanged.emit()

    @Slot()
    def rescanSkins(self):
        self._rescan()

    @Slot()
    def restoreDefaultSkin(self):
        before = self._listing()
        self.manager.restore_default()          # (scans)
        self.skin_bridge.refresh()
        if self._listing() != before:
            self.skinsChanged.emit()
        self.currentChanged.emit()

    @Slot()
    def openSkinsFolder(self):
        os.makedirs(self.manager.user_dir, exist_ok=True)
        desktop.open_url(QUrl.fromLocalFile(self.manager.user_dir))


# ── shell ────────────────────────────────────────────────────────────────────

class ServerBridge(QObject):
    """The footer chip: OctoBot's population and status, polled politely
    (``core/server.py``). Always on and refreshed on the feed's own polite schedule; there is no switch."""
    changed = Signal()

    def __init__(self, feed, tasks, settings, offline: bool = False):
        super().__init__()
        self.feed, self.tasks, self.settings, self.offline = feed, tasks, settings, offline
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)
        self._age = QTimer(self)                       # the "updated 8 min ago" text
        self._age.setInterval(30000)
        self._age.timeout.connect(self.changed.emit)
        self._busy = False
        self._started = False
        self._awaiting = False                         # opened on old data: say so until the fresh answer is in

    # -- schedule -----------------------------------------------------------------
    def start(self):
        if self._started or self.offline:
            return
        self._started = True
        self._age.start()
        self._schedule(0.5 if self.feed.wants_refresh_on_return() else None)

    def stop(self):
        self._started = False
        self._timer.stop()
        self._age.stop()

    def _schedule(self, delay=None):
        if not self._started:
            return
        if delay is None:
            delay = self.feed.delay()
        if delay is None:                              # minimised: nothing until it returns
            self._timer.stop()
            return
        self._timer.start(int(delay * 1000))

    @Slot()
    def _tick(self):
        if self._busy or not self._started:
            return
        self._busy = True

        def done(changed):
            self._busy = False
            self._awaiting = False
            self.changed.emit()
            self._schedule()
        self.tasks.submit("server:poll", self.feed.fetch_once, on_done=done,
                          on_error=lambda e: done(False))

    def window_state(self, minimized: bool, active: bool):
        back = self.feed.minimized or (active and not self.feed.focused)
        self.feed.minimized, self.feed.focused = minimized, active
        if not self._started:
            return
        if minimized:
            self._timer.stop()
        elif back and self.feed.wants_refresh_on_return():
            self._schedule(0.5)                        # back: one refresh now
        elif back or not self._timer.isActive():
            self._schedule()

    # -- state for the view ---------------------------------------------------------------
    @Property(bool, constant=True)
    def enabled(self):
        return True                                    # the chip is always shown (the old off switch is gone)

    def _view(self):
        return self.feed.view()

    @Property(bool, notify=changed)
    def hasData(self):
        return self._view()["has_data"]

    @Property(str, notify=changed)
    def chipText(self):
        n = self._view()["total"]
        return f"{n:,}" if n is not None else "–"

    @Property(str, notify=changed)
    def dot(self):
        """online (green) | offline (red) | degraded (yellow).

        Green: every realm is confirmed online. Red: every realm is confirmed offline. Yellow:
        anything else: some realms down, a degraded login service, no data, an unknown state, or
        data too old to trust. Old or missing data is never red: EqUpdater not having heard from
        OctoBot is not an outage."""
        v = self._view()
        if not v["has_data"] or v["status_stale"]:
            return "degraded"
        states = [r["state"] for r in v["realms"]]
        if states and all(states):
            if all(x == "online" for x in states):
                return "online"
            if all(x == "offline" for x in states):
                return "offline"
            return "degraded"
        if any(states):
            return "degraded"                            # some realms confirmed, others not: not "all"
        return v["state"] if v["state"] in ("online", "offline") else "degraded"

    def _waiting(self, v) -> bool:
        """True while the popover was opened on old numbers and the fresh ones are on their way (it shows
        neither the old figures nor "10 h ago" for that moment)."""
        return self._awaiting and v["has_data"] and (v["stale"] or v["status_stale"])

    @Property(str, notify=changed)
    def summary(self):
        v = self._view()
        if not v["has_data"]:
            return tr("No server information yet")
        if self._waiting(v):
            return tr("Checking server status…")
        word = {"online": tr("Server online"), "offline": tr("Server offline"),
                "degraded": tr("Server partly available"), "unknown": tr("Server status unknown")}
        head = word[v["state"]] if not v["status_stale"] else tr("Server status unknown")
        return head                                      # the number of players is the first line under it

    @Property(str, notify=changed)
    def summaryState(self):
        """The colour of the popover's heading: online | offline | degraded, or "" while there is nothing to judge."""
        v = self._view()
        if not v["has_data"] or self._waiting(v):
            return ""
        if v["status_stale"] or v["state"] not in ("online", "offline"):
            return "degraded"
        return v["state"]

    @Property("QVariantList", notify=changed)
    def lines(self):
        """Rows of the popover: [{label, value, tone}]. A stale value says so beside itself. ``rule``: a line above the row.
        ``state``: offline or degraded on a row that is down or in doubt, for its colour."""
        v = self._view()
        if not v["has_data"]:
            return [{"label": tr("Waiting for the first update."), "value": "", "tone": "dim"}]
        if self._waiting(v):
            return []
        pop_old = f" · {age_text(v['age'])}" if v["stale"] and v["age"] is not None else ""
        st_old = f" · {age_text(v['status_age'])}" if v["status_stale"] and v.get("status_age") is not None else ""
        rows = []
        if v["total"] is not None:
            rows.append({"label": tr("Players online"), "value": f"{v['total']:,}{pop_old}",
                         "tone": "dim" if pop_old else "body"})
        for r in v["realms"]:
            if r["online"] is not None:
                value = f"{r['online']:,}" + (pop_old if v["stale"] else "")
            elif r["state"]:
                value = (tr("online") if r["state"] == "online" else tr("offline")) + st_old
            else:
                value = tr("no data")
            rows.append({"label": r["name"], "value": value,
                         "state": "offline" if r["state"] == "offline" else "degraded" if r["online"] is None and not r["state"] else "",
                         "tone": "dim" if (r["online"] is None and not r["state"]) or (st_old and not r["online"]) else "body"})
            if len(rows) == 2 and v["total"] is not None:            # the first realm: set apart from the total
                rows[-1]["rule"] = True
        if v["website"]:
            rows.append({"label": tr("Website"), "state": "" if v["website"] == "available" else "offline",
                         "value": (tr("available") if v["website"] == "available" else tr("unavailable")) + st_old,
                         "tone": "dim" if st_old else "body"})
        if v["latency_ms"] is not None:
            rows.append({"label": tr("Login response"), "value": f"{v['latency_ms']} ms" + st_old, "tone": "dim"})
        return rows

    @Slot()
    def openSource(self):
        from ..core.server import STATUS_PAGE_URL
        from .social_bridge import _open_url
        _open_url(STATUS_PAGE_URL)

    @Slot()
    def refresh(self):
        if self._started:
            v = self._view()
            if v["has_data"] and (v["stale"] or v["status_stale"]):
                self._awaiting = True
                self.changed.emit()
                QTimer.singleShot(5000, self._stop_waiting)    # offline or slow: show what there is rather than wait
            self._schedule(0.1)

    def _stop_waiting(self):
        if self._awaiting:
            self._awaiting = False
            self.changed.emit()


class AppBridge(QObject):
    tabChanged = Signal()
    statusChanged = Signal()
    animationChanged = Signal()
    countsChanged = Signal()
    minimizeRequested = Signal()          # close_on_launch
    screenshotRequested = Signal(str)     # QA/docs only (EQU3_SCREENSHOT)
    debugAction = Signal(str)             # QA/docs only (EQU3_OPEN)

    def __init__(self, settings):
        super().__init__()
        self.window_hooks = []
        self.s = settings
        self._tab = "news"
        self._visited = ["news"]
        self._status, self._status_err, self._status_page = "", False, ""
        self._minimized, self._active = False, True
        self.lastSkinSwitchMs = 0.0
        self.on_window_shown = None

    # -- strings --------------------------------------------------------
    @Slot(str, result=str)
    def t(self, text):
        return tr(text)

    # -- properties -----------------------------------------------------
    @Property(str, constant=True)
    def version(self):
        return APP_VERSION_V3

    updateChanged = Signal()
    _update = ""

    @Property(str, notify=updateChanged)
    def updateVersion(self):
        """A newer released EqUpdater ("3.0.1"), or ""."""
        return self._update

    def setUpdateVersion(self, version):
        if version != self._update:
            self._update = version
            self.updateChanged.emit()

    @Slot()
    def downloadUpdate(self):
        from ..core import update_check
        self.openUrl(update_check.download_url())

    @Property(str, notify=tabChanged)
    def tab(self):
        return self._tab

    @tab.setter
    def tab(self, v):
        if v != self._tab:
            self._tab = v
            if v not in self._visited:
                self._visited = self._visited + [v]
            self.tabChanged.emit()

    @Property("QStringList", notify=tabChanged)
    def visited(self):
        return list(self._visited)

    @Property(str, notify=statusChanged)
    def statusText(self):
        return self._status

    @Property(bool, notify=statusChanged)
    def statusIsError(self):
        return self._status_err

    @Property(str, notify=statusChanged)
    def statusPage(self):
        return getattr(self, "_status_page", "")

    @Slot()
    def openStatusPage(self):
        """Clicking a warning goes to where it can be dealt with."""
        page = self.statusPage
        if page:
            self.tab = page

    busyChanged = Signal()
    _busy = False
    _mod_updates = 0
    _own_updates = 0                        # of those, the ones with a button of their own, not on the Mods page

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._busy

    def setBusy(self, on: bool):
        if on != self._busy:
            self._busy = on
            self.busyChanged.emit()

    @Property(int, notify=countsChanged)
    def modUpdates(self):
        """The number on the Mods tab."""
        return self._mod_updates - self._own_updates

    def setModUpdates(self, n: int, own: int = 0):
        if (n, own) != (self._mod_updates, self._own_updates):
            self._mod_updates, self._own_updates = n, own
            self.countsChanged.emit()

    _addon_updates = 0
    _mpq_updates = 0
    progressChanged = Signal()
    _progress = (0, 0, "")

    def setProgress(self, done: int, total: int, label: str = ""):
        if (done, total, label) != self._progress:
            self._progress = (done, total, label)
            self.progressChanged.emit()

    @Property(bool, notify=progressChanged)
    def progressActive(self):
        return self._progress[1] > 0

    @Property(float, notify=progressChanged)
    def progressValue(self):
        done, total, _l = self._progress
        return done / total if total else 0.0

    @Property(str, notify=progressChanged)
    def progressText(self):
        done, total, label = self._progress
        return f"{min(done + 1, total)} / {total}  {label}" if total else ""
    update_all_hook = None                  # set by the shell: runs the lifted _update_all
    update_all_state = lambda self: (False, False)   # (running, can start)
    update_all_failed_hook = None           # set by the shell: did the last run leave anything failed?
    _update_all_failed = False
    _update_all_was_running = False

    @Property(bool, notify=busyChanged)
    def updateAllFailed(self):
        """True after a run that left an error, until the next run starts (the footer says so in a tooltip)."""
        running = bool(self.update_all_state()[0])
        if running:
            self._update_all_failed = False
        elif self._update_all_was_running and self.update_all_failed_hook:
            self._update_all_failed = bool(self.update_all_failed_hook())
        self._update_all_was_running = running
        return self._update_all_failed

    @Property(int, notify=countsChanged)
    def updateAllCount(self):
        return self._mod_updates + self._addon_updates

    @Property(bool, notify=busyChanged)
    def updateAllRunning(self):
        return bool(self.update_all_state()[0])

    @Slot()
    def updateAll(self):
        if self.update_all_state()[0]:
            return                              # one update at a time: a second click while it runs does nothing
        if self.update_all_hook:
            self.update_all_hook()
            self.busyChanged.emit()

    check_updates_hook = None               # set by the shell: asks every source again
    _checking = False

    @Property(bool, notify=busyChanged)
    def checkingUpdates(self):
        return self._checking

    def setChecking(self, on: bool):
        self._checking = on
        self.busyChanged.emit()

    @Slot()
    def checkUpdates(self):
        if self.check_updates_hook and not self._checking:
            self.setChecking(True)
            self.check_updates_hook()

    @Property(int, notify=countsChanged)
    def mpqUpdates(self):
        return self._mpq_updates

    def setMpqUpdates(self, n: int):
        if n != self._mpq_updates:
            self._mpq_updates = n
            self.countsChanged.emit()

    @Property(int, notify=countsChanged)
    def addonUpdates(self):
        return self._addon_updates

    def setAddonUpdates(self, n: int):
        if n != self._addon_updates:
            self._addon_updates = n
            self.countsChanged.emit()

    @Property(str, constant=True)
    def discordUrl(self):
        return branding.DISCORD_URL

    @Property(str, constant=True)
    def supportUrl(self):
        return "https://ko-fi.com/equadis"

    @Property(bool, notify=animationChanged)
    def animationsActive(self):
        """Nothing animates while minimised; when 'pause when unfocused' is on,
        nothing animates while another window has focus."""
        if self._minimized:
            return False
        return self._active or not self.s.get("pause_when_unfocused")

    @Property(bool, notify=animationChanged)
    def motion(self):
        """Do menus, windows and switches slide and fade? Off with the player's "Animated background" switch, when the system asks
        for less movement, and while nobody can see it. Then everything changes at once."""
        return bool(self.s.get("animated_background")) and not self._minimized and not self.calm

    calm = False                          # the system's "reduce motion"

    def follow_system_motion(self, app):
        hints = self._hints = app.styleHints()                  # (kept: the accessibility object belongs to it)
        wishes = self._wishes = hints.accessibility()

        def read(*_):
            self.calm = wishes.motionPreference() == Qt.MotionPreference.ReducedMotion
            self.animationChanged.emit()
        wishes.motionPreferenceChanged.connect(read)
        read()

    # -- the cover: one plain surface over the whole window while this EqUpdater ends and the next one starts ------------------
    coverChanged = Signal()
    _covered, _cover_text = False, ""

    @Property(bool, notify=coverChanged)
    def covered(self):
        return self._covered

    @Property(str, notify=coverChanged)
    def coverText(self):
        return self._cover_text

    def cover(self, text):
        self._covered, self._cover_text = True, text
        self.coverChanged.emit()

    def uncover(self):
        self._covered = False                                   # (the words stay while it fades)
        self.coverChanged.emit()

    # -- slots ----------------------------------------------------------
    @Slot(bool, bool)
    def setWindowState(self, minimized, active):
        if (minimized, active) != (self._minimized, self._active):
            self._minimized, self._active = minimized, active
            self.animationChanged.emit()
            for hook in self.window_hooks:
                hook(minimized, active)

    restart_hook = None

    @Slot()
    def restartNow(self):
        if self.restart_hook:
            self.restart_hook()

    @Slot()
    def windowShown(self):
        if self.on_window_shown:
            self.on_window_shown()

    @Slot(str)
    def openUrl(self, url):
        if safe_url(url):
            desktop.open_url(QUrl(url))

    @Slot(str, result=bool)
    def openFolder(self, path):
        """Open a folder in the file manager. Only an existing folder inside the game folder."""
        game = os.path.realpath(self.s.get("game_dir") or "")
        real = os.path.realpath(path or "")
        if not game or not os.path.isdir(real) or os.path.commonpath([game, real]) != game:
            return False
        try:
            from .. import platforms
            platforms.open_folder(real)
        except OSError:
            return False
        return True

    def clearStatus(self, text):
        """Take a "working on it" line away when the work is done, unless something else has been said since."""
        if self._status == text:
            self.setStatus("")

    def setStatus(self, text, error=False, page=""):
        """The footer line. ``page``: where clicking it goes (a tab id), "" for a line that is only text."""
        self._status, self._status_err, self._status_page = text, bool(error), (page or "")
        self.statusChanged.emit()
