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

    SkinScrim { box: card; onDismissed: account.closeLogin() }
    SkinWindow {
        id: card
        maxWidth: 480
        closable: false
        glyph: "user"
        title: app.t("Sign in")
        Item {
            width: parent.width
            height: signInButton.height
            SkinSearchField {
                id: nameField
                objectName: "loginNameField"
                width: parent.width - signInButton.width - 10
                height: parent.height
                placeholder: app.t("Username")
                enabled: !account.busy
                onAccepted: root.submit()
            }
            SkinButton {
                id: signInButton
                objectName: "loginConfirm"
                kind: "button.primary"
                glyph: "check"
                text: app.t("Sign in")
                anchors.right: parent.right
                enabled: !account.busy && nameField.text.length >= 3
                onClicked: root.submit()
            }
        }
        SkinStatus { objectName: "loginError"; visible: account.message !== "" && !account.busy; tone: "err"
                     width: parent.width; text: account.message }
    }
}
