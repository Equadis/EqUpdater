import QtQuick
import QtQuick.Controls.Basic as C
import Qt.labs.qmlmodels
import EqUi

// MPQ packs: INSTALLED (state, update / replace / unlink / uninstall) and AVAILABLE (install); the file, the author and the
// source are behind the small i. One scroller; keyed model; pooled rows.
SkinPanel {
    id: root
    objectName: "mpqPanel"
    readonly property Item shell: Window.contentItem ? Window.contentItem : root        // its windows cover the launcher, as every window does
    Component.onCompleted: mpq.open()

    SkinPageHead {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        glyph: "mpq"
        title: app.t("MPQ")
        actions: [{ name: "addCustomMpq", glyph: "plus", label: app.t("Add custom MPQ"), run: function () { mpq.openAdd() } },
                  { name: "recheckMpq", glyph: "refresh", label: app.t("Check again"), quiet: true, run: function () { mpq.recheck() } }]
    }

    ListView {
        id: list
        objectName: "mpqList"
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: foot.top
                  topMargin: 4; bottomMargin: 4 }
        clip: true
        model: mpq.model
        add: SkinArrive {}
        displaced: SkinShift {}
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
                    title: model.title
                    open: model.open
                    count: model.count
                    onToggled: mpq.toggleSection(model.title)
                }
            }
            DelegateChoice {
                roleValue: "pack"
                delegate: Item {
                    id: pack
                    width: ListView.view.width - 16
                    height: 56
                    // the rest of what is known about a pack: its file, who made it, where it comes from
                    readonly property string about: [model.showFile ? model.file : "", model.author !== "" ? app.t("By {author}").replace("{author}", model.author) : "",
                                                     model.sourceText].filter(function (t) { return t !== "" }).join("\n")
                    readonly property bool tight: fullName.implicitWidth + linkWords.implicitWidth + 270 > width     // then the link is its icon
                    HoverHandler { id: over }
                    SkinText { id: fullName; visible: false; kind: "text.body"; font.weight: Font.DemiBold; text: model.name }
                    SkinText { id: linkWords; visible: false; kind: "text.body"; text: app.t("Link source") }
                    Column {
                        id: words
                        anchors { left: parent.left; leftMargin: 4; right: actions.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        spacing: 3
                        Item {
                            width: parent.width; height: title.height
                            SkinItemName { id: title; text: model.name; modified: model.modified; maxWidth: parent.width - 26 }
                            SkinInfo { tip: pack.about; x: title.width + 6; anchors.verticalCenter: parent.verticalCenter }
                        }
                        SkinText { id: blurb; objectName: "rowDescription"; readonly property bool mayElide: true; visible: text !== ""; kind: "text.dim"; width: parent.width; elide: Text.ElideRight; text: model.description
                                   SkinToolTipArea { tip: blurb.truncated ? model.description : "" } }
                    }
                    Row {
                        id: actions
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        spacing: 4
                        SkinBusyText { visible: model.busy !== ""; kind: "text.dim"; words: model.busy; anchors.verticalCenter: parent.verticalCenter }
                        SkinButton { visible: model.canLink && model.busy === ""; kind: "button.link"; glyph: "link"; iconSize: 12; anchors.verticalCenter: parent.verticalCenter
                                     text: pack.tight ? "" : app.t("Link source"); Accessible.name: app.t("Link source"); onClicked: mpq.openLink(model.file)
                                     SkinToolTipArea { tip: (pack.tight ? app.t("Link source") + "\n" : "") + model.linkTip } }
                        SkinBusyText {
                            visible: model.busy === "" && model.stateText !== ""
                            anchors.verticalCenter: parent.verticalCenter
                            rightPadding: 4
                            kind: model.stateTone === "warn" ? "text.link" : "text.dim"
                            words: model.stateText
                            SkinToolTipArea { tip: model.stateTip }
                        }
                        SkinRowActions {
                            visible: model.busy === ""
                            awake: over.hovered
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
                    SkinDivider { anchors.bottom: parent.bottom; x: 4; width: parent.width - 4; opacity: 0.55 }
                }
            }
        }
    }

    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 48
        Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    height: 1; color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
        SkinSwitchRow {
            anchors { left: parent.left; leftMargin: 4; verticalCenter: parent.verticalCenter }
            width: parent.width - 20
            text: app.t("Ignore speech.mpq")
            info: app.t("Ignores verification and updates for speech.mpq, allowing custom speech sounds.")
            first: true
            checked: mpq.ignoreSpeech
            onToggled: mpq.ignoreSpeech = !mpq.ignoreSpeech
        }
    }

    // A texture pack of the player's own choosing: a link, and the name to save it under.
    SkinOverlay {
        objectName: "mpqAddDialog"
        parent: root.shell
        z: 90
        anchors.fill: parent
        shown: mpq.addOpen
        onOpened: { addUrl.text = ""; addName.text = "" }
        SkinScrim { box: addBox; onDismissed: mpq.closeAdd() }
        SkinWindow {
            id: addBox
            maxWidth: 560
            glyph: "plus"
            title: app.t("Add custom MPQ")
            spacing: 8
            onCloseRequested: mpq.closeAdd()
            SkinHeading { width: parent.width; kind: "text.body"; text: app.t("Link")
                          info: app.t("A GitHub, Codeberg or OctoWoW Git repository or release download, or a dl.octowow.st link. The game only loads files named patch-A.mpq to patch-Z.mpq.") }
            SkinSearchField { id: addUrl; objectName: "mpqAddUrl"; width: parent.width; placeholder: "https://github.com/…" }
            SkinText { kind: "text.body"; text: app.t("Save as (optional)") }
            SkinSearchField { id: addName; objectName: "mpqAddName"; width: parent.width; placeholder: "patch-X.mpq" }
            SkinStatus { tone: "warn"; width: parent.width; text: app.t("Only add packs from people you trust.") }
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
    SkinOverlay {
        id: linkDlg
        objectName: "mpqLinkDialog"
        parent: root.shell
        z: 90
        anchors.fill: parent
        shown: mpq.linkFor !== ""
        property string choice: ""
        property string err: ""
        onOpened: { err = ""; urlField.text = ""; choice = "url" }
        SkinScrim { box: linkBox; onDismissed: mpq.closeLink() }
        SkinWindow {
            id: linkBox
            maxWidth: 560
            glyph: "link"
            title: app.t("Link a texture pack source")
            onCloseRequested: mpq.closeLink()
            SkinHeading { width: parent.width; kind: "text.body"; text: app.t("Where does {file} come from?").replace("{file}", mpq.linkFor)
                          info: app.t("A GitHub, Codeberg or OctoWoW Git repository or release download, or a dl.octowow.st link. Linking changes no files.") }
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
