import QtQuick
import EqUi

// First launch: one button per language, each in its own words (the player may
// read only one of them). The choice is the Language tweak.
Item {
    id: root
    objectName: "languageOverlay"
    visible: general.languagePromptOpen
    focus: visible
    Keys.onEscapePressed: general.chooseLanguage("")

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }          // not the hand of whatever lies under the dim layer
    }
    SkinPanel {
        kind: "dialog"
        width: Math.min(360, parent.width - 30)
        height: col.implicitHeight + 40
        anchors.centerIn: parent
        TapHandler { }
        Column {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 4 }
            spacing: 8
            // the group is as wide as its widest button (measured on hidden copies), not as wide as the window
            property real groupW: 160
            function measure() {
                var w = 0
                for (var i = 0; i < meter.count; i++) if (meter.itemAt(i)) w = Math.max(w, meter.itemAt(i).implicitWidth)
                if (w > 0) groupW = Math.ceil(w)
            }
            Repeater {
                id: meter
                model: general.languageChoices
                SkinButton { visible: false; text: modelData.label; onImplicitWidthChanged: Qt.callLater(col.measure) }
                onCountChanged: Qt.callLater(col.measure)
            }
            SkinText { kind: "panel.header"; width: parent.width; horizontalAlignment: Text.AlignHCenter
                       text: "Language · Sprache · Язык · 语言 · Idioma" }
            Repeater {
                id: buttons
                model: general.languageChoices
                SkinButton {
                    width: col.groupW
                    anchors.horizontalCenter: parent.horizontalCenter
                    selected: modelData.current
                    text: modelData.label
                    onClicked: general.chooseLanguage(modelData.code)
                }
            }
        }
    }
}
