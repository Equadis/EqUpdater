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
        // one line that says what to do, then the buttons that do it
        SkinText {
            objectName: "clientUpdateHint"
            readonly property bool behind: clientUpdate.state === "available" || clientUpdate.state === "error"
            visible: behind
            width: parent.width; wrapMode: Text.Wrap; kind: "text.dim"
            text: clientUpdate.launcherFolder !== "" ? app.t("Take the new files from OctoLauncher's copy of the game ({folder}), or choose a newer game folder or ZIP yourself.").replace("{folder}", clientUpdate.launcherFolder)
                  : clientUpdate.sharedWithLauncher ? app.t("OctoLauncher uses this same game folder. Update the game there, then check again.")
                  : app.t("Pick a newer copy of the game: a folder or a ZIP.")
        }
        Flow {
            width: parent.width
            spacing: 10
            SkinButton { objectName: "clientUpdateFromLauncher"; kind: "button.primary"; glyph: "download"; text: app.t("Take from OctoLauncher")
                         visible: clientUpdate.launcherFolder !== "" && clientUpdate.state !== "current"; enabled: !clientUpdate.working
                         onClicked: clientUpdate.importFromLauncher() }
            SkinButton { objectName: "clientUpdateFolder"; kind: clientUpdate.launcherFolder === "" && clientUpdate.needed ? "button.primary" : "button"
                         glyph: "folder"; text: app.t("Choose folder"); visible: clientUpdate.state !== "current"; enabled: !clientUpdate.working
                         onClicked: pickFolder.open() }
            SkinButton { glyph: "archive"; text: app.t("Choose ZIP"); visible: clientUpdate.state !== "current"; enabled: !clientUpdate.working
                         onClicked: pickArchive.open() }
            SkinButton { glyph: "refresh"; iconOnly: true; text: app.t("Check again")
                         enabled: !clientUpdate.working; onClicked: clientUpdate.checkAgain() }
            SkinButton { glyph: "reset"; text: app.t("Retry"); visible: clientUpdate.state === "error"
                         onClicked: clientUpdate.retry() }
            SkinButton { glyph: "close"; text: app.t("Cancel"); visible: clientUpdate.working
                         onClicked: clientUpdate.cancel() }
            SkinButton { objectName: "playWithoutUpdate"; glyph: "play"; text: app.t("Play without updating")
                         visible: clientUpdate.needed && !clientUpdate.working && launch.canPlay
                         onClicked: { clientUpdate.close(); launch.play() } }
        }
    }
    FileDialog { id: pickArchive; nameFilters: ["ZIP (*.zip)"]; onAccepted: clientUpdate.importFrom(selectedFile) }
    FolderDialog { id: pickFolder; onAccepted: clientUpdate.importFrom(selectedFolder) }
}
