import QtQuick
import QtQuick.Controls.Basic as C
import Qt.labs.qmlmodels
import EqUi

// Mods: one virtualised list (the only scroller), sections and rows from the
// keyed Python model. A row changing repaints that delegate only.
SkinPanel {
    id: root
    objectName: "modsPanel"
    Component.onCompleted: mods.open()

    SkinPageHead {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        glyph: "box"
        title: app.t("Mods")
        actions: [{ name: "addCustomMod", glyph: "plus", label: app.t("Add custom git mod"), run: function () { customSrc.open("mod") } },
                  { name: "recheckMods", glyph: "refresh", label: app.t("Check again"), quiet: true, run: function () { mods.refresh() } }]
    }

    ListView {
        id: list
        objectName: "modsList"
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 4 }
        clip: true
        model: mods.model
        add: SkinArrive {}
        displaced: SkinShift {}
        boundsBehavior: Flickable.StopAtBounds
        rightMargin: 12
        cacheBuffer: 400
        C.ScrollBar.vertical: SkinScrollBar {}

        reuseItems: true                       // pooled delegates, as on the Addons page
        delegate: DelegateChooser {
            role: "kind"
            DelegateChoice {
                roleValue: "header"
                delegate: SkinSectionHead {
                    width: ListView.view.width - 16
                    title: model.title
                    open: model.open
                    count: model.count
                    onToggled: mods.toggleSection(model.title)
                    SkinButton {
                        visible: model.manageAll > 0
                        kind: "button.small"
                        glyph: "check"
                        ownTap: true
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        text: app.t("Manage all ({count})").replace("{count}", model.manageAll)
                        onClicked: mods.manageAll()
                    }
                }
            }
            DelegateChoice {
                delegate: Item {
                    id: row
                    width: ListView.view.width - 16
                    readonly property bool narrow: width < 660           // up to about 1100 px of window: the description goes under the name
                    readonly property real lineH: narrow ? 58 : 46
                    readonly property real nameWidth: narrow ? tail.x - 12 - modName.x : Math.max(230, Math.min(330, width * 0.42))
                    height: lineH + (model.problem !== "" ? problemText.implicitHeight + 8 : 0)
                    HoverHandler { id: over }

                    SkinGlyph { visible: model.essential; kind: "star"; size: 13; anchors.verticalCenter: modName.verticalCenter
                                color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fa0") }
                    SkinItemName {
                        id: modName
                        x: 20
                        y: row.narrow && model.description !== "" ? 7 : (row.lineH - height) / 2
                        kind: model.hasError ? "text.error" : "text.body"
                        text: model.name
                        modified: model.modified
                        maxWidth: row.nameWidth - ver.width - inl.width
                        nameColor: model.hasError ? Style.pick(Style.theme.components["text.error"].textColors, "normal", "#f66")
                               : model.installedGreen ? Style.pick(Style.theme.components["text.ok"].textColors, "normal", "#6c6")
                               : Style.pick(Style.theme.components["text.body"].textColors, "normal", "#fff")
                    }
                    SkinText { id: ver; x: modName.x + modName.width; anchors.verticalCenter: modName.verticalCenter; kind: "text.dim"
                               leftPadding: text === "" ? 0 : 7; text: model.here ? model.version : "" }
                    SkinInlineActions {                            // the update icon sits right after the name and version
                        id: inl
                        x: ver.x + ver.width
                        anchors.verticalCenter: modName.verticalCenter
                        primary: model.primary
                        primaryDetail: model.actionTip
                        replaceVisible: model.offersReplace
                        awake: over.hovered
                        onPrimaryClicked: model.primary === "install" ? mods.install(model.id)
                                                                       : mods.clickAction(model.id, model.actionMode)
                        onReplace: mods.forceReplace(model.id)
                    }
                    SkinText {
                        id: about
                        objectName: "rowDescription"
                        readonly property bool mayElide: true                 // all of it is in the tooltip
                        x: row.narrow ? modName.x : modName.x + row.nameWidth + 12
                        y: row.narrow ? row.lineH - height - 8 : (row.lineH - height) / 2
                        width: tail.x - 12 - x
                        kind: "text.dim"
                        elide: Text.ElideRight
                        text: model.description
                        SkinToolTipArea { tip: about.truncated ? model.description : "" }
                    }
                    Row {
                        id: tail
                        anchors.right: parent.right
                        y: (row.lineH - height) / 2
                        spacing: 2
                        SkinBusyText {                                  // a state to read, not an action (those are icons)
                            visible: model.statusText !== ""
                            anchors.verticalCenter: parent.verticalCenter
                            rightPadding: 6
                            kind: "text.dim"
                            words: model.statusText
                            SkinToolTipArea { tip: model.actionTip }
                        }
                        SkinRowActions {
                            showPrimary: false
                            awake: over.hovered
                            folderEnabled: model.here
                            linkEnabled: model.repoUrl !== ""
                            uninstallEnabled: model.here
                            releaseEnabled: model.custom || (model.here && model.managed)
                            releaseTip: model.custom ? app.t("Remove from the list")
                                                     : app.t("Stop managing. Your files are kept.")
                            onFolder: mods.openFolder(model.id)
                            onLink: mods.openUrl(model.repoUrl)
                            onUninstall: mods.uninstall(model.id)
                            onRelease: model.custom ? customSrc.remove(model.id) : mods.release(model.id)
                        }
                    }
                    SkinText {
                        id: problemText
                        visible: model.problem !== ""
                        anchors { left: modName.left; right: parent.right }
                        y: row.lineH
                        kind: model.problemSeverity === "error" ? "text.error" : "text.link"
                        wrapMode: Text.Wrap
                        text: model.problem
                    }
                    SkinDivider { anchors { bottom: parent.bottom; left: modName.left; right: parent.right } opacity: 0.55 }
                }
            }
        }
    }
}
