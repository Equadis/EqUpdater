import QtQuick
import QtQuick.Layouts
import EqUi

// One addon row. Pooled by the ListView (reuseItems): every value comes from
// the model, so a reused delegate is correct as soon as its roles change.
Item {
    id: rowRoot
    width: ListView.view ? ListView.view.width - 16 : 600
    readonly property bool narrow: width < 660           // up to about 1100 px of window: the description goes under the name

        height: Math.max(narrow ? 40 : 48, layout.implicitHeight + 12) + (under.visible ? under.implicitHeight + 2 : 0) + (model.problem !== "" ? problemText.implicitHeight + 6 : 0)
        RowLayout {
            id: layout
            anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 6 }
            spacing: 10
            Row {
                id: nameBox
                Layout.preferredWidth: 250
                Layout.fillWidth: rowRoot.narrow
                Layout.preferredHeight: 28
                Layout.alignment: Qt.AlignTop
                spacing: 4
                Item { width: 16; height: 28
                       SkinGlyph { visible: model.recommended; kind: "star"; size: 14; anchors.verticalCenter: parent.verticalCenter
                                   color: Style.pick(Style.theme.components["text.heading"].textColors, "normal", "#fa0") } }
                SkinItemName { anchors.verticalCenter: parent.verticalCenter; rich: true; text: model.titleHtml; modified: model.modified; maxWidth: (rowRoot.narrow ? nameBox.width : 250) - 26 - inl.width }
                SkinInlineActions {                                      // the update icon sits right after the name
                    id: inl
                    primary: model.primary
                    primaryDetail: model.primaryTip
                    replaceVisible: model.offersReplace
                    onPrimaryClicked: model.primary === "install" ? addons.install(model.id)
                                                                   : addons.clickStatus(model.id, model.statusAction)
                    onReplace: addons.forceReplace(model.id)
                }
            }
            SkinText {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                Layout.topMargin: Math.max(0, (28 - font.pixelSize * 1.25) / 2)          // its first line is level with the name
                kind: "text.dim"
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
                visible: !rowRoot.narrow
                text: model.description
            }
            RowLayout {
                Layout.alignment: Qt.AlignTop
                spacing: 2
                SkinText {
                    visible: model.statusKind === "busy" || model.statusKind === "info"
                    kind: model.statusTone === "error" ? "text.error"
                          : model.statusTone === "dim" ? "text.dim" : "text.link"
                    text: model.statusText
                    SkinToolTipArea { tip: model.statusTip }
                }
                SkinIconButton { visible: model.switch; kind: "icon.update"
                                 tip: model.switchTip; onClicked: addons.switchSource(model.id) }
                SkinRowActions {
                    showPrimary: false
                    folderEnabled: model.installed
                    linkEnabled: model.repoUrl !== ""
                    uninstallEnabled: model.installed
                    releaseEnabled: model.canRelease
                    onFolder: addons.openFolder(model.id)
                    onLink: addons.openUrl(model.repoUrl)
                    onUninstall: addons.remove(model.id)
                    onRelease: addons.release(model.id)
                }
            }
        }
        SkinText {
            id: under
            visible: rowRoot.narrow && text !== ""
            anchors { left: parent.left; leftMargin: 20; right: parent.right; top: layout.bottom }
            kind: "text.dim"
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
            text: rowRoot.narrow ? model.description : ""
        }
        SkinText {
            id: problemText
            visible: model.problem !== ""
            anchors { left: parent.left; leftMargin: 16; right: parent.right
                      top: under.visible ? under.bottom : layout.bottom; topMargin: 2 }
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
