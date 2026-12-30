import QtQuick
import QtQuick.Layouts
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
        glyph: "bolt"
        title: app.t("MODS")
        actions: [{ name: "addCustomMod", glyph: "plus", label: app.t("Add custom git mod"), run: function () { customSrc.open("mod") } },
                  { name: "recheckMods", glyph: "refresh", label: app.t("Check again"), run: function () { mods.refresh() } }]
    }

    ListView {
        id: list
        objectName: "modsList"
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom; topMargin: 4 }
        clip: true
        model: mods.model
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
                    title: app.t(model.title)
                    open: model.open
                    count: model.count
                    onToggled: mods.toggleSection(model.title)
                    SkinButton {
                        visible: model.manageAll > 0
                        kind: "button.small"
                        glyph: "check"
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        text: app.t("Manage all ({count})").replace("{count}", model.manageAll)
                        onClicked: mods.manageAll()
                    }
                }
            }
            DelegateChoice {
                delegate: Item {
                    id: row
                    readonly property real nameWidth: narrow ? nameBox.width : Math.max(230, Math.min(330, width * 0.5))
                    readonly property bool narrow: width < 660           // up to about 1100 px of window: the description goes under the name
                    width: ListView.view.width - 16
                    height: Math.max(row.narrow ? 42 : 54, layout.implicitHeight + 14) + (narrow ? under.implicitHeight + 2 : 0) + (model.problem !== "" ? problemText.implicitHeight + 6 : 0)
                    RowLayout {
                        id: layout
                        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 7 }
                        spacing: 10
                        Row {
                            id: nameBox
                            Layout.preferredWidth: row.narrow ? 250 : row.nameWidth
                            Layout.fillWidth: row.narrow
                            Layout.preferredHeight: 28
                            Layout.alignment: Qt.AlignTop
                            spacing: 4
                            Item { width: 16; height: 28
                                   SkinGlyph { visible: model.essential; kind: "star"; size: 14; anchors.verticalCenter: parent.verticalCenter
                                               color: Style.pick(Style.theme.components["text.heading"].textColors, "normal", "#fa0") } }
                            SkinItemName {
                                anchors.verticalCenter: parent.verticalCenter
                                id: modName
                                kind: model.hasError ? "text.error" : "text.body"
                                text: model.name
                                modified: model.modified
                                maxWidth: row.nameWidth - 20 - 8 - ver.implicitWidth - inl.width
                                nameColor: model.hasError ? Style.pick(Style.theme.components["text.error"].textColors, "normal", "#f66")
                                       : model.installedGreen ? Style.pick(Style.theme.components["text.ok"].textColors, "normal", "#6c6")
                                       : Style.pick(Style.theme.components["text.body"].textColors, "normal", "#fff")
                            }
                            SkinText { id: ver; anchors.verticalCenter: parent.verticalCenter; kind: "text.dim"; text: " " + model.version }
                            SkinInlineActions {                            // the update icon sits right after the name and version
                                id: inl
                                primary: model.primary
                                primaryDetail: model.actionTip
                                replaceVisible: model.offersReplace
                                onPrimaryClicked: model.primary === "install" ? mods.install(model.id)
                                                                               : mods.clickAction(model.id, model.actionMode)
                                onReplace: mods.forceReplace(model.id)
                            }
                        }
                        SkinText {
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignTop
                            Layout.topMargin: Math.max(0, (28 - font.pixelSize * 1.25) / 2)      // its first line is level with the name
                            kind: model.enabled ? "text.body" : "text.dim"
                            wrapMode: Text.Wrap
                            visible: !row.narrow
                            text: model.description
                        }
                        RowLayout {
                            Layout.alignment: Qt.AlignTop
                            spacing: 2
                            SkinText {                                  // a state to read, not an action (those are icons)
                                visible: model.statusText !== ""
                                kind: "text.dim"
                                text: model.statusText
                                SkinToolTipArea { tip: model.actionTip }
                            }
                            SkinRowActions {
                                showPrimary: false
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
                    }
                    SkinText {
                        id: under
                        visible: row.narrow
                        anchors { left: parent.left; leftMargin: 20; right: parent.right; top: layout.bottom }
                        kind: model.enabled ? "text.body" : "text.dim"
                        wrapMode: Text.Wrap
                        text: row.narrow ? model.description : ""
                    }
                    SkinText {
                        id: problemText
                        visible: model.problem !== ""
                        anchors { left: parent.left; leftMargin: 16; right: parent.right
                                  top: row.narrow ? under.bottom : layout.bottom; topMargin: 2 }
                        kind: model.problemSeverity === "error" ? "text.error" : "text.link"
                        wrapMode: Text.Wrap
                        text: model.problem
                    }
                    Rectangle {
                        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                        height: 1
                        color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444")
                        opacity: 0.5
                    }
                }
            }
        }
    }
}
