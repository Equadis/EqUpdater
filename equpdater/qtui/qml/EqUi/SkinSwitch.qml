import QtQuick
import EqUi

// On or off, at a glance: the thumb is at the right and the track is filled, or neither. Only the picture: the row it is in
// (SkinSwitchRow) takes the click and the keyboard.
Rectangle {
    id: root
    property bool on: false
    property bool hovered: false
    readonly property var spec: Style.theme.components["checkbox"]
    readonly property color mark: Style.pick(spec.colors, "selected", "#fff")
    implicitWidth: 42
    implicitHeight: 24
    radius: height / 2
    color: on ? mark : Style.pick(spec.colors, "normal", "transparent")
    border.width: 1
    border.color: on ? mark : Style.pick(spec.borderColors, hovered ? "hover" : "normal", "#888")
    Behavior on color { ColorAnimation { duration: Style.move } }
    Rectangle {
        width: 18; height: 18; radius: 9
        anchors.verticalCenter: parent.verticalCenter
        x: root.on ? root.width - width - 3 : 3
        color: root.on ? Style.on(root.mark) : Style.pick(Style.theme.components["text.dim"].textColors, "normal", "#aaa")
        Behavior on x { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } }
    }
}
