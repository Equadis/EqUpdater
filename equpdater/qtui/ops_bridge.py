"""Qt side of the Mods (and, next, Addons) pages: the host, the dialogs, models.

``QtOpsHost`` is the lifted logic's ``self``: its ``after`` posts to the GUI
thread, its repaint hooks become events, and its dialog hooks open the QML
dialog and wait in a nested event loop - the same modal behaviour the Tk
window had, without blocking painting or the workers.
"""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import (QCoreApplication, QEventLoop, QObject, QThread, QTimer, QUrl,
                            Property, Signal, Slot)

from ..core.addons_service import AddonsService
from ..core.mods_service import ModsService
from ..core.diagnostics_service import DiagnosticsService, scan_details, scan_lines
from ..core.custom_service import CustomSourceService
from .. import gamepaths, platforms
from ..core import clients, install as I
from ..core.setup_service import SetupService
from ..core.mpq_service import MpqService
from ..core.settings_service import OWN_FONT, GeneralService
from ..core.ops_host import OpsHost
from ..i18n import N_, tr
from . import desktop
from .models import KeyedListModel


class DialogBridge(QObject):
    """One modal question at a time. ``ask`` returns when the player answers."""
    changed = Signal()

    def __init__(self, dispatcher=None):
        super().__init__()
        self.dispatcher = dispatcher
        self._gui = QThread.currentThread()
        self._open = False
        self._title = self._body = ""
        self._kind = "yes_no"
        self._action = ""
        self._loop = None
        self._result = False
        self.auto = None            # tests: a callable(kind, title, body) -> bool

    @Property(bool, notify=changed)
    def open(self):
        return self._open

    @Property(str, notify=changed)
    def title(self):
        return self._title

    @Property(str, notify=changed)
    def body(self):
        return self._body

    @Property(str, notify=changed)
    def kind(self):
        return self._kind

    @Property(str, notify=changed)
    def action(self):
        """The words on the button that does it ("" = OK or Yes)."""
        return self._action

    def ask(self, kind: str, title: str, body: str, action: str = ""):
        """Ask on the GUI thread (a worker thread posts the question there
        and waits for the answer), blocking the caller until it is answered."""
        if QThread.currentThread() is not self._gui and self.dispatcher is not None:
            done, box = threading.Event(), []

            def run():
                try:
                    box.append(self._ask_here(kind, title, body, action))
                finally:
                    done.set()
            self.dispatcher.post(run)
            done.wait()
            return box[0] if box else False
        return self._ask_here(kind, title, body, action)

    def _ask_here(self, kind: str, title: str, body: str, action: str = ""):
        if self.auto is not None:
            return self.auto(kind, title, body)
        self._kind, self._title, self._body, self._action, self._open = kind, title, body, action, True
        self.changed.emit()
        loop = self._loop = QEventLoop()
        loop.exec()
        self._loop = None
        return self._result

    @Slot()
    def cancel(self):
        """The third answer of a yes/no/cancel question: None."""
        self._result = None
        self._open = False
        self.changed.emit()
        if self._loop is not None:
            self._loop.quit()

    @Slot(bool)
    def answer(self, ok):
        self._result = bool(ok)
        self._open = False
        self.changed.emit()
        if self._loop is not None:
            self._loop.quit()


class QtDialogs:
    def __init__(self, bridge: DialogBridge):
        self.b = bridge

    def ask_yes_no(self, title, body, **kw):
        return self.b.ask("yes_no", title, body)

    def ask_ok_cancel(self, title, body, **kw):
        return self.b.ask("ok_cancel", title, body)

    def ask_yes_no_cancel(self, title, body, **kw):
        return self.b.ask("yes_no_cancel", title, body)

    def info(self, title, body, **kw):
        self.b.ask("info", title, body)

    def error(self, title, body, **kw):
        self.b.ask("error", title, body)


_MOD_ROLES = ["key", "kind", "id", "section", "name", "essential", "description",
              "version", "installedGreen", "hasError", "problem",
              "problemSeverity", "modified", "primary", "offersReplace", "statusText",
              "actionText", "actionMode", "actionTip",
              "enabled", "here", "managed", "custom", "repoUrl",
              "busy", "title", "count", "open", "manageAll"]


class ModsBridge(QObject):
    changed = Signal()
    badgeChanged = Signal()

    def __init__(self, service: ModsService, host: OpsHost, app_bridge):
        super().__init__()
        self.service, self.host, self.app = service, host, app_bridge
        self.lm = KeyedListModel(_MOD_ROLES)
        self._opened = False
        service.on_rows = self._rows

    def _rows(self, items):
        full = [{**{k: None for k in _MOD_ROLES}, **it} for it in items]
        self.lm.set_items(full)
        self.changed.emit()

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property(int, notify=badgeChanged)
    def updates(self):
        return self.host._mod_updates_count

    @Property(bool, notify=changed)
    def hasGame(self):
        return bool(self.host._game_path.get())

    @Slot()
    def open(self):
        """First visit: show what is on disk now, then ask the sources."""
        if not self._opened:
            self._opened = True
            self.service.rebuild()
            self.service.refresh()

    @Slot()
    def refresh(self):
        self.service.refresh()

    @Slot(str)
    def toggleSection(self, title):
        self.service.toggle_section(title)

    @Slot(str)
    def install(self, mod_id):
        self.service.install(mod_id)

    @Slot(str)
    def uninstall(self, mod_id):
        self.service.uninstall(mod_id)

    @Slot(str)
    def release(self, mod_id):
        self.service.release(mod_id)

    @Slot(str)
    def openFolder(self, mod_id):
        """Mods are files in the game folder (DLLs, dlls.txt): that is the folder to show."""
        self.app.openFolder(self.host._game_path.get())

    @Slot(str, str)
    def clickAction(self, mod_id, mode):
        self.service.click_action(mod_id, mode)

    @Slot(str)
    def forceReplace(self, mod_id):
        self.service.force_replace(mod_id)

    @Slot()
    def manageAll(self):
        self.service.manage_all()

    @Slot(str)
    def openUrl(self, url):
        self.app.openUrl(url)


_ADDON_ROLES = ["key", "kind", "id", "section", "titleHtml", "description",
                "recommended", "installed", "canRelease", "switch", "switchTip", "modified", "primary",
                "primaryTip",
                "statusKind", "statusText", "statusAction", "statusTone",
                "statusTip", "offersReplace", "problem", "problemSeverity",
                "repoUrl", "title", "count", "open"]


class AddonsBridge(QObject):
    changed = Signal()
    footerChanged = Signal()
    badgeChanged = Signal()

    def __init__(self, service: AddonsService, host: OpsHost, app_bridge):
        super().__init__()
        self.service, self.host, self.app = service, host, app_bridge
        self.lm = KeyedListModel(_ADDON_ROLES)
        self._footer = ("", "info")
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(150)       # debounce typing
        self._filter_timer.timeout.connect(self._apply_filter)
        self._pending_filter = ""
        service.on_rows = self._rows
        service.on_footer = self._set_footer

    def _rows(self, items):
        self.lm.set_items([{**{k: None for k in _ADDON_ROLES}, **it} for it in items])
        self.changed.emit()

    def _set_footer(self, text, mode):
        if (text, mode) != self._footer:
            self._footer = (text, mode)
            self.footerChanged.emit()

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property(str, notify=footerChanged)
    def footerText(self):
        return self._footer[0]

    @Property(str, notify=footerChanged)
    def footerMode(self):
        return self._footer[1]

    @Property(int, notify=badgeChanged)
    def updates(self):
        return self.host._addon_updates_count

    @Slot()
    def open(self):
        self.service.open()

    @Slot(str)
    def setFilter(self, text):
        self._pending_filter = text
        self._filter_timer.start()

    @Slot()
    def _apply_filter(self):
        self.service.set_filter(self._pending_filter)

    @Slot()
    def recheck(self):
        self.service.verify(True)

    @Slot(str)
    def toggleSection(self, title):
        self.service.toggle_section(title)

    @Slot(str, str)
    def clickStatus(self, folder, action):
        self.service.click_status(folder, action)

    @Slot(str)
    def install(self, folder):
        self.service.install(folder)

    @Slot(str)
    def remove(self, folder):
        self.service.remove(folder)

    @Slot(str)
    def release(self, folder):
        self.service.release(folder)

    @Slot(str)
    def openFolder(self, folder):
        if folder and folder == os.path.basename(folder):             # a plain folder name, never a path
            self.app.openFolder(os.path.join(self.host._game_path.get(), "Interface", "AddOns", folder))

    @Slot(str)
    def switchSource(self, folder):
        self.service.switch_source(folder)

    @Slot(str)
    def forceReplace(self, folder):
        self.service.force_replace(folder)

    @Slot()
    def updateAll(self):
        self.service.update_all()

    @Slot(str)
    def openUrl(self, url):
        self.app.openUrl(url)


_MPQ_ROLES = ["key", "kind", "section", "file", "name", "showFile", "description",
              "installed", "linked", "busy", "action", "actionText", "modified", "stateText",
              "stateTone", "stateTip", "offersReplace", "sourceText", "canLink",
              "linkTip", "author", "homepage", "title", "count", "open"]


class MpqBridge(QObject):
    changed = Signal()
    linkChanged = Signal()
    addChanged = Signal()
    badgeChanged = Signal()

    def __init__(self, service: MpqService, host: OpsHost, app_bridge):
        super().__init__()
        self.service, self.host, self.app = service, host, app_bridge
        self.lm = KeyedListModel(_MPQ_ROLES)
        self._link_for = ""
        self._add_open, self._add_busy, self._add_error = False, False, ""
        service.on_rows = self._rows

    def _rows(self, items):
        self.lm.set_items([{**{k: None for k in _MPQ_ROLES}, **it} for it in items])
        self.changed.emit()

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property(int, notify=badgeChanged)
    def updates(self):
        return self.host._mpq_updates_count

    @Property(bool, notify=changed)
    def hasGame(self):
        return bool(self.host._game_path.get())

    @Property(bool, notify=changed)
    def ignoreSpeech(self):
        return self.service.ignore_speech()

    @ignoreSpeech.setter
    def ignoreSpeech(self, v):
        self.service.set_ignore_speech(v)
        self.changed.emit()

    @Property(str, notify=linkChanged)
    def linkFor(self):
        return self._link_for

    @Property("QVariantList", constant=True)
    def catalogue(self):
        return self.service.catalogue()

    @Slot()
    def open(self):
        self.service.open()

    @Slot()
    def recheck(self):
        self.service.check()

    @Slot(str)
    def toggleSection(self, title):
        self.service.toggle_section(title)

    @Slot(str, str)
    def click(self, file, action):
        self.service.click(file, action)

    @Slot(str)
    def replace(self, file):
        self.service.replace(file)

    @Slot(str)
    def uninstall(self, file):
        self.service.uninstall(file)

    @Slot(str)
    def unlink(self, file):
        self.service.unlink(file)

    @Slot(str)
    def openFolder(self, file):
        self.app.openFolder(gamepaths.game_path(self.host._game_path.get(), "Data"))

    @Slot(str)
    def openLink(self, file):
        self._link_for = file
        self.linkChanged.emit()

    @Slot()
    def closeLink(self):
        self._link_for = ""
        self.linkChanged.emit()

    @Slot(str, str, result=str)
    def link(self, choice, url):
        err = self.service.link(self._link_for, choice, url)
        if not err:
            self.closeLink()
        return err

    @Slot(str)
    def openUrl(self, url):
        self.app.openUrl(url)

    # -- add a pack from a link ------------------------------------------
    @Property(bool, notify=addChanged)
    def addOpen(self):
        return self._add_open

    @Property(bool, notify=addChanged)
    def addBusy(self):
        return self._add_busy

    @Property(str, notify=addChanged)
    def addError(self):
        return self._add_error

    @Slot()
    def openAdd(self):
        self._add_open, self._add_error = True, ""
        self.addChanged.emit()

    @Slot()
    def closeAdd(self):
        self._add_open = False                       # a download already started carries on and reports in the log
        self.addChanged.emit()

    @Slot(str, str)
    def add(self, url, filename):
        if self._add_busy:
            return
        self._add_busy, self._add_error = True, ""
        self.addChanged.emit()

        def finished(error):
            self._add_busy, self._add_error = False, error
            if not error:
                self._add_open = False
            self.addChanged.emit()
        self.service.add(url, filename, finished)


_FONT_DOWNLOAD_WORD = N_("download")        # shown in Settings > Font as "Friz Quadrata (download)": SettingsOverlay.qml
# Text used by QML (SettingsOverlay.qml, TroubleshootingOverlay.qml, EqUi/SkinCloseButton.qml): registered so it is translated
_QML_TEXT = (N_("Show friends list"), N_("Hide friends list"), N_("Rename"), N_("RENAME FRIEND"), N_("Game monitor"), N_("Add custom MPQ"), N_("ADD CUSTOM MPQ"), N_("Save as (optional)"), N_("Add"), N_("A GitHub, Codeberg or OctoWoW Git repository or release download, or a dl.octowow.st link. The game only loads files named patch-A.mpq to patch-Z.mpq. Only add packs from people you trust."), N_("Main display (automatic)"), N_("Off (do not manage)"),
             N_("Which monitor's resolutions the game offers. EqUpdater keeps this right when Windows renumbers your monitors."), N_("Updating…"), N_("The last update did not finish. See the log."), N_("Sign in with your OctoBot account in your browser. Optional: nothing needs it."), N_("Manage account"),
             N_("Verify your email address to use friends. Check your inbox."), N_("Accept"), N_("Decline"), N_("Withdraw request"), N_("Send Friend Request"), N_("Friend request sent."),
             N_("Favorite"), N_("Unfavorite"), N_("Install"), N_("Reinstall"), N_("Update"), N_("Manage"), N_("Check again"), N_("Scan details"), N_("Replace"), N_("Modified locally"),
             N_("Username"), N_("Sign in"), N_("Link source"), N_("Back"), N_("Launch history"), N_("Uninstall EqUpdater"), N_("Remove EqUpdater from this computer?\n\nYour settings and your game files are kept."), N_("EqUpdater is still working in the background. Try again in a few seconds."), N_("Message"), N_("Message time format"), N_("24-hour"), N_("12-hour"), N_("Mute"), N_("Unmute"), N_("Open fonts folder"), N_("Send"), N_("Message {name}"), N_("No messages yet."), N_("Messages are not available right now."), N_("{name} is offline and will get your message later."), N_("Sending…"), N_("Not sent"), N_("A message is 1 to 500 characters."), N_("You are sending messages too fast. Wait a moment."), N_("You can only message friends."), N_("This friend has too many messages waiting."), N_("Share Discord Status"), N_("Display your OctoWoW activity on your Discord profile while playing."), N_("After starting game"), N_("Keep launcher open"), N_("Minimise launcher"), N_("Close launcher"), N_("What the launcher does once the game is really running. Friends and presence keep working in the background if it closes."), N_("Pause animation on loss of focus"), N_("QUICK INSTALL"), N_("Installs the essential mods that are missing, once. Mods you removed yourself are left out."), N_("Installs the recommended addons that are missing, once. Addons you removed yourself are left out."), N_("Find game"), N_("Type or paste the path to your game folder, then press Enter to use it."), N_("Troubleshooting"), N_("Troubleshooter"), N_("Server Population"), N_("Donate through Ko-fi"), N_("Close"), N_("Browse"), N_("Find"), N_("Login Doctor"), N_("Open logs folder"),
             N_("Compares each game file with the client manifest. It only reads: nothing is changed or downloaded."),
             N_("Checks for common login problems. It changes nothing unless you press Repair and confirm."),
             N_("Shows what happened on recent launches and can export a support report. It changes nothing."),
             N_("Opens the folder where EqUpdater saves error reports. Nothing is changed or sent."),
             N_("Shows what EqUpdater has done since it started. It is read-only."),
             N_("Which game EqUpdater looks after. Each has its own folder, addons and settings. EqUpdater restarts to switch."),
             N_("OctoLauncher installs, updates and repairs this game. EqUpdater starts it and manages its addons."),
             N_("OctoLauncher installs, updates and repairs this game. Install it there first, then choose its folder here."),
             N_("The language of EqUpdater. It offers to restart to show the change."),
             N_("GAME CLIENT UPDATE"), N_("Import local archive…"), N_("Import updated client folder…"), N_("Retry"), N_("Game client update"),
             N_("This is the game itself, not EqUpdater, addons or mods. EqUpdater does not download game files: choose a ZIP or a client folder you already have. Only files that need it are replaced, after they are verified."))


class GeneralBridge(QObject):
    """Settings page: game folder, launch/auto-install toggles, font, language,
    session log. Skin and animation options stay on ``settings``."""
    changed = Signal()
    logChanged = Signal()
    discordStateChanged = Signal()

    def __init__(self, service: GeneralService, app_bridge, skin_bridge):
        super().__init__()
        self.service, self.app, self.skin = service, app_bridge, skin_bridge
        service.on_quick_changed = self.quickChanged.emit          # (emitted from the watcher thread: Qt queues it)

    def _toggle(name, sig=changed):
        def getter(self):
            return self.service.get(name)

        def setter(self, v):
            self.service.set(name, v)
            self.changed.emit()
        return Property(bool, getter, setter, notify=sig)

    clearWdb = _toggle("clearWdb")
    del _toggle

    # Uninstall (the bin at the bottom of Settings): offered only by the installed Windows build
    can_uninstall = False
    on_uninstall = None

    @Property(bool, notify=changed)
    def canUninstall(self):
        return self.can_uninstall

    @Slot()
    def uninstall(self):
        if self.can_uninstall and self.on_uninstall:
            self.on_uninstall()

    # Share Discord Status (core/discord_presence.py): takes effect at once
    on_discord_changed = None
    discord = None                                   # the DiscordPresence, set by qtui/main.py

    def _discord_state(self) -> str:
        if not self.service.settings.get("discord_share"):
            return "off"
        state = getattr(self.discord, "state", "off")
        return "waiting" if state == "off" else state             # just switched on: the first look is a moment away

    @Property(str, notify=discordStateChanged)
    def discordStatus(self):
        """Why the status does or does not show, under the checkbox ("" while it is off)."""
        from ..core import discord_presence
        return tr(discord_presence.STATES.get(self._discord_state(), ""))

    @Property(str, notify=discordStateChanged)
    def discordStatusKind(self):
        from ..core import discord_presence
        state = self._discord_state()
        return "text.error" if state in discord_presence.PROBLEMS else "text.ok" if state == "sharing" else "text.dim"

    @Property(bool, notify=changed)
    def discordShare(self):
        return bool(self.service.settings.get("discord_share"))

    @discordShare.setter
    def discordShare(self, v):
        self.service.settings.set("discord_share", bool(v))
        if self.on_discord_changed:
            self.on_discord_changed()
        self.changed.emit()
        self.discordStateChanged.emit()

    # After starting the game: keep | minimize | close (one choice; core/launch_behaviour.py)
    @Property(str, notify=changed)
    def afterLaunch(self):
        return self.service.after_launch()

    @afterLaunch.setter
    def afterLaunch(self, v):
        self.service.set_after_launch(v)
        self.changed.emit()

    # QUICK INSTALL: two one-off actions with their own progress text
    quickChanged = Signal()

    @Property(bool, notify=quickChanged)
    def quickBusy(self):
        return any(self.service.quick_state(k)["busy"] for k in self.service.QUICK_KINDS)

    @Property(str, notify=quickChanged)
    def quickModsText(self):
        return self.service.quick_state("mods")["text"]

    @Property(str, notify=quickChanged)
    def quickAddonsText(self):
        return self.service.quick_state("addons")["text"]

    @Slot(str, result=str)
    def quickInstall(self, kind):
        err = self.service.quick_install(kind)
        self.quickChanged.emit()
        return err

    languageChanged = Signal()
    _lang_open = False

    @Property(bool, notify=languageChanged)
    def languagePromptOpen(self):
        return self._lang_open

    @Property("QVariantList", constant=True)
    def languageChoices(self):
        return self.service.language_choices()

    @Slot(result=bool)
    def promptLanguageIfNeeded(self):
        if self.service.needs_language_prompt():
            self._lang_open = True
            self.languageChanged.emit()
        return self._lang_open

    @Slot(str)
    def chooseLanguage(self, code):
        self._lang_open = False
        self.languageChanged.emit()
        self.service.choose_language(code)
        self.changed.emit()
        if self.afterLanguage:
            self.afterLanguage()

    afterLanguage = None

    @Property(bool, constant=True)
    def isWindows(self):
        return platforms.WINDOWS

    @Property(bool, constant=True)
    def hasLauncher(self):
        return self.service.launcher.available()

    @Property("QVariantMap", notify=changed)
    def launcher(self):
        return self.service.launcher.values()

    @Property(str, notify=changed)
    def runnerText(self):
        return self.service.launcher.runner_text()

    @Property(str, notify=changed)
    def envProblems(self):
        return self.service.launcher.env_problems(self.service.launcher.values()["env_vars"])

    @Slot(str, str)
    def setLauncher(self, key, value):
        self.service.launcher.set(key, value)
        self.changed.emit()

    @Slot(result=bool)
    def openLogsFolder(self):
        """Settings -> Troubleshooting: where crash reports are kept."""
        from ..core import crashlog
        d = crashlog.logs_dir()
        if not d or not os.path.isdir(d):
            return False
        try:
            platforms.open_folder(d)
        except OSError:
            return False
        return True

    @Property(int, notify=changed)
    def crashReports(self):
        from ..core import crashlog
        return len(crashlog.list_reports())

    @Slot(result=str)
    def excludeFromDefender(self):
        return self.service.exclude_from_defender()

    @Property(str, notify=changed)
    def gameDir(self):
        return self.service.game_dir()

    @Property(str, notify=changed)
    def language(self):
        return self.service.language_label()

    @Property(str, notify=changed)
    def fontOverride(self):
        return self.service.font_override()

    @Property("QVariantList", notify=changed)
    def monitorChoices(self):
        try:
            return self.service.monitor_choices()
        except Exception:                                               # noqa: BLE001 - never a reason to break Settings
            return []

    @Property(str, notify=changed)
    def gameMonitor(self):
        return self.service.monitor_current()

    @Slot(str)
    def setGameMonitor(self, choice):
        self.service.set_monitor(choice)
        self.changed.emit()

    fontsChanged = Signal()
    _font_busy = ""
    _font_status = ""
    font_opener = None            # tests inject a fake network
    _font_files = {}              # path -> families, for files already registered

    @Property("QVariantList", notify=fontsChanged)
    def fontChoices(self):
        """Every font. A font EqUpdater does not ship (Friz Quadrata, Object Sans) is offered as a download
        until its files are in the fonts folder or the system has it."""
        from PySide6.QtGui import QFontDatabase
        have = set(QFontDatabase.families())
        out = self.service.font_choices()
        for c in out:
            c["installed"] = bool(c["installed"] or c["family"] in have)
        listed = {c["family"] for c in out}
        locked = any(c["locked"] for c in out)
        out += [{"id": OWN_FONT + f, "family": f, "locked": locked, "download": False, "installed": True}
                for f in self._own_fonts() if f not in listed]
        return out

    def _own_fonts(self) -> list:
        """Families of the files in the fonts folder (registering a file twice is harmless but wasteful: once each)."""
        from ..core import fontstore
        folder = fontstore.fonts_dir(self.service.data_dir())
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return []
        downloaded = {os.path.basename(p) for k in fontstore.DOWNLOADS for p in fontstore.font_files(self.service.data_dir(), k)}
        families = set()
        for n in names:
            path = os.path.join(folder, n)
            if n not in downloaded and n.lower().endswith(fontstore.FONT_EXT):     # what EqUpdater fetched is listed once, above
                if path not in self._font_files:
                    self._font_files[path] = fontstore.register([path])
                families.update(self._font_files[path])
        return sorted(families)

    @Slot()
    def rescanFonts(self):
        self.fontsChanged.emit()

    @Slot()
    def openFontsFolder(self):
        from ..core import fontstore
        folder = fontstore.fonts_dir(self.service.data_dir())
        os.makedirs(folder, exist_ok=True)
        desktop.open_url(QUrl.fromLocalFile(folder))

    @Property(str, notify=fontsChanged)
    def fontBusy(self):
        """The id of the font being downloaded, or ''."""
        return self._font_busy

    @Property(str, notify=fontsChanged)
    def fontStatus(self):
        """A short message about the last download (progress, success or why it failed)."""
        return self._font_status

    @Slot(str)
    def downloadFont(self, font_id):
        """Download a font that is not installed, register it, then use it. Does nothing if one is running."""
        from ..core import fontstore
        if self._font_busy or font_id not in fontstore.DOWNLOADS:
            return
        spec = fontstore.DOWNLOADS[font_id]
        self._font_busy = font_id
        self._font_status = tr("Downloading {font}...").format(font=spec["family"])
        self.fontsChanged.emit()

        def done(paths):
            fontstore.register(paths)
            self._font_busy = ""
            self._font_status = tr("{font} installed.").format(font=spec["family"])
            self.service.set_font_override(font_id)
            self.skin.refresh()
            self.fontsChanged.emit()
            self.changed.emit()

        def failed(exc):
            self._font_busy = ""
            msg = str(exc) if isinstance(exc, fontstore.FontError) else tr("Could not download the font.")
            self._font_status = msg
            self.fontsChanged.emit()
        tasks = self.service.tasks
        tasks.submit("font:" + font_id, lambda: self.service.download_font(font_id, self.font_opener),
                     on_done=done, on_error=failed)

    @Property(str, notify=logChanged)
    def sessionLog(self):
        return self.service.session_log()

    @Slot(str)
    def setFontOverride(self, choice):
        self.service.set_font_override(choice)
        self.skin.refresh()
        self.changed.emit()

    @Slot(str, result=str)
    def changeGameDir(self, path):
        err = self.service.change_game_dir(path)
        self.changed.emit()
        return err

    @Slot()
    def openGameDir(self):
        self.service.open_game_dir()

    @Slot()
    def refreshLog(self):
        self.logChanged.emit()


_DIAG_ROLES = ["key", "id", "outcome", "outcomeText", "tone", "when"]


class DiagnosticsBridge(QObject):
    """Game Diagnostics, the folder scan ("Verify game files": read-only) and
    Login Doctor, in one overlay. Opening it never starts the game."""
    changed = Signal()
    openChanged = Signal()

    def __init__(self, service: DiagnosticsService, host: OpsHost, app_bridge):
        super().__init__()
        self.service, self.host, self.app = service, host, app_bridge
        self.lm = KeyedListModel(_DIAG_ROLES)
        self._open, self._view, self._selected = False, "attempt", None
        self._lines: list = []
        self._details: list = []
        self._plan = None
        service.on_change = self._changed

    # -- state ---------------------------------------------------------------
    @Property(bool, notify=openChanged)
    def isOpen(self):
        return self._open

    @Property(str, notify=changed)
    def view(self):
        return self._view

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property("QVariantList", notify=changed)
    def lines(self):
        return [{"text": t, "tone": tone} for t, tone in self._lines]

    @Property("QVariantList", notify=changed)
    def scanDetails(self):
        return [{"text": t, "tone": tone} for t, tone in self._details] if self._view == "scan" else []

    @Property(str, notify=changed)
    def statusText(self):
        return self.service.status

    @Property(bool, notify=changed)
    def scanning(self):
        return self.service.scanning

    @Property(bool, notify=changed)
    def exporting(self):
        return self.service.exporting

    @Property(bool, notify=changed)
    def canLaunch(self):
        return self.host._btn_mode == "play"

    @Property(bool, notify=changed)
    def hasAttempts(self):
        return self.lm.rowCount() > 0

    @Property(bool, notify=changed)
    def hasScan(self):
        return self.service.latest_scan() is not None

    @Property(bool, notify=changed)
    def canRepair(self):
        return self.service.can_repair()

    @Property(str, constant=True)
    def priorityNote(self):
        return self.service.priority_note()

    @Property(str, notify=changed)
    def selectedId(self):
        return self._selected or ""

    def _changed(self):
        self.changed.emit()

    def _refresh_attempts(self):
        self.lm.set_items(self.service.attempts())
        if self._view == "attempt":
            ids = [self.lm.item_at(i)["id"] for i in range(self.lm.rowCount())]
            if self._selected not in ids:
                self._selected = ids[0] if ids else None
            self._lines = (self.service.attempt_detail(self._selected) if ids
                           else [(tr("No launch has been recorded yet."), "dim")])
        self.changed.emit()

    # -- opening ---------------------------------------------------------------
    @Slot(str)
    def openView(self, view):
        self._open, self._view = True, view
        self.openChanged.emit()
        if view in ("overview", "session"):
            self._lines = []
            self.changed.emit()
        elif view == "doctor":
            self._lines = []
            self.service.doctor_run(self._doctor_changed)
        elif view == "scan":
            scan = self.service.latest_scan()
            self._details = scan_details(scan) if scan else []
            self._lines = scan_lines(scan) if scan else [
                (tr("Verify game files"), "head"),
                (tr("Scanning reads every file in the game folder and compares it with the "
                    "client's manifest. Nothing is changed or downloaded."), "dim")]
            self.changed.emit()
        else:
            self._refresh_attempts()

    @Slot()
    def close(self):
        self._open = False
        self.openChanged.emit()

    def refresh_from_disk(self):
        """A watcher noticed a change in a recorded launch."""
        if self._open and self._view == "attempt":
            self._refresh_attempts()

    # -- launches --------------------------------------------------------------------
    @Slot(str)
    def select(self, attempt_id):
        self._selected = attempt_id
        self._view = "attempt"
        self._refresh_attempts()

    @Slot()
    def recheck(self):
        if self._selected:
            self.service.recheck(self._selected, self._refresh_attempts)

    @Slot()
    def launchWithDiagnostics(self):
        if not self.host.dialogs.ask_ok_cancel(tr("Launch with diagnostics"),
                                               self.service.diagnostic_note()):
            return
        self._selected = None
        self.service.launch_diagnostic()

    # -- scan --------------------------------------------------------------------------
    @Slot(bool, bool)
    def startScan(self, deep, include_mpq):
        self._view = "scan"
        if self.service.start_scan(deep, include_mpq, self._scan_done):
            self.changed.emit()

    def _scan_done(self, scan):
        self._view = "scan"
        self._lines, self._details = scan_lines(scan), scan_details(scan)
        self.changed.emit()

    @Slot()
    def cancelScan(self):
        self.service.cancel_scan()

    @Slot()
    def showScan(self):
        scan = self.service.latest_scan()
        if scan:
            self._view = "scan"
            self._lines, self._details = scan_lines(scan), scan_details(scan)
            self.changed.emit()

    # -- export ----------------------------------------------------------------------------
    @Slot(result=str)
    def exportDefaultName(self):
        return f"EqUpdater-support-{self._selected or 'report'}.zip"

    @Slot(result=bool)
    def confirmExport(self):
        if not self._selected:
            return False
        text, self._plan = self.service.export_preview(self._selected)
        return bool(self.host.dialogs.ask_ok_cancel(tr("Export support ZIP"), text))

    @Slot(str)
    def exportTo(self, dest):
        if self._plan and dest:
            self.service.export(self._plan, dest, self._changed)

    # -- Login Doctor ---------------------------------------------------------------------------
    def _doctor_changed(self):
        self._lines = self.service.doctor_lines()
        self.changed.emit()

    @Slot()
    def doctorAgain(self):
        self._view = "doctor"
        self.service.doctor_run(self._doctor_changed)

    @Slot()
    def repairLogin(self):
        if self.service.doctor["running"] or not self.service.repair_plan():
            self.service.doctor_run(self._doctor_changed)
            return
        if not self.host.dialogs.ask_yes_no(tr("Repair login configuration"),
                                            self.service.repair_text()):
            return
        err = self.service.repair()
        if err:
            self.host.dialogs.error(tr("Repair login configuration"), err)
        self.service.doctor_run(self._doctor_changed)


class CustomBridge(QObject):
    """The "add custom git mod / addon" dialog. Nothing is installed until the
    player has confirmed the warning (a blocking question on the GUI thread)."""
    changed = Signal()
    openChanged = Signal()

    def __init__(self, service: CustomSourceService, host: OpsHost):
        super().__init__()
        self.service, self.host = service, host
        self._open, self._kind, self._choice, self._addon_msg = False, "mod", "", ("", "dim")
        service.on_change = self.changed.emit

    @Property(bool, notify=openChanged)
    def isOpen(self):
        return self._open

    @Property(str, notify=openChanged)
    def kind(self):
        return self._kind

    @Property(str, notify=changed)
    def statusText(self):
        return self.service.status[0] if self._kind == "mod" else self._addon_msg[0]

    @Property(str, notify=changed)
    def statusTone(self):
        return self.service.status[1] if self._kind == "mod" else self._addon_msg[1]

    @Property("QStringList", notify=changed)
    def choices(self):
        return list(self.service.choices)

    @Property(str, notify=changed)
    def choice(self):
        return self._choice

    @Property(bool, notify=changed)
    def found(self):
        return bool(self.service.src)

    @Property(bool, notify=changed)
    def busy(self):
        return self.service.busy

    @Property(str, constant=True)
    def hosts(self):
        return self.service.addon_hosts()

    @Slot(str)
    def open(self, kind):
        self.service.reset()
        self._kind, self._choice, self._addon_msg, self._open = kind, "", ("", "dim"), True
        self.openChanged.emit()
        self.changed.emit()

    @Slot()
    def close(self):
        self._open = False
        self.openChanged.emit()

    @Slot(str)
    def linkChanged(self, text):
        if self._kind == "addon":
            self._addon_msg = self.service.check_addon(text)
        else:
            self._choice = ""
            self.service.link_changed()
        self.changed.emit()

    @Slot(str)
    def choose(self, name):
        self._choice = name
        self.changed.emit()

    @Slot(str)
    def submit(self, link):
        """The one button (Add Mod): look the link up, then add the file. A release with several files waits for
        the player to choose one and press it again."""
        if self._kind == "addon":
            err = self.service.install_addon(link)
            if err:
                self._addon_msg = (err, "err")
                self.changed.emit()
            else:
                self.close()
            return
        if not self.service.src:
            self.service.find(link, then=self._add_chosen)
            return
        self._add_chosen()

    def _add_chosen(self):
        name = self._choice or (self.service.choices[0] if self.service.choices else "")
        self.service.prepare(name, self._confirm)

    def _confirm(self, warning, plan):
        if not self.host.dialogs.ask_yes_no(tr("Install {name}?", name=plan["name"]), warning):
            return
        if self.service.add(plan):
            self.close()

    @Slot(str)
    def remove(self, mod_id):
        q = self.service.remove_text(mod_id)
        if q and self.host.dialogs.ask_yes_no(*q):
            self.service.remove(mod_id)


class SetupBridge(QObject):
    """"Find or add your game": folders already on this computer, or a ZIP/TAR
    the player downloaded. Never downloads the game."""
    changed = Signal()
    openChanged = Signal()

    def __init__(self, service: SetupService, app_bridge):
        super().__init__()
        self.service, self.app = service, app_bridge
        self._open, self._archive = False, ""
        service.on_change = self.changed.emit

    @Property(bool, notify=openChanged)
    def isOpen(self):
        return self._open

    @Property("QVariantList", notify=changed)
    def candidates(self):
        states = clients.active().ops.STATE_NAMES
        return [{**c, "sourceText": tr(I.SOURCE_NAMES.get(c["source"], c["source"])),
                 "stateText": tr(states.get(c["state"], c["state"])),
                 "evidenceText": "; ".join(c["evidence"])}
                for c in self.service.candidates]

    @Property(str, notify=changed)
    def statusText(self):
        return self.service.status[0]

    @Property(str, notify=changed)
    def statusTone(self):
        return self.service.status[1]

    @Property(bool, notify=changed)
    def scanning(self):
        return self.service.scanning

    @Property(bool, notify=changed)
    def extracting(self):
        return self.service.extracting

    @Property(float, notify=changed)
    def progress(self):
        return self.service.progress

    @Property(str, notify=changed)
    def archive(self):
        return self._archive

    @Property(bool, notify=changed)
    def archiveOk(self):
        return bool(self._archive and self.service.plan)

    @Slot()
    def open(self):
        self._open = True
        self.openChanged.emit()
        self.service.scan()

    @Slot()
    def close(self):
        if self.service.extracting:
            return
        self.service.host.settings.set("setup_seen", True)
        self._open = False
        self.openChanged.emit()

    @Slot()
    def rescan(self):
        self.service.scan()

    @Slot(str)
    def use(self, path):
        if not self.service.use(path):
            self.close()

    @Slot(str)
    def pickArchive(self, path):
        self._archive = path
        self.service.inspect_archive(path)
        self.changed.emit()

    @Slot(str)
    def extractTo(self, dest):
        if self._archive and dest:
            self.service.extract(self._archive, dest, self._extracted)

    def _extracted(self, path):
        self.use(path)

    @Slot()
    def cancel(self):
        self.service.cancel()


def make_host(settings, dialogs_bridge: DialogBridge, app_bridge, dispatcher):
    """The OpsHost wired to Qt: GUI-thread scheduling, events, dialogs.

    Everything that touches a Qt object runs on the GUI thread: events and
    status text raised from a worker are posted there, in order."""
    def schedule(ms, fn, *args):
        if fn is None:
            return
        call = (lambda: fn(*args))
        if ms and ms > 0:
            dispatcher.post(lambda: QTimer.singleShot(int(ms), call))
        else:
            dispatcher.post(call)

    holder = {}

    gui = QCoreApplication.instance().thread()

    def events(name, **kw):
        if name == "quit_requested":                       # the elevated copy has started: close this one
            dispatcher.post(lambda: QCoreApplication.instance().quit())
            return
        h = holder.get("handler")
        if not h:
            return
        if QThread.currentThread() is gui:
            h(name, kw)
        else:
            dispatcher.post(lambda: h(name, kw))

    host = clients.active().ops.host_class()(settings, schedule=schedule, events=events,
                   dialogs=QtDialogs(dialogs_bridge))
    def set_status(v):
        if QThread.currentThread() is gui:
            app_bridge.setStatus(v, False)
        else:
            dispatcher.post(lambda: app_bridge.setStatus(v, False))
    host._status_var.set = set_status
    return host, holder
