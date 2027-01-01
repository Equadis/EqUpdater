import QtQuick
import EqUi

Item {
    id: root
    property string text: ""
    property bool checked: false
    readonly property var spec: Style.theme.components["checkbox"]
    readonly property string vstate: Style.stateOf(enabled, false, false, hover.hovered)
    signal toggled()
    implicitWidth: row.implicitWidth
    implicitHeight: Math.max(24, label.implicitHeight)
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.name: text
    Accessible.checked: checked
    Keys.onSpacePressed: toggled()
    Row {
        id: row
        spacing: 10
        anchors.verticalCenter: parent.verticalCenter
        Item {
            width: 22; height: 22
            anchors.verticalCenter: parent.verticalCenter
            BorderImage {
                anchors.fill: parent
                visible: source != ""
                source: Style.pick(root.spec.textures, root.checked ? "selected" : root.vstate, "")
                border.left: root.spec.slice[0]; border.top: root.spec.slice[1]
                border.right: root.spec.slice[2]; border.bottom: root.spec.slice[3]
            }
            Rectangle {
                anchors.fill: parent
                visible: !Style.has(root.spec.textures, "normal")
                readonly property color mark: Style.pick(root.spec.colors, "selected", "#fff")
                color: root.checked ? mark : Style.pick(root.spec.colors, "normal", "transparent")
                border.color: root.checked ? mark : Style.pick(root.spec.borderColors, hover.hovered ? "hover" : "normal", "#888")
                border.width: 1
                radius: Style.round(root.spec.radius, width, height)
                SkinGlyph { anchors.centerIn: parent; kind: "check"; size: 16; color: Style.on(parent.mark)
                            scale: root.checked ? 1 : 0; visible: scale > 0
                            Behavior on scale { NumberAnimation { duration: Style.move; easing.type: Easing.OutBack } } }
            }
        }
        Text {
            id: label
            text: root.text
            color: Style.pick(root.spec.textColors, root.vstate, "#fff")
            font.family: Style.theme.fonts.body.family
            font.pixelSize: Style.theme.fonts.body.size
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.toggled() }
}
