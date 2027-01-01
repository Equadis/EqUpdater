"""Ctrl + mouse wheel scrolls five times as far as the wheel alone, in every list of the window.

A Flickable ignores a wheel event with a modifier and its own wheel movement does not grow in proportion to the event, so the
list under the pointer is moved directly: five of the steps one notch makes."""

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

FACTOR = 5
_PER_LINE = 24                               # pixels a Flickable moves for each of the system's wheel lines


def _find(item, point):
    """The topmost scrollable list under ``point`` (scene coordinates): ``(list, covered)``. ``covered`` says that an overlay
    is there, so nothing behind it may move."""
    if not item.isVisible() or not item.isEnabled():
        return None, False
    inside = item.contains(item.mapFromScene(point))
    if item.clip() and not inside:
        return None, False
    children = sorted(item.childItems(), key=lambda c: c.z())                   # stable: equal z keeps paint order
    for child in reversed(children):
        found, covered = _find(child, point)
        if found is not None or covered:
            return found, covered
    if inside and item.inherits("QQuickFlickable") and (item.property("contentHeight") or 0) > item.height() + 0.5:
        return item, False
    return None, inside and bool(item.property("blocksScroll"))


class FastScroll(QObject):
    def eventFilter(self, obj, event):
        if (event.type() != QEvent.Type.Wheel or not isinstance(obj, QQuickWindow)
                or not event.modifiers() & Qt.KeyboardModifier.ControlModifier or not event.angleDelta().y()):
            return False
        target, _covered = _find(obj.contentItem(), QPointF(event.position()))
        if target is None:
            return False
        step = QGuiApplication.styleHints().wheelScrollLines() * _PER_LINE * FACTOR * event.angleDelta().y() / 120
        low = target.property("originY") or 0.0
        high = low + target.property("contentHeight") - target.height()
        target.setProperty("contentY", min(high, max(low, target.property("contentY") - step)))
        return True
