import QtQuick
import QtQuick.Layouts
import EqUi

// One addon row. Pooled by the ListView (reuseItems): every value comes from
// the model, so a reused delegate is correct as soon as its roles change.
Item {
    id: rowRoot
    width: ListView.view ? ListView.view.width - 16 : 600

        height: Math.max(48, layout.implicitHeight + 12) + (model.problem !== "" ? problemText.implicitHeight + 6 : 0)
        RowLayout {
            id: layout
            anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 6 }
            spacing: 10
            Row {
                Layout.preferredWidth: 250
                Layout.alignment: Qt.AlignTop
                spacing: 4
                SkinText { kind: "text.heading"; text: model.recommended ? "★" : " "
                           width: 14; font.pixelSize: 12 }
                SkinItemName { rich: true; text: model.titleHtml; modified: model.modified; maxWidth: 226 - inl.width }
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
                kind: "text.dim"
                wrapMode: Text.Wrap
                maximumLineCount: 3
                elide: Text.ElideRight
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
            id: problemText
            visible: model.problem !== ""
            anchors { left: parent.left; leftMargin: 16; right: parent.right
                      top: layout.bottom; topMargin: 2 }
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
