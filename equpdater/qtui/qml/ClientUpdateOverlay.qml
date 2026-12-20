import QtQuick
import QtQuick.Dialogs
import QtQuick.Controls.Basic as C
import EqUi

// Official client updates, installed from files the player already has. EqUpdater downloads no game files.
Item {
    id: root
    objectName: "clientUpdateOverlay"
    visible: clientUpdate.isOpen
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()
    Keys.onEscapePressed: clientUpdate.close()

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }
        TapHandler { onTapped: clientUpdate.close() }
    }
    SkinPanel {
        kind: "dialog"
        width: Math.min(620, parent.width - 30)
        height: Math.min(470, parent.height - 30)
        anchors.centerIn: parent
        TapHandler { }

        Item {
            id: head
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 30
            SkinText { kind: "panel.header"; text: app.t("GAME CLIENT UPDATE"); anchors.verticalCenter: parent.verticalCenter }
            SkinCloseButton { anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                              onClicked: clientUpdate.close() }
        }
        Flickable {
            anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 8 }
            clip: true
            contentWidth: width
            contentHeight: col.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            C.ScrollBar.vertical: SkinScrollBar {}
            Column {
                id: col
                width: parent.width - 14
                spacing: 10
                SkinText {
                    width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap
                    text: app.t("This is the game itself, not EqUpdater, addons or mods. EqUpdater does not download game files: choose a ZIP or a client folder you already have. Only files that need it are replaced, after they are verified.")
                }
                SkinText { objectName: "clientUpdateMessage"; width: parent.width; wrapMode: Text.Wrap
                           kind: clientUpdate.state === "error" ? "text.error" : "text.body"; text: clientUpdate.message }
                SkinProgressBar { visible: clientUpdate.working; width: parent.width; value: clientUpdate.progress }
                Repeater {
                    model: clientUpdate.files
                    SkinText { width: col.width; kind: "text.dim"; elide: Text.ElideMiddle; text: modelData }
                }
                Flow {
                    width: parent.width
                    spacing: 8
                    SkinButton { kind: "button.small"; text: app.t("Import local archive…"); enabled: !clientUpdate.working
                                 onClicked: pickArchive.open() }
                    SkinButton { kind: "button.small"; text: app.t("Import updated client folder…"); enabled: !clientUpdate.working
                                 onClicked: pickFolder.open() }
                    SkinButton { kind: "button.small"; iconKind: "icon.refresh"; iconSize: 14; text: app.t("Check again")
                                 enabled: !clientUpdate.working; onClicked: clientUpdate.checkAgain() }
                    SkinButton { kind: "button.small"; text: app.t("Retry"); visible: clientUpdate.state === "error"
                                 onClicked: clientUpdate.retry() }
                    SkinButton { kind: "button.small"; text: app.t("Cancel"); visible: clientUpdate.working
                                 onClicked: clientUpdate.cancel() }
                }
            }
        }
        FileDialog { id: pickArchive; nameFilters: ["ZIP (*.zip)"]; onAccepted: clientUpdate.importFrom(selectedFile) }
        FolderDialog { id: pickFolder; onAccepted: clientUpdate.importFrom(selectedFolder) }
    }
}
