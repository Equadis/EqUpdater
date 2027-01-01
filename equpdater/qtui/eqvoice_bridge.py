"""The microphone button beside PLAY: ``core/eqvoice`` for QML."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..core.eqvoice import STARTS_WITH_GAME, EqVoice
from ..i18n import tr


class EqVoiceBridge(QObject):
    changed = Signal()

    def __init__(self, service: EqVoice, classic: bool, app_bridge):
        super().__init__()
        self.service, self.classic, self.app = service, classic, app_bridge
        service.on_change = self.changed.emit

    @Property(bool, constant=True)
    def available(self):
        """For either client, on Windows (elsewhere it is not in the registry)."""
        return (self.classic or self.service.forever) and self.service.mod is not None

    @Property(bool, notify=changed)
    def installed(self):
        return self.service.installed

    @Property(bool, notify=changed)
    def update(self):
        return self.service.update and not self.service.installing

    @Property(bool, notify=changed)
    def installing(self):
        return self.service.installing

    @Property(bool, notify=changed)
    def failed(self):
        return bool(self.service.error) and not self.service.installing

    @Property(str, notify=changed)
    def tip(self):
        s = self.service
        if s.installing:
            return tr("Installing {name}…", name="EqVoice")
        lines = []
        if s.error:
            lines.append(tr(s.error))
        if s.installed:
            if s.update:
                lines.append(tr("A new version of EqVoice is available."))
            lines.append(tr("Proximity voice chat enabled"))
            lines.append(tr(STARTS_WITH_GAME) if s.forever else tr("Type /vc in-game to open the UI."))
        else:
            lines.append(tr("Proximity voice chat disabled - EqVoice is not installed. Click to download and install."))
        return "\n".join(lines)

    @Property("QVariantList", notify=changed)
    def entries(self):
        s = self.service
        page = {"id": "page", "glyph": "globe", "label": tr("Project page")}
        if not s.installed:
            return [{"id": "install", "glyph": "download", "label": tr("Install")}, page]
        out = []                                                      # no "Start": it starts with the game
        if s.update:
            out.append({"id": "update", "glyph": "download", "label": tr("Update")})
        elif not s.managed:
            out.append({"id": "manage", "glyph": "check", "label": tr("Manage")})
        return out + [page, {"separator": True}, {"id": "uninstall", "glyph": "trash", "label": tr("Uninstall"), "tone": "danger"}]

    @Slot()
    def refresh(self):
        if self.available:
            self.service.refresh()

    @Slot(str)
    def choose(self, action):
        if action == "page":
            self.app.openUrl(self.service.mod["repo_url"])
        else:
            self.service.choose(action)
