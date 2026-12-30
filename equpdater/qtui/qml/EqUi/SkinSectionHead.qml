import QtQuick
import EqUi

// The heading of a group of rows on a page: an arrow that says whether it is open, the name, how many there are. A click folds it.
Item {
    id: root
    property string title: ""
    property bool open: true
    property var count: ""
    property real rightRoom: 0                       // kept free at the right, for a button the page puts there
    signal toggled()
    height: 44
    SkinGlyph { id: arrow; anchors.verticalCenter: parent.verticalCenter; size: 18; kind: root.open ? "chevron-down" : "chevron-right"; color: label.color }
    SkinText { id: label; kind: "text.heading"; anchors.verticalCenter: parent.verticalCenter; x: 26; text: root.title }
    Rectangle {
        anchors { left: label.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
        visible: number.text !== ""
        width: Math.max(height, number.implicitWidth + 14); height: 22; radius: 11
        color: Style.pick(Style.theme.components["button"].colors, "disabled", "#333")
        SkinText { id: number; anchors.centerIn: parent; kind: "text.dim"; font.bold: true; text: root.count }
    }
    TapHandler { onTapped: root.toggled() }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    Accessible.role: Accessible.Button
    Accessible.name: root.title
}
