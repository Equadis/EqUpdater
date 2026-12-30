import QtQuick
import EqUi

// Settings > Cloud sync. Off until the player switches it on; nothing is sent or fetched until a button is pressed.
SkinSection {
    objectName: "cloudSyncSection"
    glyph: "cloud"; title: app.t("CLOUD SYNC")
    SkinCheckBox {
        objectName: "cloudSyncToggle"
        text: app.t("Use cloud sync")
        checked: cloudSync.enabled
        onToggled: cloudSync.enabled = !cloudSync.enabled
    }
    SkinText {
        x: 32
        width: parent.width - x
        kind: "text.dim"
        wrapMode: Text.Wrap
        text: app.t("Saves which addons, mods and MPQs you use and where they come from, your preferences and your tweaks to your OctoBot account. Never game files, folders, passwords, character names or the saved settings of addons. Nothing is sent until you press a button.")
    }
    Flow {
        visible: cloudSync.enabled
        width: parent.width
        spacing: 10
        SkinButton { objectName: "cloudBackUpButton"; glyph: "upload"; text: app.t("Back up this computer")
                     enabled: cloudSync.ready; onClicked: cloudSync.backUp() }
        SkinButton { objectName: "cloudRestoreButton"; glyph: "download"; text: app.t("Restore…")
                     enabled: cloudSync.ready; onClicked: cloudSync.preview() }
        SkinButton { objectName: "cloudDeleteButton"; glyph: "trash"; text: app.t("Delete cloud copy")
                     enabled: cloudSync.ready; onClicked: cloudSync.deleteCopy() }
    }
    SkinStatus {
        objectName: "cloudSyncMessage"
        visible: cloudSync.enabled && text !== ""
        width: parent.width
        tone: cloudSync.tone
        text: cloudSync.message
    }
}
