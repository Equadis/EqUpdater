"""The microphone button beside PLAY: ``core/eqvoice`` for QML."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..core.eqvoice import EqVoice
from ..i18n import tr


class EqVoiceBridge(QObject):
    changed = Signal()

    def __init__(self, service: EqVoice, classic: bool, app_bridge):
        super().__init__()
        self.service, self.classic, self.app = service, classic, app_bridge
        service.on_change = self.changed.emit

    @Property(bool, constant=True)
    def available(self):
        """Only for the 1.12 client, and only on Windows (elsewhere it is not in the registry)."""
        return self.classic and self.service.mod is not None

    @Property(bool, notify=changed)
    def installed(self):
        return self.service.installed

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
            lines += [tr("EqVoice starts and stops with the game."), tr("Click to start it now. Right-click for more.")]
        else:
            lines.append(tr("EqVoice: talk to players near you in the game. Click to install and start it."))
            if s.missing:
                lines.append(tr("Also installs what it needs: {mods}", mods=", ".join(s.missing)))
        return "\n".join(lines)

    @Property("QVariantList", notify=changed)
    def entries(self):
        s = self.service
        page = {"id": "page", "glyph": "globe", "label": tr("Project page")}
        if not s.installed:
            return [{"id": "install", "glyph": "download", "label": tr("Install")}, page]
        out = [{"id": "start", "glyph": "play", "label": tr("Start")}]
        if s.update:
            out.append({"id": "update", "glyph": "download", "label": tr("Update")})
        elif not s.managed:
            out.append({"id": "manage", "glyph": "check", "label": tr("Manage")})
        return out + [page, {"separator": True}, {"id": "uninstall", "glyph": "trash", "label": tr("Uninstall"), "tone": "danger"}]

    @Slot()
    def refresh(self):
        if self.available:
            self.service.refresh()

    @Slot()
    def click(self):
        self.service.click()

    @Slot(str)
    def choose(self, action):
        if action == "page":
            self.app.openUrl(self.service.mod["repo_url"])
        else:
            self.service.choose(action)
