import QtQuick
import EqUi

// The top of a page: its icon, its title, its actions, and a rule under them. `actions` is a list of
// { name, glyph, label, run, busy, quiet }. An action says what it does in words when the words fit; a `quiet` one, or one without
// room, is its icon with the words as its tooltip. A search box (anything put inside) goes between the title and the actions, or under them when there is no room.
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
        for (var i = 0; i < meter.count; i++) if (meter.itemAt(i)) w += (actions[i].quiet ? 36 : meter.itemAt(i).implicitWidth) + 8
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
    SkinGlyph { id: mark; kind: root.glyph; size: 26; y: 9; color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
    SkinText {
        id: label
        kind: "panel.header"
        text: root.title
        font.pixelSize: Math.round(Style.theme.fonts.heading.size * 1.4)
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
            model: root.actions.length                       // by count: `actions` is rebuilt whenever one turns busy, and a button
            SkinButton {                                     // made anew would lose its turning arrow half way round
                readonly property var act: root.actions[index] || ({})
                objectName: act.name || ""
                kind: "button.small"
                height: 36
                readonly property bool words: root.words && !act.quiet
                width: words ? implicitWidth : 36
                bare: act.quiet === true
                glyph: act.glyph || ""
                busy: act.busy === true
                text: words ? act.label : ""
                Accessible.name: act.label || ""
                onClicked: act.run()
                SkinToolTipArea { tip: parent.words ? "" : parent.act.label || "" }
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
