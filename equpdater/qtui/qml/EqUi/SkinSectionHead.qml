import QtQuick
import EqUi

// The heading of a group of rows on a page: an arrow that says whether it is open, the name, how many there are. A click folds it.
Item {
    id: root
    property string title: ""                        // a group's id (core/addons_service.py), or its name
    readonly property var names: ({ "MANAGED": app.t("Managed"), "INSTALLED LOCALLY": app.t("Installed locally"), "AVAILABLE": app.t("Available"), "INSTALLED": app.t("Installed") })
    readonly property string name: names[title] || title
    property bool open: true
    property var count: ""
    property real rightRoom: 0                       // kept free at the right, for a button the page puts there
    property bool folding: false                     // the arrow turns for a click, not when a scrolled row is used again for another group
    signal toggled()
    height: 44
    SkinGlyph { id: arrow; anchors.verticalCenter: parent.verticalCenter; size: 16; kind: "chevron-right"; color: Style.pick(Style.theme.components["text.dim"].textColors, "normal", "#aaa")
                rotation: root.open ? 90 : 0
                Behavior on rotation { enabled: root.folding; NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic; onRunningChanged: if (!running) root.folding = false } } }
    SkinText { id: label; kind: "text.heading"; anchors.verticalCenter: parent.verticalCenter; x: 26; text: root.name }
    Rectangle {
        anchors { left: label.right; leftMargin: 10; verticalCenter: parent.verticalCenter }
        visible: number.text !== ""
        width: Math.max(height, number.implicitWidth + 14); height: 22; radius: 11
        color: Style.pick(Style.theme.components["button"].colors, "disabled", "#333")
        SkinText { id: number; anchors.centerIn: parent; kind: "text.dim"; font.weight: Font.DemiBold; text: root.count }
    }
    TapHandler { onTapped: { root.folding = true; root.toggled() } }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    Accessible.role: Accessible.Button
    Accessible.name: root.name
    activeFocusOnTab: true
    Keys.onSpacePressed: { folding = true; toggled() }
}
