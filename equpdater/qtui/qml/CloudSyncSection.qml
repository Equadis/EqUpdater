import QtQuick
import EqUi

// Settings > Cloud sync. Off until the player switches it on; nothing is sent or fetched until a button is pressed.
Column {
    objectName: "cloudSyncSection"
    spacing: 10
    SkinText { kind: "text.heading"; text: app.t("CLOUD SYNC") }
    SkinCheckBox {
        objectName: "cloudSyncToggle"
        text: app.t("Use cloud sync")
        checked: cloudSync.enabled
        onToggled: cloudSync.enabled = !cloudSync.enabled
    }
    SkinText {
        x: 26
        width: parent.width - x
        kind: "text.dim"
        wrapMode: Text.Wrap
        text: app.t("Saves which addons, mods and MPQs you use and where they come from, your preferences and your tweaks to your OctoBot account. Never game files, folders, passwords, character names or the saved settings of addons. Nothing is sent until you press a button.")
    }
    Flow {
        visible: cloudSync.enabled
        width: parent.width
        spacing: 8
        SkinButton { objectName: "cloudBackUpButton"; kind: "button.small"; text: app.t("Back up this computer")
                     enabled: cloudSync.ready; onClicked: cloudSync.backUp() }
        SkinButton { objectName: "cloudRestoreButton"; kind: "button.small"; text: app.t("Restore…")
                     enabled: cloudSync.ready; onClicked: cloudSync.preview() }
        SkinButton { objectName: "cloudDeleteButton"; kind: "button.small"; text: app.t("Delete cloud copy")
                     enabled: cloudSync.ready; onClicked: cloudSync.deleteCopy() }
    }
    SkinText {
        objectName: "cloudSyncMessage"
        visible: cloudSync.enabled && text !== ""
        width: parent.width
        wrapMode: Text.Wrap
        kind: cloudSync.tone === "err" ? "text.error" : cloudSync.tone === "ok" ? "text.ok" : "text.dim"
        text: cloudSync.message
    }
    Rectangle { width: parent.width; height: 1
                color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
}
