import QtQuick
import EqUi

// Settings > Cloud sync. Off until the player switches it on; nothing is sent or fetched until a button is pressed.
SkinSection {
    objectName: "cloudSyncSection"
    glyph: "cloud"; title: app.t("Cloud sync")
    SkinSwitchRow {
        objectName: "cloudSyncToggle"
        text: app.t("Use cloud sync")
        info: app.t("Saves which addons, mods and MPQs you use and where they come from, your preferences and your tweaks to your OctoBot account. Never game files, folders, passwords, character names or the saved settings of addons.")
        note: app.t("Nothing is sent until you press a button.")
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
                SkinButton { objectName: "cloudBackUpButton"; glyph: "upload"; text: app.t("Back up this computer")
                             enabled: cloudSync.ready; onClicked: cloudSync.backUp() }
                SkinButton { objectName: "cloudRestoreButton"; glyph: "download"; text: app.t("Restore…")
                             enabled: cloudSync.ready; onClicked: cloudSync.preview() }
                SkinButton { objectName: "cloudDeleteButton"; glyph: "trash"; text: app.t("Delete cloud copy")
                             enabled: cloudSync.ready; onClicked: cloudSync.deleteCopy() }
            }
            SkinStatus { objectName: "cloudSyncMessage"; width: parent.width; tone: cloudSync.tone; text: cloudSync.message }
        }
    }
}
