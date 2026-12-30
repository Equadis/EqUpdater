import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as C
import Qt.labs.qmlmodels
import EqUi

// MPQ packs: INSTALLED (with source, state, update / replace / unlink /
// uninstall) and AVAILABLE (install). One scroller; keyed model; pooled rows.
SkinPanel {
    id: root
    objectName: "mpqPanel"
    readonly property Item shell: Window.contentItem ? Window.contentItem : root        // its windows cover the launcher, as every window does
    Component.onCompleted: mpq.open()

    SkinPageHead {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        glyph: "image"
        title: app.t("MPQ")
        actions: [{ name: "addCustomMpq", glyph: "plus", label: app.t("Add custom MPQ"), run: function () { mpq.openAdd() } },
                  { name: "recheckMpq", glyph: "refresh", label: app.t("Check again"), run: function () { mpq.recheck() } }]
    }

    ListView {
        id: list
        objectName: "mpqList"
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: foot.top
                  topMargin: 4; bottomMargin: 4 }
        clip: true
        model: mpq.model
        boundsBehavior: Flickable.StopAtBounds
        rightMargin: 12
        reuseItems: true
        C.ScrollBar.vertical: SkinScrollBar {}
        delegate: DelegateChooser {
            role: "kind"
            DelegateChoice {
                roleValue: "header"
                delegate: SkinSectionHead {
                    width: ListView.view.width - 16
                    title: app.t(model.title)
                    open: model.open
                    count: model.count
                    onToggled: mpq.toggleSection(model.title)
                }
            }
            DelegateChoice {
                roleValue: "pack"
                delegate: Item {
                    width: ListView.view.width - 16
                    height: col.implicitHeight + 14
                    Column {
                        id: col
                        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 6 }
                        spacing: 3
                        RowLayout {
                            width: parent.width
                            spacing: 8
                            SkinItemName { kind: "text.heading"; text: model.name; modified: model.modified; maxWidth: 360 }
                            SkinText { kind: "text.dim"; visible: model.showFile; text: model.file }
                            Item { Layout.fillWidth: true; height: 1 }
                            SkinText { visible: model.busy !== ""; kind: "text.dim"; text: model.busy }
                            RowLayout {
                                visible: model.busy === ""
                                spacing: 4
                                SkinText {
                                    visible: model.stateText !== ""
                                    kind: model.stateTone === "warn" ? "text.link" : "text.dim"
                                    text: model.stateText
                                    SkinToolTipArea { tip: model.stateTip }
                                }
                                SkinRowActions {
                                    primary: model.action
                                    replaceVisible: model.offersReplace
                                    folderEnabled: model.installed
                                    linkEnabled: model.homepage !== ""
                                    uninstallEnabled: model.installed
                                    releaseEnabled: model.linked
                                    onPrimaryClicked: mpq.click(model.file, model.action)
                                    onReplace: mpq.replace(model.file)
                                    onFolder: mpq.openFolder(model.file)
                                    onLink: mpq.openUrl(model.homepage)
                                    onUninstall: mpq.uninstall(model.file)
                                    onRelease: mpq.unlink(model.file)
                                }
                            }
                        }
                        SkinText { visible: model.description !== ""; kind: "text.dim"
                                   width: parent.width; wrapMode: Text.Wrap; text: model.description }
                        Row {
                            visible: model.author !== "" || model.homepage !== ""
                            spacing: 6
                            SkinText { kind: "text.dim"; visible: model.author !== ""
                                       text: app.t("By {author}").replace("{author}", model.author) }
                        }
                        Row {
                            visible: model.sourceText !== ""
                            spacing: 6
                            SkinText { kind: "text.dim"; text: model.sourceText; anchors.verticalCenter: parent.verticalCenter }
                            SkinButton { visible: model.canLink && model.busy === ""; kind: "button.link"; glyph: "link"; iconSize: 12; anchors.verticalCenter: parent.verticalCenter
                                         text: app.t("Link source"); onClicked: mpq.openLink(model.file)
                                         SkinToolTipArea { tip: model.linkTip } }
                        }
                        Rectangle { width: parent.width; height: 1; opacity: 0.5
                                    color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
                    }
                }
            }
        }
    }

    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 44
        Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    height: 1; color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
        SkinCheckBox {
            anchors { left: parent.left; verticalCenter: parent.verticalCenter }
            text: app.t("Ignore speech.mpq")
            checked: mpq.ignoreSpeech
            onToggled: mpq.ignoreSpeech = !mpq.ignoreSpeech
            SkinToolTipArea { tip: app.t("Ignores verification and updates for speech.mpq, allowing custom speech sounds.") }
        }
    }

    // A texture pack of the player's own choosing: a link, and the name to save it under.
    Item {
        objectName: "mpqAddDialog"
        parent: root.shell
        z: 90
        anchors.fill: parent
        visible: mpq.addOpen
        onVisibleChanged: if (visible) { addUrl.text = ""; addName.text = "" }
        SkinScrim { box: addBox; onDismissed: mpq.closeAdd() }
        SkinWindow {
            id: addBox
            maxWidth: 560
            glyph: "plus"
            title: app.t("ADD CUSTOM MPQ")
            spacing: 8
            onCloseRequested: mpq.closeAdd()
            SkinText { kind: "text.body"; font.bold: true; text: app.t("Link") }
            SkinSearchField { id: addUrl; objectName: "mpqAddUrl"; width: parent.width; placeholder: "https://github.com/…" }
            SkinText { kind: "text.body"; font.bold: true; text: app.t("Save as (optional)") }
            SkinSearchField { id: addName; objectName: "mpqAddName"; width: parent.width; placeholder: "patch-X.mpq" }
            SkinText { kind: "text.dim"; width: parent.width; wrapMode: Text.Wrap
                       text: app.t("A GitHub, Codeberg or OctoWoW Git repository or release download, or a dl.octowow.st link. The game only loads files named patch-A.mpq to patch-Z.mpq. Only add packs from people you trust.") }
            SkinStatus { tone: "err"; objectName: "mpqAddError"; width: parent.width; text: mpq.addError }
            SkinStatus { visible: mpq.addBusy; width: parent.width; text: app.t("Downloading…") }
            footer: [
                SkinButton {
                    objectName: "mpqAddButton"
                    kind: "button.primary"; glyph: "plus"; text: app.t("Add"); enabled: !mpq.addBusy
                    onClicked: mpq.add(addUrl.text, addName.text)
                },
                SkinButton { glyph: "close"; text: app.t("Cancel"); onClicked: mpq.closeAdd() }
            ]
        }
    }

    // "Where does <file> come from?" - a catalogue entry or a pasted link.
    Item {
        id: linkDlg
        objectName: "mpqLinkDialog"
        parent: root.shell
        z: 90
        anchors.fill: parent
        visible: mpq.linkFor !== ""
        property string choice: ""
        property string err: ""
        onVisibleChanged: if (visible) { err = ""; urlField.text = ""; choice = "url" }
        SkinScrim { box: linkBox; onDismissed: mpq.closeLink() }
        SkinWindow {
            id: linkBox
            maxWidth: 560
            glyph: "link"
            title: app.t("LINK TEXTURE PACK SOURCE")
            onCloseRequested: mpq.closeLink()
            SkinText { kind: "text.body"; width: parent.width; wrapMode: Text.Wrap
                       text: app.t("Where does {file} come from?").replace("{file}", mpq.linkFor) }
            Repeater {
                model: mpq.catalogue
                SkinCheckBox {
                    text: modelData.name + " (" + modelData.file + ")"
                    checked: linkDlg.choice === "cat:" + modelData.file
                    onToggled: linkDlg.choice = "cat:" + modelData.file
                }
            }
            SkinCheckBox { text: app.t("Somewhere else:"); checked: linkDlg.choice === "url"
                           onToggled: linkDlg.choice = "url" }
            SkinSearchField {
                id: urlField
                width: parent.width
                placeholder: "https://github.com/…"
                onEdited: linkDlg.choice = "url"
            }
            SkinText { kind: "text.dim"; width: parent.width; wrapMode: Text.Wrap
                       text: app.t("A GitHub, Codeberg or OctoWoW Git repository or release download, or a dl.octowow.st link. Linking changes no files.") }
            SkinStatus { tone: "err"; width: parent.width; text: linkDlg.err }
            footer: [
                SkinButton {
                    kind: "button.primary"; glyph: "link"; text: app.t("Link")
                    onClicked: linkDlg.err = mpq.link(linkDlg.choice, urlField.text)
                },
                SkinButton { glyph: "close"; text: app.t("Cancel"); onClicked: mpq.closeLink() }
            ]
        }
    }
}
