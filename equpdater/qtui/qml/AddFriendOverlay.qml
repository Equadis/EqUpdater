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

    SkinScrim { box: card; onDismissed: social.closeAdd() }
    SkinWindow {
        id: card
        maxWidth: 440
        glyph: "user-plus"
        title: app.t("ADD FRIEND")
        closeName: "addFriendClose"
        onCloseRequested: social.closeAdd()
        SkinSearchField {
            id: nameField
            objectName: "friendNameField"
            width: parent.width
            placeholder: app.t("Username")
            onEdited: function (t) { root.error = ""; root.sent = "" }
            onAccepted: confirm.clicked()
        }
        SkinStatus { objectName: "addFriendError"; tone: "err"; width: parent.width; text: root.error }
        SkinStatus { objectName: "addFriendSent"; tone: "ok"; width: parent.width; text: root.sent }
        footer: SkinButton {
            id: confirm
            objectName: "addFriendConfirm"
            kind: "button.primary"; glyph: "send"; text: app.t("Send Friend Request")
            enabled: !root.busy && nameField.text.trim() !== ""
            onClicked: { if (!enabled) return; root.error = ""; root.sent = ""; root.busy = true; social.addFriendAsync(nameField.text.trim()) }
        }
    }
}
