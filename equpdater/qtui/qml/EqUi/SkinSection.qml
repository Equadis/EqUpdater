import QtQuick
import EqUi

// One group of a long window (Settings, Tweaks): its name, then a card with a line (SkinRow) for each thing that belongs to it.
Column {
    id: root
    property alias title: head.text
    property alias glyph: head.glyph
    default property alias body: rows.data
    width: parent ? parent.width : 0
    spacing: 8
    SkinHeading { id: head; x: 4; width: parent.width - 8; visible: text !== "" }
    SkinPanel {
        kind: "card"
        width: parent.width
        padTop: 0
        padBottom: 0
        height: rows.implicitHeight
        Column { id: rows; width: parent.width }
    }
}
