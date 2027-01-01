import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Add a mod or addon EqUpdater does not list. Nothing is installed until the
// warning that follows has been confirmed.
SkinOverlay {
    id: root
    objectName: "customOverlay"
    shown: customSrc.isOpen
    Keys.onEscapePressed: customSrc.close()
    readonly property bool isMod: customSrc.kind === "mod"

    SkinScrim { box: panel; onDismissed: customSrc.close() }
    SkinWindow {
        id: panel
        objectName: "customPanel"
        maxWidth: 600
        glyph: "plus"
        title: root.isMod ? app.t("Add custom git mod") : app.t("Add custom git addon")
        onCloseRequested: customSrc.close()

        SkinHeading { width: parent.width; glyph: "link"; text: root.isMod ? app.t("Release link") : app.t("Repository address")
                      info: root.isMod ? app.t("A GitHub, Codeberg or OctoWoW Git repository, or one of its release downloads.") : customSrc.hosts }
        SkinSearchField {
            id: link
            objectName: "customLink"
            width: parent.width
            placeholder: app.t("owner/name, or the full address")
            onEdited: function (t) { customSrc.linkChanged(t) }
            Connections {
                target: customSrc
                function onOpenChanged() { if (customSrc.isOpen) link.text = "" }
                function onAddressFound(url) { link.editText(url) }
            }
        }
        SkinStatus {
            visible: root.isMod
            width: parent.width; tone: "warn"
            text: app.t("A mod runs code inside the game. Only add mods you trust.")
        }
        SkinStatus { objectName: "customStatus"; width: parent.width; tone: customSrc.statusTone; text: customSrc.statusText }
        Repeater {
            model: customSrc.repos
            SkinPanel {
                id: card
                objectName: "repoCard"
                kind: "card"
                width: parent.width
                height: padTop + padBottom + Math.max(about.implicitHeight, pick.height)
                Column {
                    id: about
                    spacing: 3
                    width: parent.width - pick.width - 14
                    SkinText { width: parent.width; kind: "text.heading"; font.pixelSize: Style.theme.fonts.body.size + 1; text: modelData.host }
                    SkinText { width: parent.width; wrapMode: Text.WrapAnywhere; text: modelData.name }
                    SkinText { width: parent.width; kind: "text.dim"; visible: text !== ""; wrapMode: Text.Wrap; maximumLineCount: 2
                               elide: Text.ElideRight; text: modelData.description }
                    SkinText { width: parent.width; kind: "text.dim"; visible: text !== ""; wrapMode: Text.Wrap; text: modelData.details }
                }
                SkinButton {
                    id: pick
                    objectName: "useRepo"
                    glyph: root.isMod ? "plus" : "download"
                    x: parent.width - width
                    y: Math.max(0, (parent.height - height) / 2)
                    enabled: !customSrc.busy
                    text: root.isMod ? app.t("Add Mod") : app.t("Install")
                    onClicked: customSrc.useRepo(modelData.url)
                }
            }
        }
        SkinProgressBar { objectName: "customProgress"; visible: customSrc.busy; width: parent.width; indeterminate: customSrc.busy }
        SkinStatus { objectName: "customUnchecked"; width: parent.width; tone: "warn"; text: customSrc.uncheckedText }
        Column {
            visible: root.isMod && customSrc.found
            width: parent.width
            spacing: 6
            Repeater {
                model: customSrc.choices
                SkinCheckBox {
                    text: modelData
                    checked: (customSrc.choice || customSrc.choices[0]) === modelData
                    onToggled: customSrc.choose(modelData)
                }
            }
        }
        footer: SkinButton {
            objectName: "customSubmit"
            visible: customSrc.repos.length === 0              // each repository in the list has its own
            kind: "button.primary"
            glyph: root.isMod ? "plus" : "download"
            enabled: !customSrc.busy
            text: root.isMod ? app.t("Add Mod") : app.t("Install")
            onClicked: customSrc.submit(link.text)
        }
    }
}
