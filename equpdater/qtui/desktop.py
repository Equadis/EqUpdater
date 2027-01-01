"""Handing links and folders to the player's desktop."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


def open_url(url: QUrl) -> None:
    """Open a web page, or a folder's file:// address.

    On Linux Qt would start xdg-open with EqUpdater's own environment, so a browser or file manager would load the
    AppImage's libraries and Qt plugins instead of the system's."""
    from .. import platforms
    if platforms.LINUX:
        try:
            platforms.spawn_detached(["xdg-open", url.toString(QUrl.ComponentFormattingOption.FullyEncoded)])
            return
        except OSError:
            pass                        # no xdg-open: Qt looks for a browser itself
    QDesktopServices.openUrl(url)
