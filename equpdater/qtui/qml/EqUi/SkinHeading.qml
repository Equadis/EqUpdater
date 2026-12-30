import QtQuick
import EqUi

// A section heading: its icon, then the words. A long translation wraps inside the width it is given.
Item {
    id: root
    property string glyph: ""
    property string text: ""
    property string kind: "text.heading"
    property string labelName: ""          // the objectName of the words
    readonly property real textX: glyph === "" ? 0 : mark.width + 10
    implicitWidth: textX + probe.implicitWidth
    implicitHeight: Math.max(label.implicitHeight, mark.visible ? mark.height : 0)
    SkinText { id: probe; visible: false; kind: root.kind; text: root.text }
    SkinGlyph { id: mark; visible: root.glyph !== ""; kind: root.glyph; size: Math.round(label.font.pixelSize * 1.25); color: label.color
                anchors.verticalCenter: parent.verticalCenter }
    SkinText { id: label; objectName: root.labelName; x: root.textX; width: Math.max(0, root.width - x); wrapMode: Text.Wrap; kind: root.kind; text: root.text
               anchors.verticalCenter: parent.verticalCenter }
}
