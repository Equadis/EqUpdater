import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// The TEMPORARY test login, for trying the social features: [Username] [Sign in]. Nothing else to read or
// remember. Behind it the name is a real account on the test backend; this computer keeps its credentials
// silently. Shown only when the test backend is in use; the real OctoWoW sign-in opens the browser instead.
Item {
    id: root
    objectName: "loginOverlay"
    visible: account.loginOpen
    focus: visible
    Keys.onEscapePressed: account.closeLogin()
    function submit() { if (!account.busy && nameField.text.length >= 3) account.signInAs(nameField.text) }
    onVisibleChanged: if (visible) { nameField.text = ""; nameField.forceActiveFocus() }

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }          // not the hand of whatever lies under the dim layer
        TapHandler {
            onTapped: function (ep) {
                var l = card.mapFromItem(null, ep.scenePosition.x, ep.scenePosition.y)
                if (l.x < 0 || l.y < 0 || l.x > card.width || l.y > card.height) account.closeLogin()
            }
        }
    }
    SkinPanel {
        id: card
        kind: "dialog"
        width: Math.min(420, parent.width - 40)
        height: col.implicitHeight + padTop + padBottom
        anchors.centerIn: parent
        TapHandler { }

        Column {
            id: col
            width: parent.width
            spacing: 8
            Row {
                width: parent.width
                spacing: 8
                SkinSearchField {
                    id: nameField
                    objectName: "loginNameField"
                    width: parent.width - signInButton.width - parent.spacing
                    placeholder: app.t("Username")
                    enabled: !account.busy
                    onAccepted: root.submit()
                }
                SkinButton {
                    id: signInButton
                    objectName: "loginConfirm"
                    kind: "button.primary"
                    text: app.t("Sign in")
                    anchors.verticalCenter: parent.verticalCenter
                    enabled: !account.busy && nameField.text.length >= 3
                    onClicked: root.submit()
                }
            }
            SkinText { objectName: "loginError"; visible: account.message !== "" && !account.busy; kind: "text.error"
                       width: parent.width; wrapMode: Text.Wrap; text: account.message }
        }
    }
}
