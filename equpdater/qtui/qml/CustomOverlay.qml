import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Add a mod or addon EqUpdater does not list. Nothing is installed until the
// warning that follows has been confirmed.
Item {
    id: root
    objectName: "customOverlay"
    visible: customSrc.isOpen
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()          // so Escape reaches this window
    Keys.onEscapePressed: customSrc.close()
    readonly property bool isMod: customSrc.kind === "mod"

    SkinScrim { box: panel; onDismissed: customSrc.close() }
    SkinWindow {
        id: panel
        objectName: "customPanel"
        maxWidth: 600
        glyph: "plus"
        title: root.isMod ? app.t("ADD CUSTOM GIT MOD") : app.t("ADD CUSTOM GIT ADDON")
        onCloseRequested: customSrc.close()

        SkinHeading { width: parent.width; glyph: "link"; text: root.isMod ? app.t("RELEASE LINK") : app.t("REPOSITORY URL") }
        SkinSearchField {
            id: link
            objectName: "customLink"
            width: parent.width
            placeholder: root.isMod ? "https://github.com/owner/repo" : "https://github.com/owner/addon"
            onEdited: function (t) { customSrc.linkChanged(t) }
            Connections { target: customSrc; function onOpenChanged() { if (customSrc.isOpen) link.text = "" } }
        }
        SkinText {
            width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap
            text: root.isMod ? app.t("A GitHub, Codeberg or OctoWoW Git repository, or one of its release downloads.")
                             : customSrc.hosts
        }
        SkinStatus {
            visible: root.isMod
            width: parent.width; tone: "warn"
            text: app.t("A mod runs code inside the game. Only add mods you trust.")
        }
        SkinStatus { objectName: "customStatus"; width: parent.width; tone: customSrc.statusTone; text: customSrc.statusText }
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
            kind: "button.primary"
            glyph: root.isMod ? "plus" : "download"
            enabled: !customSrc.busy
            text: root.isMod ? app.t("Add Mod") : app.t("Install")
            onClicked: customSrc.submit(link.text)
        }
    }
}
