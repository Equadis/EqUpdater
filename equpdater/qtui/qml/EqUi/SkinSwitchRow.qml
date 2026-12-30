import QtQuick
import EqUi

// A line of a group that is one switch: a click anywhere on it, or Space, turns it.
SkinRow {
    id: root
    property alias text: root.label
    property bool checked: false
    signal toggled()
    infoWatch: root
    opacity: enabled ? 1 : 0.5
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.name: label
    Accessible.description: info
    Accessible.checked: checked
    Keys.onSpacePressed: toggled()
    SkinSwitch { on: root.checked; hovered: hover.hovered }
    Rectangle {                                       // focus ring
        parent: root
        anchors { fill: parent; leftMargin: -8; rightMargin: -8; topMargin: 3; bottomMargin: 3 }
        visible: root.activeFocus
        color: "transparent"; radius: 10; border.width: 2
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
    }
    HoverHandler { id: hover; parent: root; cursorShape: Qt.PointingHandCursor }
    TapHandler { parent: root; onTapped: root.toggled() }
}
