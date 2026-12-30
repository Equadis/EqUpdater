import QtQuick
import EqUi

// One group of a long window (Settings): a card with its icon and heading, then what belongs to it.
SkinPanel {
    id: root
    property alias title: head.text
    property alias glyph: head.glyph
    property alias spacing: column.spacing
    default property alias body: column.data
    kind: "card"
    width: parent ? parent.width : 0
    height: padTop + padBottom + column.implicitHeight
    Column {
        id: column
        width: parent.width
        spacing: 10
        SkinHeading { id: head; width: parent.width }
    }
}
