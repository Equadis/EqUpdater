import QtQuick
import EqUi

// The dim layer behind a window. `dismissed` is a click that really landed outside `box`: a handler here also sees clicks inside the
// window (the window's own handler does not stop the ones below it), and a control rebuilt by its own click lets its click through.
Rectangle {
    id: root
    property Item box: null
    readonly property bool blocksScroll: true              // Ctrl + wheel moves nothing behind it (qtui/fastscroll.py)
    signal dismissed()
    anchors.fill: parent
    color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
    HoverHandler { cursorShape: Qt.ArrowCursor }          // not the hand of whatever lies under the dim layer
    TapHandler {
        onTapped: function (ep) {
            if (!root.box) return
            var l = root.box.mapFromItem(null, ep.scenePosition.x, ep.scenePosition.y)
            if (l.x < 0 || l.y < 0 || l.x > root.box.width || l.y > root.box.height) root.dismissed()
        }
    }
}
