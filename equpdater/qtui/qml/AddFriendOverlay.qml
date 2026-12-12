import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Send a friend request by username. X or Escape closes it; Enter sends.
Item {
    id: root
    objectName: "addFriendOverlay"
    visible: social.addOpen
    focus: visible
    Keys.onEscapePressed: social.closeAdd()
    property string error: ""
    property string sent: ""
    property bool busy: false
    Connections {
        target: social
        function onAddFinished(err) {
            root.busy = false
            if (err === "") { root.sent = app.t("Friend request sent."); nameField.text = "" }
            else root.error = err
        }
    }
    onVisibleChanged: if (visible) { nameField.text = ""; error = ""; sent = ""; busy = false; nameField.forceActiveFocus() }

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }          // not the hand of whatever lies under the dim layer
        TapHandler {
            onTapped: function (ep) {
                var l = card.mapFromItem(null, ep.scenePosition.x, ep.scenePosition.y)
                if (l.x < 0 || l.y < 0 || l.x > card.width || l.y > card.height) social.closeAdd()
            }
        }
    }
    SkinPanel {
        id: card
        kind: "dialog"
        width: Math.min(380, parent.width - 40)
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
                SkinText { kind: "panel.header"; text: app.t("ADD FRIEND"); anchors.verticalCenter: parent.verticalCenter }
                SkinCloseButton { objectName: "addFriendClose"; anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                                  onClicked: social.closeAdd() }
            }
            SkinSearchField {
                id: nameField
                objectName: "friendNameField"
                width: parent.width
                placeholder: app.t("Username")
                onEdited: function (t) { root.error = ""; root.sent = "" }
                onAccepted: confirm.clicked()
            }
            SkinText { objectName: "addFriendError"; visible: root.error !== ""; kind: "text.error"; width: parent.width; wrapMode: Text.Wrap; text: root.error }
            SkinText { objectName: "addFriendSent"; visible: root.sent !== ""; kind: "text.ok"; width: parent.width; wrapMode: Text.Wrap; text: root.sent }
            SkinButton {
                id: confirm
                objectName: "addFriendConfirm"
                kind: "button.primary"; text: app.t("Send Friend Request")
                enabled: !root.busy && nameField.text.trim() !== ""
                onClicked: { if (!enabled) return; root.error = ""; root.sent = ""; root.busy = true; social.addFriendAsync(nameField.text.trim()) }
            }
        }
    }
}
