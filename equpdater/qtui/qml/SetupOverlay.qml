import QtQuick
import QtQuick.Dialogs
import EqUi

// Find or add your game: folders already on this computer, or a ZIP/TAR the
// player downloaded. EqUpdater never downloads the game itself.
Item {
    id: root
    objectName: "setupOverlay"
    visible: setup.isOpen
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()          // so Escape reaches this window
    Keys.onEscapePressed: setup.close()
    function localPath(url) { return url.toString().replace(/^file:\/\/\//, "") }
    readonly property bool archives: gameClient.has("archive")
    // the one bright button: extract the archive just chosen, else the first folder that has the game, else choose one
    readonly property string best: { var c = setup.candidates.find(function (x) { return x.usable }); return c ? c.path : "" }

    SkinScrim { box: panel; onDismissed: setup.close() }
    SkinWindow {
        id: panel
        objectName: "setupPanel"
        maxWidth: 720
        glyph: "search"
        title: app.t("FIND YOUR GAME")
        closeEnabled: !setup.extracting
        onCloseRequested: setup.close()

        SkinText {
            width: parent.width; kind: "text.body"; wrapMode: Text.Wrap
            text: root.archives
                  ? app.t("EqUpdater does not download the game. Use a copy you already have, or extract the archive you downloaded from OctoWoW.")
                  : app.t("OctoLauncher installs, updates and repairs this game. Install it there first, then choose its folder here.")
        }
        SkinStatus { objectName: "setupStatus"; width: parent.width; strong: true; tone: setup.statusTone; text: setup.statusText }

        SkinHeading { width: parent.width; glyph: "monitor"; text: app.t("ON THIS COMPUTER") }
        Repeater {
            model: setup.candidates
            SkinPanel {
                id: card
                objectName: "setupCard"
                kind: "card"
                width: parent.width
                height: padTop + padBottom + Math.max(info.implicitHeight, use.visible && !under ? use.height : 0) + (under ? use.height + 10 : 0)
                // a long button (Russian) goes under the words when there is no room beside them
                readonly property bool under: modelData.usable && contentItem.width - use.implicitWidth < 320
                readonly property string state_: modelData.state
                SkinGlyph {
                    id: mark
                    kind: card.state_ === "complete" ? "check-circle" : card.state_ === "unfinished" ? "alert" : "error"
                    size: 34
                    y: Math.max(0, (info.implicitHeight - height) / 2)
                    color: Style.pick(Style.theme.components[card.state_ === "complete" ? "text.ok" : card.state_ === "unfinished" ? "text.link" : "text.error"].textColors, "normal", "#fff")
                }
                Column {
                    id: info
                    spacing: 3
                    x: mark.width + 14
                    width: parent.width - x - (use.visible && !card.under ? use.width + 14 : 0)
                    SkinText { width: parent.width; kind: "text.heading"; font.pixelSize: Style.theme.fonts.body.size + 1; wrapMode: Text.Wrap
                               text: modelData.path.replace(/([\\/])/g, "$1\u200b") }        // may wrap after each slash
                    SkinText { width: parent.width; kind: card.state_ === "complete" ? "text.ok" : card.state_ === "unfinished" ? "text.link" : "text.error"
                               wrapMode: Text.Wrap; font.pixelSize: Style.theme.fonts.body.size; text: modelData.stateText }
                    SkinText { width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap; text: modelData.sourceText }
                }
                SkinButton {
                    id: use
                    objectName: "useFolder"
                    kind: modelData.path === root.best && !setup.archiveOk ? "button.primary" : "button"
                    glyph: "check"
                    x: card.under ? info.x : parent.width - width
                    y: card.under ? info.implicitHeight + 10 : Math.max(0, (parent.height - height) / 2)
                    visible: modelData.usable
                    text: app.t("Use this folder")
                    onClicked: setup.use(modelData.path)
                }
            }
        }
        SkinStatus { visible: setup.candidates.length === 0 && !setup.scanning && setup.statusText === ""; width: parent.width; text: app.t("Nothing found yet.") }
        SkinProgressBar { objectName: "scanProgress"; visible: setup.scanning; width: parent.width; indeterminate: setup.scanning }
        Flow {
            width: parent.width
            spacing: 10
            SkinButton { objectName: "chooseFolder"; glyph: "folder"; kind: root.best === "" && !setup.archiveOk && !setup.scanning ? "button.primary" : "button"
                         text: app.t("Choose a folder…"); onClicked: pickFolder.open() }
            SkinButton { objectName: "lookAgain"; glyph: "refresh"; text: app.t("Look again"); enabled: !setup.scanning
                         onClicked: setup.rescan() }
        }

        SkinDivider { visible: root.archives }
        SkinHeading { visible: root.archives; width: parent.width; glyph: "archive"; text: app.t("EXTRACT AN ARCHIVE") }
        Flow {
            objectName: "archiveRow"
            visible: root.archives
            width: parent.width
            spacing: 10
            SkinButton { glyph: "archive"; text: app.t("Choose a ZIP or TAR…"); enabled: !setup.extracting; onClicked: pickArchive.open() }
            SkinButton { kind: "button.primary"; glyph: "download"; visible: setup.archiveOk; text: app.t("Extract to…"); enabled: !setup.extracting
                         onClicked: pickDest.open() }
            SkinButton { glyph: "close"; text: app.t("Cancel"); visible: setup.archiveOk && setup.extracting; onClicked: setup.cancel() }
        }
        SkinText { visible: root.archives && text !== ""; width: parent.width; kind: "text.dim"; wrapMode: Text.WrapAnywhere; text: setup.archive }
        SkinProgressBar { objectName: "extractProgress"; visible: setup.extracting; width: parent.width; percent: true; value: setup.progress }
    }
    FolderDialog {
        id: pickFolder
        onAccepted: setup.use(root.localPath(selectedFolder))
    }
    FileDialog {
        id: pickArchive
        nameFilters: ["Archives (*.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tar.xz)"]
        onAccepted: setup.pickArchive(root.localPath(selectedFile))
    }
    FolderDialog {
        id: pickDest
        onAccepted: setup.extractTo(root.localPath(selectedFolder) + "/OctoWoW")
    }
}
