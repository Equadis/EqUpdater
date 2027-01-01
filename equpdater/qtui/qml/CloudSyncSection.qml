import QtQuick
import EqUi

// Settings > Cloud sync. Off until the player switches it on; nothing is sent or fetched until a button is pressed.
SkinSection {
    objectName: "cloudSyncSection"
    glyph: "cloud"; title: app.t("Cloud sync")
    SkinSwitchRow {
        objectName: "cloudSyncToggle"
        text: app.t("Use cloud sync")
        info: app.t("Copies your addon, mod and MPQ lists, preferences and tweaks to your OctoBot account. Never game files, folders, passwords, character names or addon settings.")
        note: app.t("Upload: this PC to the cloud. Download: the cloud to this PC.")
        checked: cloudSync.enabled
        onToggled: cloudSync.enabled = !cloudSync.enabled
    }
    SkinRow {
        visible: cloudSync.enabled
        Column {
            width: parent.width
            spacing: 8
            Flow {
                width: parent.width
                spacing: 10
                SkinButton { objectName: "cloudBackUpButton"; glyph: "upload"; text: app.t("Upload to cloud")
                             enabled: cloudSync.ready; onClicked: cloudSync.backUp() }
                SkinButton { objectName: "cloudRestoreButton"; glyph: "download"; text: app.t("Download to this PC")
                             enabled: cloudSync.ready; onClicked: cloudSync.preview() }
                SkinButton { objectName: "cloudDeleteButton"; glyph: "trash"; danger: true; text: app.t("Delete from cloud")
                             enabled: cloudSync.ready; onClicked: cloudSync.deleteCopy() }
            }
            SkinStatus { objectName: "cloudSyncMessage"; width: parent.width; tone: cloudSync.tone; text: cloudSync.message }
        }
    }
}
