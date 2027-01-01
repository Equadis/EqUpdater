import QtQuick
import EqUi

// A section heading: its icon, then the words. A long translation wraps inside the width it is given. `info`: see SkinInfo.
Item {
    id: root
    property string glyph: ""
    property string text: ""
    property string info: ""
    property string kind: "text.heading"
    property string labelName: ""          // the objectName of the words
    property color tint: "transparent"     // the words in this colour instead of the skin's
    readonly property real textX: glyph === "" ? 0 : mark.width + 8
    readonly property real infoRoom: info === "" ? 0 : more.width + 6
    implicitWidth: textX + probe.implicitWidth + infoRoom
    implicitHeight: Math.max(label.implicitHeight, mark.visible ? mark.height : 0)
    SkinText { id: probe; visible: false; kind: root.kind; text: root.text }
    SkinGlyph { id: mark; visible: root.glyph !== ""; kind: root.glyph === "" ? "folder" : root.glyph; size: Math.round(label.font.pixelSize * 1.2)
                color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff"); anchors.verticalCenter: parent.verticalCenter }
    SkinText { id: label; objectName: root.labelName; x: root.textX; width: Math.max(0, root.width - x - root.infoRoom); wrapMode: Text.Wrap; kind: root.kind; text: root.text
               anchors.verticalCenter: parent.verticalCenter }
    Binding { target: label; property: "color"; value: root.tint; when: root.tint.a > 0 }
    SkinInfo { id: more; tip: root.info; x: root.textX + Math.min(probe.implicitWidth, label.width) + 6; anchors.verticalCenter: parent.verticalCenter }
}
