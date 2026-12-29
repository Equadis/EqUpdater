"""The switch between the game clients, and what the interface may show for the one in use (core/clients.py)."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..core import clients
from ..i18n import tr


class ClientBridge(QObject):
    """``gameClient`` in QML. The client is fixed for the life of the window: choosing the other one saves the choice and starts
    EqUpdater again, so nothing here ever changes while it is on screen (hence ``constant``)."""
    refused = Signal()                       # the choice did not happen: the switch shows the client in use again

    def __init__(self, settings, data_dir: str, busy, tell, restart):
        """``busy()``: is something being written right now? ``tell(title, body)``: say it to the player. ``restart()``."""
        super().__init__()
        self.settings, self.data_dir = settings, data_dir
        self.busy, self.tell, self.restart = busy, tell, restart

    @Property(str, constant=True)
    def current(self):
        return clients.active().id

    @Property("QVariantList", constant=True)
    def choices(self):
        return [{"id": c.id, "label": c.label} for c in clients.ALL]

    @Property(str, constant=True)
    def folderExample(self):
        return clients.active().ops.FOLDER_EXAMPLE

    @Slot(str, result=bool)
    def has(self, feature):
        return clients.active().has(feature)

    @Slot(str)
    def choose(self, client_id):
        if client_id == self.current or client_id not in [c.id for c in clients.ALL]:
            return
        if self.busy():
            self.refused.emit()
            self.tell(tr("Cannot switch now"), tr("Something is still being installed or updated. Switch when it has finished."))
            return
        self.settings.set(clients.SETTING, client_id)
        self.settings.flush()
        if clients.saved_id(self.data_dir) != client_id:                  # nothing to restart into: say so instead of coming back unchanged
            self.settings.set(clients.SETTING, self.current)
            self.refused.emit()
            self.tell(tr("Cannot switch now"), tr("The choice could not be saved. Check that the disk is not full."))
            return
        self.restart()
