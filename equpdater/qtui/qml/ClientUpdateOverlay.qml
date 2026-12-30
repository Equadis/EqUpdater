import QtQuick
import QtQuick.Dialogs
import QtQuick.Controls.Basic as C
import EqUi

// Official client updates, installed from files the player already has. EqUpdater downloads no game files.
SkinOverlay {
    id: root
    objectName: "clientUpdateOverlay"
    shown: clientUpdate.isOpen
    Keys.onEscapePressed: clientUpdate.close()

    SkinScrim { box: panel; onDismissed: clientUpdate.close() }
    SkinWindow {
        id: panel
        maxWidth: 680
        glyph: "download"
        title: app.t("Game client update")
        onCloseRequested: clientUpdate.close()

        SkinHeading {
            width: parent.width; kind: "text.body"
            text: app.t("Choose a ZIP or a client folder you already have. Only game files that need it are replaced.")
            info: app.t("This is the game itself, not EqUpdater, addons or mods. EqUpdater does not download game files: choose a ZIP or a client folder you already have. Only files that need it are replaced, after they are verified.")
        }
        SkinStatus { objectName: "clientUpdateMessage"; width: parent.width; strong: true
                     tone: clientUpdate.state === "error" ? "err" : "body"; text: clientUpdate.message }
        SkinProgressBar { visible: clientUpdate.working; width: parent.width; percent: true; value: clientUpdate.progress }
        SkinPanel {
            kind: "card"
            visible: clientUpdate.files.length > 0
            width: parent.width
            height: names.implicitHeight + padTop + padBottom
            Column {
                id: names
                width: parent.width
                spacing: 6
                Repeater {
                    model: clientUpdate.files
                    Item {
                        width: names.width; height: fileName.implicitHeight
                        SkinGlyph { id: fileMark; kind: "file-text"; size: 16; color: fileName.color; anchors.verticalCenter: parent.verticalCenter }
                        SkinText { id: fileName; x: fileMark.width + 8; width: parent.width - x; kind: "text.body"; elide: Text.ElideMiddle; text: modelData }
                    }
                }
            }
        }
        Flow {
            width: parent.width
            spacing: 10
            SkinButton { kind: "button.primary"; glyph: "archive"; text: app.t("Import local archive…"); enabled: !clientUpdate.working
                         onClicked: pickArchive.open() }
            SkinButton { glyph: "folder"; text: app.t("Import updated client folder…"); enabled: !clientUpdate.working
                         onClicked: pickFolder.open() }
            SkinButton { glyph: "refresh"; iconOnly: true; text: app.t("Check again")
                         enabled: !clientUpdate.working; onClicked: clientUpdate.checkAgain() }
            SkinButton { glyph: "reset"; text: app.t("Retry"); visible: clientUpdate.state === "error"
                         onClicked: clientUpdate.retry() }
            SkinButton { glyph: "close"; text: app.t("Cancel"); visible: clientUpdate.working
                         onClicked: clientUpdate.cancel() }
        }
    }
    FileDialog { id: pickArchive; nameFilters: ["ZIP (*.zip)"]; onAccepted: clientUpdate.importFrom(selectedFile) }
    FolderDialog { id: pickFolder; onAccepted: clientUpdate.importFrom(selectedFolder) }
}
