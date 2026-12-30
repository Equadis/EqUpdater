import QtQuick
import EqUi

// The top of a page: its icon, its title, its actions, and a rule under them. `actions` is a list of
// { name, glyph, label, run, busy }. The actions say what they do in words when the words fit, else each is its icon with the words
// as its tooltip. A search box (anything put inside) goes between the title and the actions, or under them when there is no room.
Item {
    id: root
    property string title: ""
    property string glyph: ""
    property var actions: []
    property real fieldWidth: 0                      // the least room the search box needs beside the title (0: there is none)
    default property alias field: slot.data
    readonly property real iconsWidth: actions.length * (36 + 8)
    property real wordsWidth: 0
    function measure() {
        var w = 0
        for (var i = 0; i < meter.count; i++) if (meter.itemAt(i)) w += meter.itemAt(i).implicitWidth + 8
        wordsWidth = w
    }
    readonly property real titleWidth: mark.width + 10 + label.implicitWidth + 12
    readonly property bool words: titleWidth + wordsWidth <= width
    readonly property bool stacked: fieldWidth > 0 && titleWidth + fieldWidth + 8 + (words ? wordsWidth : iconsWidth) > width
    height: 44 + (stacked ? 44 : 0) + 7

    Repeater {
        id: meter
        model: root.actions
        SkinButton { visible: false; kind: "button.small"; glyph: modelData.glyph; text: modelData.label; onImplicitWidthChanged: Qt.callLater(root.measure) }
        onCountChanged: Qt.callLater(root.measure)
    }
    SkinGlyph { id: mark; kind: root.glyph; size: 24; color: label.color; y: 10 }
    SkinText {
        id: label
        kind: "panel.header"
        text: root.title
        font.pixelSize: Math.round(Style.theme.fonts.heading.size * 1.2)
        x: mark.width + 10
        y: (44 - height) / 2
        width: root.width - x - root.iconsWidth
        fontSizeMode: Text.HorizontalFit; minimumPixelSize: 9          // a long title shrinks
    }
    Row {
        id: buttons
        anchors.right: parent.right
        y: 4
        spacing: 8
        Repeater {
            model: root.actions
            SkinButton {
                objectName: modelData.name || ""
                kind: "button.small"
                height: 36
                width: root.words ? implicitWidth : 36
                glyph: modelData.glyph
                busy: modelData.busy === true
                text: root.words ? modelData.label : ""
                Accessible.name: modelData.label
                onClicked: modelData.run()
                SkinToolTipArea { tip: root.words ? "" : modelData.label }
            }
        }
    }
    Item {
        id: slot
        x: root.stacked ? 0 : root.titleWidth
        y: root.stacked ? 46 : 3
        width: root.stacked ? root.width : buttons.x - 10 - x
        height: 38
    }
    SkinDivider { anchors.bottom: parent.bottom }
}
