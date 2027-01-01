"""Cloud sync for QML: the Settings section and the restore preview (``core/cloudsync_service``)."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..core import cloudsync as S
from ..core.cloudsync_service import CloudSyncService
from ..core.fontstore import DOWNLOADS
from ..i18n import N_, tr
from .models import KeyedListModel

_QML_TEXT = (N_("CLOUD SYNC"), N_("Use cloud sync"), N_("Upload to cloud"), N_("Download to this PC"), N_("Delete from cloud"), N_("Game settings of"),
             N_("DOWNLOAD TO THIS PC"), N_("Download"),
             N_("Only ticked items change. Nothing is removed. Game settings replace the ones here, and your settings are backed up first."))
_TITLES = {"addons": N_("Addons"), "mods": N_("Mods"), "mpqs": N_("MPQ"), "prefs": N_("Preferences"), "tweaks": N_("Tweaks"), "game": N_("Game settings")}
_ROLES = ["key", "kind", "title", "name", "detail", "note", "can", "chosen", "state"]


def pref_setter(settings_bridge, general, chat, splash, mpq):
    """``set(key, value)`` for every preference in ``cloudsync.PREFS``, each through the control that sets it by hand."""
    def font(value):
        ready = next((c["installed"] for c in general.fontChoices if c["id"] == value), False)
        if value in DOWNLOADS and not ready:
            general.downloadFont(value)
        else:
            general.setFontOverride(value)
    setters = {
        "skin": settings_bridge.setSkin,
        "font_override": font,
        "animated_background": lambda v: setattr(settings_bridge, "animatedBackground", v),
        "pause_when_unfocused": lambda v: setattr(settings_bridge, "pauseWhenUnfocused", v),
        "time_format": chat.setTimeFormat,
        "discord_share": lambda v: setattr(general, "discordShare", v),
        "after_game_start": lambda v: setattr(general, "afterLaunch", v),
        "clear_wdb_on_launch": lambda v: setattr(general, "clearWdb", v),
        "ignore_speech": lambda v: setattr(mpq, "ignoreSpeech", v),
        "custom_splash": splash.setOn,
    }
    return lambda key, value: setters[key](value)


class CloudSyncBridge(QObject):
    changed = Signal()

    def __init__(self, service: CloudSyncService):
        super().__init__()
        self.service = service
        self.lm = KeyedListModel(_ROLES)
        service.on_change = self._changed

    def _changed(self):
        self.lm.set_items(self._rows())
        self.changed.emit()

    def _rows(self) -> list:
        s, rows = self.service, []
        blank = dict.fromkeys(_ROLES, "")
        for section, title in _TITLES.items():
            items = [i for i in s.items if i.section == section]
            if items:
                rows.append({**blank, "key": section, "kind": "header", "title": tr(title), "can": False, "chosen": False})
            for i in items:
                problem = s.results.get(i.key)
                rows.append({**blank, "key": i.key, "kind": "item", "name": i.name, "detail": i.detail, "note": problem or i.note,
                             "can": i.action != S.SKIP, "chosen": i.key in s.chosen,
                             "state": "" if problem is None else "err" if problem else "ok"})
        return rows

    @Property(QObject, constant=True)
    def model(self):
        return self.lm

    @Property(bool, notify=changed)
    def enabled(self):
        return self.service.enabled

    @enabled.setter
    def enabled(self, on):
        self.service.set_enabled(on)

    @Property("QVariantList", notify=changed)
    def characters(self):
        out = []
        for who in self.service.characters:
            account, realm, name = who.split("/")
            out.append({"id": who, "label": f"{name} · {realm} ({account})"})
        return out

    @Property(str, notify=changed)
    def character(self):
        return self.service.character

    @Slot(str)
    def chooseCharacter(self, who):
        self.service.set_character(who)

    @Property(bool, notify=changed)
    def ready(self):
        """Whether the buttons can be pressed."""
        return self.service.signed_in and not self.service.busy

    @Property(bool, notify=changed)
    def restoring(self):
        return self.service.busy == "restore"

    @Property(bool, notify=changed)
    def canRestore(self):
        return bool(self.service.chosen) and not self.service.busy and not self.service.finished

    @Property(bool, notify=changed)
    def finished(self):
        return self.service.finished

    @Property(str, notify=changed)
    def message(self):
        return self.service.message if self.service.signed_in or self.service.message else tr("Sign in to use cloud sync.")

    @Property(str, notify=changed)
    def tone(self):
        return self.service.tone

    @Property(bool, notify=changed)
    def isOpen(self):
        return self.service.open

    @Slot()
    def backUp(self):
        self.service.back_up()

    @Slot()
    def preview(self):
        self.service.preview()

    @Slot()
    def deleteCopy(self):
        self.service.delete()

    @Slot(str)
    def toggle(self, key):
        self.service.toggle(key)

    @Slot()
    def restore(self):
        self.service.restore()

    @Slot()
    def close(self):
        self.service.close()
