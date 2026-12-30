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

    SkinScrim { box: card; onDismissed: social.closeRename() }
    SkinWindow {
        id: card
        maxWidth: 420
        glyph: "pencil"
        title: app.t("RENAME FRIEND")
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
