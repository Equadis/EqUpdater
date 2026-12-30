import QtQuick
import EqUi

// How far something is: a pill that fills up. `percent` writes the number large above it.
Item {
    id: root
    property real value: 0          // 0..1
    property bool indeterminate: false
    property bool percent: false
    property real barHeight: 18
    readonly property var spec: Style.theme.components["progress"]
    readonly property color fillColour: Style.pick(spec.colors, "selected", "#fa0")
    readonly property bool numbered: percent && !indeterminate
    implicitHeight: barHeight + (numbered ? number.implicitHeight + 4 : 0)
    Accessible.role: Accessible.ProgressBar
    Text {
        id: number
        objectName: "progressPercent"
        visible: root.numbered
        anchors.horizontalCenter: parent.horizontalCenter
        text: Math.floor(Math.max(0, Math.min(1, root.value)) * 100 + 1e-6) + "%"
        color: root.fillColour
        font { family: Style.theme.fonts.title.family; pixelSize: 44; bold: true }
        renderType: Text.QtRendering
    }
    Rectangle {
        id: track
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: root.barHeight
        radius: Style.round(root.spec.radius, width, height)
        color: Style.pick(root.spec.colors, "normal", "#222")
        border.color: Style.pick(root.spec.borderColors, "normal", "transparent")
        border.width: 1
        Rectangle {
            id: fill
            readonly property real room: track.width - 6
            x: 3; y: 3; height: parent.height - 6
            visible: root.indeterminate || root.value > 0
            width: root.indeterminate ? room * 0.3 : Math.max(height, room * Math.min(1, root.value))
            radius: Style.round(root.spec.radius, width, height)
            color: root.fillColour
        }
        // only animates while indeterminate: no idle rendering otherwise
        SequentialAnimation {
            running: root.indeterminate && root.visible
            loops: Animation.Infinite
            onRunningChanged: if (!running) fill.x = 3
            NumberAnimation { target: fill; property: "x"; from: 3; to: 3 + fill.room * 0.7; duration: 900; easing.type: Easing.InOutQuad }
            NumberAnimation { target: fill; property: "x"; to: 3; duration: 900; easing.type: Easing.InOutQuad }
        }
    }
}
