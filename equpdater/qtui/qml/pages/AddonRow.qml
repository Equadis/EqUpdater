import QtQuick
import EqUi

// One addon: its name and what can be done now, one line of description (all of it in the tooltip), and what is always possible at
// the right. Pooled by the ListView (reuseItems): every value comes from the model.
Item {
    id: row
    width: ListView.view ? ListView.view.width - 16 : 600
    readonly property bool narrow: width < 660           // up to about 1100 px of window: the description goes under the name
    readonly property real lineH: narrow ? 58 : 46
    readonly property real nameWidth: narrow ? tail.x - 12 - name.x : 250
    height: lineH + (model.problem !== "" ? problemText.implicitHeight + 8 : 0)
    HoverHandler { id: over }

    SkinGlyph { visible: model.recommended; kind: "star"; size: 13; anchors.verticalCenter: name.verticalCenter
                color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fa0") }
    SkinItemName { id: name; x: 20; y: row.narrow && model.description !== "" ? 7 : (row.lineH - height) / 2
                   rich: true; text: model.titleHtml; modified: model.modified; maxWidth: row.nameWidth - inl.width }
    SkinInlineActions {                                      // the update icon sits right after the name
        id: inl
        x: name.x + name.width
        anchors.verticalCenter: name.verticalCenter
        primary: model.primary
        primaryDetail: model.primaryTip
        replaceVisible: model.offersReplace
        onPrimaryClicked: model.primary === "install" ? addons.install(model.id)
                                                       : addons.clickStatus(model.id, model.statusAction)
        onReplace: addons.forceReplace(model.id)
    }
    SkinText {
        id: about
        objectName: "rowDescription"
        readonly property bool mayElide: true                 // all of it is in the tooltip
        x: row.narrow ? name.x : name.x + row.nameWidth + 12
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
        SkinBusyText {
            visible: model.statusKind === "busy" || model.statusKind === "info"
            anchors.verticalCenter: parent.verticalCenter
            rightPadding: 6
            kind: model.statusTone === "error" ? "text.error"
                  : model.statusTone === "dim" ? "text.dim" : "text.link"
            words: model.statusText
            SkinToolTipArea { tip: model.statusTip }
        }
        SkinIconButton { visible: model.switch; kind: "icon.update"
                         tip: model.switchTip; onClicked: addons.switchSource(model.id) }
        SkinRowActions {
            showPrimary: false
            awake: over.hovered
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
    SkinText {
        id: problemText
        visible: model.problem !== ""
        anchors { left: name.left; right: parent.right }
        y: row.lineH
        kind: model.problemSeverity === "error" ? "text.error" : "text.link"
        wrapMode: Text.Wrap
        text: model.problem
    }
    SkinDivider { anchors { bottom: parent.bottom; left: name.left; right: parent.right } opacity: 0.55 }
}
