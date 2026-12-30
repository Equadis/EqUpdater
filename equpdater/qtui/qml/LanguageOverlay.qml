import QtQuick
import EqUi

// First launch: one button per language, each in its own words (the player may
// read only one of them). The choice is the Language tweak.
Item {
    id: root
    objectName: "languageOverlay"
    visible: general.languagePromptOpen
    focus: visible
    Keys.onEscapePressed: general.chooseLanguage("")

    SkinScrim { }
    SkinWindow {
        maxWidth: 480
        closable: false
        glyph: "globe"
        title: "Language · Sprache · Язык · 语言 · Idioma"
        spacing: 10
        Repeater {
            model: general.languageChoices
            SkinButton {
                width: parent.width
                height: 44
                kind: modelData.current ? "button.primary" : "button"
                glyph: modelData.current ? "check" : ""
                text: modelData.label
                onClicked: general.chooseLanguage(modelData.code)
            }
        }
    }
}
