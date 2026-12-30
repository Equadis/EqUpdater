"""The switch between the game clients, and what the interface may show for the one in use (core/clients.py)."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from ..core import clients
from ..i18n import tr


class ClientBridge(QObject):
    """``gameClient`` in QML. The client is fixed for the life of the window (hence ``constant``): choosing the other one asks, saves
    the choice and starts EqUpdater again. Only ``selected`` moves, once the choice is safely saved."""
    refused = Signal()                       # the choice did not happen: the switch shows the client in use again
    selectedChanged = Signal()

    def __init__(self, settings, data_dir: str, busy, tell, confirm, restart):
        """``busy()``: is something being written right now? ``tell(title, body)``: say it to the player. ``confirm(title, body,
        action)``: ask, with ``action`` on the button that does it. ``restart(text)``: with these words on screen meanwhile."""
        super().__init__()
        self.settings, self.data_dir = settings, data_dir
        self.busy, self.tell, self.confirm, self.restart = busy, tell, confirm, restart
        self._selected = clients.active().id

    @Property(str, constant=True)
    def current(self):
        return clients.active().id

    @Property(str, notify=selectedChanged)
    def selected(self):
        """What the switch shows: the client in use, then the one EqUpdater is restarting into."""
        return self._selected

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
        if client_id == self.current or client_id not in [c.id for c in clients.ALL] or self._selected != self.current:
            return
        if self._writing():
            return
        name = clients.get(client_id).label
        if not self.confirm(tr("Switch to {client}?", client=name),
                            tr("EqUpdater restarts for {client}. Your {current} folder, addons and settings stay as they are.",
                               client=name, current=clients.active().label), tr("Switch to {client}", client=name)):
            self.refused.emit()
            return
        if self._writing():                                               # something may have started while the question was open
            return
        self.settings.set(clients.SETTING, client_id)
        self.settings.flush()
        if clients.saved_id(self.data_dir) != client_id:                  # nothing to restart into: say so instead of coming back unchanged
            self.settings.set(clients.SETTING, self.current)
            self.refused.emit()
            self.tell(tr("Cannot switch now"), tr("The choice could not be saved. Check that the disk is not full."))
            return
        self._selected = client_id
        self.selectedChanged.emit()
        self.restart(tr("Switching to {client}…", client=name))

    def _writing(self) -> bool:
        if not self.busy():
            return False
        self.refused.emit()
        self.tell(tr("Cannot switch now"), tr("Something is still being installed or updated. Switch when it has finished."))
        return True
