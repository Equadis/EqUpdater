import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Every window of the launcher: a rounded panel in the middle, its head (SkinWindowHead), what it holds, and its buttons at the bottom.
// It is as tall as its content and never taller than the launcher: then the content scrolls and the buttons stay in view.
// Children go into a column. `footer` buttons sit at the right, the main one first in the list and outermost on screen.
SkinPanel {
    id: root
    kind: "dialog"
    property alias title: head.title
    property alias glyph: head.glyph
    property alias closable: head.closable
    property alias closeEnabled: head.closeEnabled
    property alias closeName: head.closeName
    property real maxWidth: 640
    property real maxHeight: 10000
    property real spacing: 12
    default property alias body: column.data
    property alias footer: foot.data
    property alias flickable: scroller
    signal closeRequested()

    readonly property bool scrolls: scroller.contentHeight > scroller.height + 0.5
    readonly property real footSpace: foot.implicitHeight > 0 ? foot.implicitHeight + 18 : 0
    readonly property real wanted: padTop + head.height + 14 + column.implicitHeight + footSpace + padBottom
    width: Math.min(maxWidth, parent.width - 40)
    height: Math.min(wanted, maxHeight, parent.height - 40)
    anchors.centerIn: parent
    scale: parent && parent.rise !== undefined ? parent.rise : 1          // (SkinOverlay)
    TapHandler { }                                                // a click in the window is not a click on what lies behind it

    SkinWindowHead { id: head; anchors { left: parent.left; right: parent.right; top: parent.top }
                     onCloseRequested: root.closeRequested() }
    // the control the keyboard moves to comes into view
    readonly property Item focused: Window.activeFocusItem
    onFocusedChanged: {
        if (!scrolls || !focused) return
        for (var p = focused; p && p !== column; p = p.parent) {}
        if (!p) return
        var top = focused.mapToItem(column, 0, 0).y, low = top + focused.height
        if (top < scroller.contentY) scroller.contentY = Math.max(0, top - 24)
        else if (low > scroller.contentY + scroller.height) scroller.contentY = Math.min(scroller.contentHeight - scroller.height, low + 24 - scroller.height)
    }
    Flickable {
        id: scroller
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 14; bottom: parent.bottom; bottomMargin: root.footSpace }
        clip: true
        contentWidth: width
        contentHeight: column.implicitHeight
        interactive: root.scrolls
        boundsBehavior: Flickable.StopAtBounds
        C.ScrollBar.vertical: SkinScrollBar {}
        Column { id: column; width: scroller.width - (root.scrolls ? 16 : 0); spacing: root.spacing }
    }
    Flow {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        layoutDirection: Qt.RightToLeft
        spacing: 10
    }
}
