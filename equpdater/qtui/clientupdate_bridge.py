"""The "Game client update" notice and window: ``core/clientupdate_service`` for QML. All work runs on workers."""

from __future__ import annotations

import os

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from .. import gamepaths, octolauncher
from ..core import clientupdate as cu
from ..core import clientupdate_service as cs
from ..i18n import tr


class ClientUpdateBridge(QObject):
    changed = Signal()
    openChanged = Signal()

    def __init__(self, service: cs.ClientUpdateService, tasks, confirm=None, running=None):
        super().__init__()
        self.service, self.tasks = service, tasks
        self.confirm, self.running = confirm, running
        self._open, self._last = False, ""
        self._told = False                              # the window has opened by itself this launch
        self._launcher, self._shared = "", False        # OctoLauncher's own copy of the game, when the window opens
        service.on_change = self.changed.emit          # (from the worker: Qt queues it)

    # -- what QML shows ----------------------------------------------------------------------------------------------
    @Property(str, notify=changed)
    def state(self):
        return self.service.state

    def _behind(self) -> bool:
        """Files of the official client are missing or out of date. "Needs checking" alone (a file sharing its checksum with a mod's)
        is not that."""
        report = self.service.report
        return bool(report) and any(why in (cu.MISSING, cu.OUTDATED) for why in report.files.values())

    @Property(bool, notify=changed)
    def needed(self):
        """PLAY reads UPDATE: the client is behind, or being updated."""
        return self.service.state == cs.INSTALLING or self.service.state in (cs.AVAILABLE, cs.ERROR) and self._behind()

    @Property(str, notify=changed)
    def notice(self):
        """What is said beside PLAY when PLAY itself does not say it."""
        return "" if self.needed else {cs.AVAILABLE: tr("Game client update available"),
                cs.ERROR: tr("Game client update problem")}.get(self.service.state, "")

    @Property(str, notify=changed)
    def message(self):
        return self.service.message

    @Property("QStringList", notify=changed)
    def files(self):
        r = self.service.report
        why = {"missing": tr("missing"), "outdated": tr("out of date or changed"), "suspect": tr("needs checking")}
        return [f"{rel} ({why[w]})" for rel, w in sorted(r.files.items())] if r else []

    @Property(float, notify=changed)
    def progress(self):
        return self.service.progress

    @Property(bool, notify=changed)
    def working(self):
        return self.service.state in (cs.CHECKING, cs.INSTALLING)

    @Property(bool, notify=openChanged)
    def isOpen(self):
        return self._open

    @Property(str, notify=openChanged)
    def launcherFolder(self):
        """A copy of the game OctoLauncher keeps somewhere else, to install from with one click."""
        return self._launcher

    @Property(bool, notify=openChanged)
    def sharedWithLauncher(self):
        return self._shared

    def _look_at_launcher(self):
        game = getattr(self.service, "game_dir", lambda: "")() or ""
        found = octolauncher.read_settings() or {}
        self._launcher, self._shared = "", False
        for key in ("activeClientDir", "clientDir"):
            folder = found.get(key)
            if not isinstance(folder, str) or not game:
                continue
            if os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(game)):
                self._shared = True
            elif not self._launcher and os.path.isfile(gamepaths.game_path(folder, cu.GAME_EXE)):
                self._launcher = folder

    # -- actions -------------------------------------------------------------------------------------------------------
    @Slot()
    def open(self):
        self._look_at_launcher()
        self._open = True
        self.openChanged.emit()

    @Slot()
    def close(self):
        self._open = False
        self.openChanged.emit()

    @Slot()
    def checkAgain(self):
        if not self.working:
            self.tasks.submit("client:check", lambda: self.service.check(refresh=True))

    @Slot()
    def autoCheck(self):
        """Startup, the timer and PLAY: check only when the manifest is due or the client's files changed."""
        if self.working:
            return

        def work():
            folder = (self.service.game_dir() or "").strip()
            if folder and self.running and self.running(folder):
                return                                  # never read gigabytes behind a running game
            due = self.service.fetch_due()
            if due or self.service.stale():
                self.service.check(refresh=due)
        self.tasks.submit("client:auto", work, on_done=self._tell)

    def _tell(self, _result=None):
        """A client without the latest files gets the window, once each time the launcher is opened. "Needs checking"
        alone is not enough to interrupt anyone."""
        if not self._told and self.service.state == cs.AVAILABLE and self._behind():
            self._told = True
            self.open()

    @Slot(QUrl)
    def importFrom(self, url):
        """A ZIP archive or a folder the player picked."""
        path = url.toLocalFile()
        if not path or self.working:
            return
        self._last = path
        self.tasks.submit("client:install", lambda: self.service.install(path, self.confirm))

    @Slot()
    def importFromLauncher(self):
        if self._launcher:
            self.importFrom(QUrl.fromLocalFile(self._launcher))

    @Slot()
    def retry(self):
        if self._last:
            self.importFrom(QUrl.fromLocalFile(self._last))
        else:
            self.checkAgain()

    @Slot()
    def cancel(self):
        self.service.cancel.set()
