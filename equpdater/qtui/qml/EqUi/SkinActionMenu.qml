import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// A skinned popup of plain actions (the account menu, the status menu, a friend's context menu).
// entries: [{id, label, glyph?, checked?, enabled?, separator?, heading?, tone?, dot?}]  (dot: a colour, drawn before the label)
//
// Opened from a button it behaves as the one shared drop-down (like SkinSelect):
//   toggleFrom(button): the button opens it, the same button closes it, a press anywhere else, Escape or a
//   choice closes it, opening another menu or select closes this one, it opens downwards or upwards (more
//   room), is never taller than the window allows, scrolls inside when the entries do not fit, and follows
//   window resizes. The popup is a child of the button and closes on a press outside that button, so the
//   press that starts a click on the button never closes the menu before the click toggles it: no timers.
// A context menu (the friend menu) opens at the pointer with open() and sets x and y itself.
SkinPopup {
    id: root
    property var entries: []
    property Item anchorItem: null           // set by toggleFrom
    property real alignOffset: 0             // shift of the menu's left edge from the button's left edge
    property bool alignRight: false          // line the right edges up instead (the account chip)
    signal chosen(string id)
    readonly property var spec: Style.theme.components["menu"]
    readonly property bool openUp: anchorItem !== null && y < 0
    padding: spec.padding[0]
    closePolicy: anchorItem ? (C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutsideParent)
                            : (C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutside)
    modal: false
    focus: true
    function toggleFrom(item) {
        if (showing && anchorItem === item) { close(); return }
        if (Style.openSelect && Style.openSelect !== root) Style.openSelect.close()
        anchorItem = item
        parent = item
        place()
        open()
    }
    // Side with more room, height that fits it, kept inside the window, in the button's coordinates.
    function place() {
        var ov = C.Overlay.overlay
        if (!ov || !anchorItem) return
        var top = anchorItem.mapToItem(ov, 0, 0).y
        var margin = 8, gap = 4
        var below = ov.height - (top + anchorItem.height) - gap - margin
        var above = top - gap - margin
        var natural = col.implicitHeight + topPadding + bottomPadding
        var up = natural > below && above > below
        var room = Math.max(60, up ? above : below)
        height = Math.min(natural, room)
        var w = Math.max(col.implicitWidth + leftPadding + rightPadding, 190)
        width = w
        var left = anchorItem.mapToItem(ov, 0, 0).x + (alignRight ? anchorItem.width - w : 0) + alignOffset
        left = Math.max(6, Math.min(left, ov.width - w - 6))
        x = left - anchorItem.mapToItem(ov, 0, 0).x
        y = up ? -height - gap : anchorItem.height + gap
        // whatever the room, the menu stays inside the window (a very short window scrolls it inside)
        height = Math.min(height, Math.max(40, ov.height - 2 * margin))
        var gy = top + y
        if (gy + height > ov.height - margin) y = ov.height - margin - height - top
        if (top + y < margin) y = margin - top
    }
    onShowingChanged: if (showing) Style.openSelect = root
    onClosed: if (Style.openSelect === root) Style.openSelect = null
    Connections {
        target: C.Overlay.overlay
        enabled: root.showing && root.anchorItem !== null
        function onHeightChanged() { Qt.callLater(root.place) }
        function onWidthChanged() { Qt.callLater(root.place) }
    }
    Timer { interval: 100; repeat: true; running: root.showing && root.anchorItem !== null; onTriggered: root.place() }
    background: Rectangle {
        color: Style.pick(root.spec.colors, "normal", "#222")
        border.color: Style.pick(root.spec.borderColors, "normal", "#444")
        border.width: root.spec.borderWidth
        radius: root.spec.radius
    }
    contentItem: Flickable {
        id: scroller
        clip: true
        contentWidth: col.implicitWidth
        contentHeight: col.implicitHeight
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds
        implicitWidth: col.implicitWidth
        implicitHeight: col.implicitHeight
        C.ScrollBar.vertical: SkinScrollBar {}
        Column {
        id: col
        spacing: 0
        Repeater {
            model: root.entries
            delegate: Item {
                width: Math.max(190, implicitWidth)
                implicitWidth: label.implicitWidth + 36 + (modelData.dot ? 18 : 0) + (modelData.glyph ? 28 : 0) + (modelData.checked !== undefined ? 22 : 0)
                implicitHeight: modelData.separator ? 7 : Style.theme.components["menu.item"].minHeight
                readonly property bool actionable: !modelData.separator && !modelData.heading && modelData.enabled !== false
                Rectangle {
                    visible: modelData.separator === true
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
                    height: 1
                    color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444")
                }
                Rectangle {
                    anchors.fill: parent
                    visible: parent.actionable
                    color: Style.pick(Style.theme.components["menu.item"].colors, ma.containsMouse ? "hover" : "normal", "transparent")
                    radius: Style.theme.components["menu.item"].radius
                }
                Rectangle {
                    visible: !!modelData.dot
                    x: 12; width: 10; height: 10; radius: 5
                    anchors.verticalCenter: parent.verticalCenter
                    color: modelData.dot || "transparent"
                }
                SkinGlyph { visible: !!modelData.glyph; kind: modelData.glyph || "folder"; size: 18; x: 12; color: label.color
                            anchors.verticalCenter: parent.verticalCenter }
                SkinText {
                    id: label
                    visible: !modelData.separator
                    x: modelData.dot ? 30 : modelData.glyph ? 40 : 12
                    anchors.verticalCenter: parent.verticalCenter
                    kind: modelData.heading ? "text.dim" : modelData.tone === "danger" ? "text.error"
                          : modelData.enabled === false ? "text.dim" : "text.body"
                    text: modelData.label || ""
                }
                SkinText {                                   // the selected row's tick: on the far right, the dot stays on the left
                    objectName: "menuTick"
                    visible: modelData.checked === true
                    anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                    kind: "text.body"
                    text: "✓"
                }
                MouseArea {
                    id: ma
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: parent.actionable
                    onClicked: { var id = modelData.id; root.close(); root.chosen(id) }
                }
            }
        }
        }
    }
}