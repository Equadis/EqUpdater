import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Your own name for a friend. Empty goes back to theirs. X or Escape closes it; Enter applies.
Item {
    id: root
    objectName: "renameFriendOverlay"
    visible: social.renameOpen
    focus: visible
    Keys.onEscapePressed: social.closeRename()
    function start() { Qt.callLater(function () { nameField.editText(social.renameCurrent) }) }   // after it is visible
    Component.onCompleted: if (visible) start()
    onVisibleChanged: if (visible) start()

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }
        TapHandler {
            onTapped: function (ep) {
                var l = card.mapFromItem(null, ep.scenePosition.x, ep.scenePosition.y)
                if (l.x < 0 || l.y < 0 || l.x > card.width || l.y > card.height) social.closeRename()
            }
        }
    }
    SkinPanel {
        id: card
        kind: "dialog"
        width: Math.min(340, parent.width - 40)
        height: col.implicitHeight + padTop + padBottom
        anchors.centerIn: parent
        TapHandler { }
        Column {
            id: col
            width: parent.width
            spacing: 8
            Item {
                width: parent.width
                height: 26
                SkinText { kind: "panel.header"; text: app.t("RENAME FRIEND"); anchors.verticalCenter: parent.verticalCenter }
                SkinCloseButton { objectName: "renameClose"; anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                                  onClicked: social.closeRename() }
            }
            SkinSearchField {
                id: nameField
                objectName: "renameField"
                width: parent.width
                placeholder: social.renameDefault
                keepPlaceholder: true
                maximumLength: 32
                onAccepted: social.applyRename(nameField.text)
            }
            SkinButton {
                objectName: "renameApply"
                kind: "button.primary"
                text: app.t("Apply")
                anchors.right: parent.right
                onClicked: social.applyRename(nameField.text)
            }
        }
    }
}
