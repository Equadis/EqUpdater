import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// What restoring the cloud copy would do on this computer. Nothing changes until Restore is pressed.
SkinOverlay {
    id: root
    objectName: "cloudSyncOverlay"
    shown: cloudSync.isOpen
    Keys.onEscapePressed: cloudSync.close()

    SkinScrim { }
    SkinPanel {
        kind: "dialog"
        width: Math.min(740, parent.width - 40)
        // as tall as the list needs, never taller than the launcher (then the list scrolls)
        height: Math.min(padTop + padBottom + head.height + about.implicitHeight + foot.height + 42 + list.contentHeight, parent.height - 40)
        anchors.centerIn: parent
        scale: root.rise
        TapHandler { }

        SkinWindowHead {
            id: head
            anchors { left: parent.left; right: parent.right; top: parent.top }
            glyph: "cloud"
            title: app.t("Download to this PC")
            closable: !cloudSync.restoring
            onCloseRequested: cloudSync.close()
        }
        SkinText {
            id: about
            anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 12 }
            kind: "text.body"
            wrapMode: Text.Wrap
            text: app.t("Only ticked items are added. Nothing on this PC is removed or replaced, and your settings are backed up first.")
        }
        ListView {
            id: list
            objectName: "cloudSyncList"
            anchors { left: parent.left; right: parent.right; top: about.bottom; bottom: foot.top; topMargin: 12; bottomMargin: 16 }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            cacheBuffer: 4000                                    // so the height of the whole list is known, not guessed from the first rows
            model: cloudSync.model
            add: SkinArrive {}
            displaced: SkinShift {}
            C.ScrollBar.vertical: SkinScrollBar {}
            delegate: Item {
                id: row
                width: list.width - 14
                height: model.kind === "header" ? 40 : col.implicitHeight + 14
                SkinHeading { visible: model.kind === "header"; glyph: "box"; text: model.title; width: parent.width; y: 10 }
                SkinCheckBox {
                    objectName: "cloudItem:" + model.key
                    visible: model.kind === "item" && model.can
                    enabled: !cloudSync.restoring && !cloudSync.finished
                    y: 4
                    checked: model.chosen
                    Accessible.name: model.name
                    onToggled: cloudSync.toggle(model.key)
                }
                // after the restore: how it went, in place of the tick
                SkinGlyph { id: mark; visible: model.kind === "item" && (model.state === "ok" || model.state === "err"); x: 32; y: 6; size: 18
                            kind: model.state === "ok" ? "check-circle" : "error"
                            color: Style.pick(Style.theme.components[model.state === "ok" ? "text.ok" : "text.error"].textColors, "normal", "#fff") }
                Column {
                    id: col
                    visible: model.kind === "item"
                    x: mark.visible ? 58 : 34; y: 6
                    width: parent.width - x
                    spacing: 2
                    SkinText { width: parent.width; elide: Text.ElideRight; kind: model.can ? "text.body" : "text.dim"; font.weight: model.can ? Font.DemiBold : Font.Normal
                               text: model.name }
                    SkinText { visible: text !== ""; width: parent.width; elide: Text.ElideMiddle; kind: "text.dim"; text: model.detail }
                    SkinText { visible: text !== ""; width: parent.width; wrapMode: Text.Wrap; text: model.note
                               kind: model.state === "err" ? "text.error" : "text.dim" }
                }
            }
        }
        Item {
            id: foot
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: Math.max(buttons.height, status.visible ? status.implicitHeight : 0)
            SkinStatus {
                id: status
                objectName: "cloudSyncStatus"
                anchors { left: parent.left; right: buttons.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                tone: cloudSync.tone
                text: cloudSync.message
            }
            Row {
                id: buttons
                spacing: 10
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                SkinButton { objectName: "cloudCloseButton"; glyph: cloudSync.finished ? "check" : "close"
                             kind: cloudSync.finished ? "button.primary" : "button"
                             text: cloudSync.finished ? app.t("Close") : app.t("Cancel")
                             enabled: !cloudSync.restoring; onClicked: cloudSync.close() }
                SkinButton { objectName: "cloudConfirmButton"; kind: "button.primary"; glyph: "download"; text: app.t("Download")
                             visible: !cloudSync.finished; enabled: cloudSync.canRestore; onClicked: cloudSync.restore() }
            }
        }
    }
}
