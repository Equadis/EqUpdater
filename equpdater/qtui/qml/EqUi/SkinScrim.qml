import QtQuick
import EqUi

// The dim layer behind a window. `dismissed` is a click that really landed outside `box`.
Rectangle {
    id: root
    property Item box: null
    readonly property bool blocksScroll: true              // Ctrl + wheel moves nothing behind it (qtui/fastscroll.py)
    signal dismissed()
    anchors.fill: parent
    color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
    // Nothing under the layer is clicked, hovered or scrolled. It takes an item that accepts the event to stop it: a pointer
    // handler (a TapHandler, in the window or here) lets it go on to whatever lies behind.
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        hoverEnabled: true
        cursorShape: Qt.ArrowCursor
        onWheel: function (wheel) { wheel.accepted = true }
        // a click in the window reaches here too (its own handler does not stop it), so where it landed is what tells
        onClicked: function (mouse) {
            if (!root.box || mouse.button !== Qt.LeftButton) return
            var l = root.box.mapFromItem(this, mouse.x, mouse.y)
            if (l.x < 0 || l.y < 0 || l.x > root.box.width || l.y > root.box.height) root.dismissed()
        }
    }
}
