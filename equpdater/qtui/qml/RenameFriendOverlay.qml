import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Your own name for a friend. Empty goes back to theirs. X or Escape closes it; Enter applies.
SkinOverlay {
    id: root
    objectName: "renameFriendOverlay"
    shown: social.renameOpen
    Keys.onEscapePressed: social.closeRename()
    onOpened: nameField.editText(social.renameCurrent)

    SkinScrim { box: card; onDismissed: social.closeRename() }
    SkinWindow {
        id: card
        maxWidth: 420
        glyph: "pencil"
        title: app.t("Rename friend")
        closeName: "renameClose"
        onCloseRequested: social.closeRename()
        SkinSearchField {
            id: nameField
            objectName: "renameField"
            width: parent.width
            placeholder: social.renameDefault
            keepPlaceholder: true
            maximumLength: 32
            onAccepted: social.applyRename(nameField.text)
        }
        footer: SkinButton {
            objectName: "renameApply"
            kind: "button.primary"
            glyph: "check"
            text: app.t("Apply")
            onClicked: social.applyRename(nameField.text)
        }
    }
}
