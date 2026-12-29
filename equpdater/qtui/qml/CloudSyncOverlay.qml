import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// What restoring the cloud copy would do on this computer. Nothing changes until Restore is pressed.
Item {
    id: root
    objectName: "cloudSyncOverlay"
    visible: cloudSync.isOpen
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()
    Keys.onEscapePressed: cloudSync.close()

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }
        TapHandler { }
    }
    SkinPanel {
        kind: "dialog"
        width: Math.min(700, parent.width - 30)
        height: Math.min(600, parent.height - 30)
        anchors.centerIn: parent
        TapHandler { }

        Item {
            id: head
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 30
            SkinText { kind: "panel.header"; text: app.t("RESTORE FROM CLOUD"); anchors.verticalCenter: parent.verticalCenter }
            SkinCloseButton { anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                              visible: !cloudSync.restoring; onClicked: cloudSync.close() }
        }
        SkinText {
            id: about
            anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 6 }
            kind: "text.dim"
            wrapMode: Text.Wrap
            text: app.t("Only what is ticked is restored. Nothing here is removed or replaced, and a copy of your settings is kept.")
        }
        ListView {
            id: list
            objectName: "cloudSyncList"
            anchors { left: parent.left; right: parent.right; top: about.bottom; bottom: foot.top; topMargin: 8; bottomMargin: 8 }
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: cloudSync.model
            C.ScrollBar.vertical: SkinScrollBar {}
            delegate: Item {
                id: row
                width: list.width - 14
                height: model.kind === "header" ? 32 : col.implicitHeight + 10
                SkinText { visible: model.kind === "header"; kind: "text.heading"; text: model.title; y: 10 }
                SkinCheckBox {
                    objectName: "cloudItem:" + model.key
                    visible: model.kind === "item" && model.can
                    enabled: !cloudSync.restoring && !cloudSync.finished
                    y: 5
                    checked: model.chosen
                    Accessible.name: model.name
                    onToggled: cloudSync.toggle(model.key)
                }
                Column {
                    id: col
                    visible: model.kind === "item"
                    x: 26; y: 5
                    width: parent.width - x
                    spacing: 1
                    SkinText { width: parent.width; elide: Text.ElideRight; kind: model.can ? "text.body" : "text.dim"
                               text: (model.state === "ok" ? "✓  " : model.state === "err" ? "✗  " : "") + model.name }
                    SkinText { visible: text !== ""; width: parent.width; elide: Text.ElideMiddle; kind: "text.dim"; text: model.detail }
                    SkinText { visible: text !== ""; width: parent.width; wrapMode: Text.Wrap; text: model.note
                               kind: model.state === "err" ? "text.error" : "text.dim" }
                }
            }
        }
        Item {
            id: foot
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            height: Math.max(30, status.implicitHeight)
            SkinText {
                id: status
                objectName: "cloudSyncStatus"
                anchors { left: parent.left; right: buttons.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                wrapMode: Text.Wrap
                kind: cloudSync.tone === "err" ? "text.error" : cloudSync.tone === "ok" ? "text.ok" : "text.dim"
                text: cloudSync.message
            }
            Row {
                id: buttons
                spacing: 8
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                SkinButton { objectName: "cloudCloseButton"; kind: "button.small"
                             text: cloudSync.finished ? app.t("Close") : app.t("Cancel")
                             enabled: !cloudSync.restoring; onClicked: cloudSync.close() }
                SkinButton { objectName: "cloudConfirmButton"; kind: "button.small"; text: app.t("Restore")
                             visible: !cloudSync.finished; enabled: cloudSync.canRestore; onClicked: cloudSync.restore() }
            }
        }
    }
}
