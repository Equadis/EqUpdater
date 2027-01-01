import QtQuick
import EqUi

// The Play split-button: a main action and a dropdown arrow that is a
// separate click target. Both parts are skin components (button.play and
// splitbutton.arrow), so a skin can texture each independently. `update`: the same button in blue (button.update, splitbutton.update).
Row {
    id: root
    property alias text: main.text
    property bool menuOpen: false
    property bool update: false
    property bool menuEnabled: true          // the arrow alone
    signal clicked()
    signal arrowClicked()
    spacing: 1
    SkinButton {
        id: main
        mayLoad: true
        kind: root.update ? "button.update" : "button.play"
        glyph: root.update ? "download" : "play"
        iconSize: 14
        flatRight: true
        enabled: root.enabled
        onClicked: root.clicked()
    }
    SkinButton {
        id: arrow
        objectName: "playArrow"
        kind: root.update ? "splitbutton.update" : "splitbutton.arrow"
        glyph: "chevron-down"
        flatLeft: true
        selected: root.menuOpen
        enabled: root.enabled && root.menuEnabled
        height: main.height
        onClicked: root.arrowClicked()
        Accessible.name: qsTr("Choose what Play starts")
    }
}
