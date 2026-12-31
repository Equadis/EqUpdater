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
    // Nothing under the layer is clicked, hovered or scrolled. Two ways in, two locks:
    //  - a press on an empty part of the window reaches the MouseArea, which accepts it, and it ends there;
    //  - a press on a button of the window is taken by the button's TapHandler. Qt then skips the MouseArea and goes on to
    //    every other *handler* under the pointer: the tab or friend straight behind the button was clicked as well. The
    //    TapHandler here comes before those and takes the press for itself alone (ReleaseWithinBounds), so they never get
    //    it; the button keeps its own. It never takes a press from an item (a text field, a scroll bar).
    TapHandler {
        acceptedButtons: Qt.AllButtons
        gesturePolicy: TapHandler.ReleaseWithinBounds
        grabPermissions: PointerHandler.ApprovesTakeOverByAnything
    }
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
