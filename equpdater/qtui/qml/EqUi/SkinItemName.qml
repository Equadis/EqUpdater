import QtQuick
import EqUi

// An item's name, with an asterisk straight after it when its files were modified locally (hover: "Modified locally").
// The name is cut short (…) when it does not fit ``maxWidth``; the asterisk is never cut: it keeps its own room.
// The asterisk uses the skin's warning colour; the name keeps its own.
Item {
    id: root
    property string text: ""
    property bool rich: false                     // text has <font color> tags (an addon's coloured title); StyledText, because rich text cannot be elided
    property bool modified: false
    property bool bold: true
    property string kind: "text.body"
    property color nameColor: "transparent"       // transparent: the kind's own colour
    property real maxWidth: 1000
    readonly property real starWidth: modified ? star.implicitWidth + 1 : 0
    readonly property real naturalWidth: probe.implicitWidth                // the name's full width, before any cutting
    implicitWidth: Math.min(naturalWidth + starWidth, maxWidth)
    implicitHeight: Math.max(label.implicitHeight, star.implicitHeight)
    width: implicitWidth
    height: implicitHeight

    SkinText {                                    // measures the whole name (an eliding Text reports its cut width)
        id: probe
        visible: false
        kind: root.kind
        textFormat: root.rich ? Text.StyledText : Text.PlainText
        font.weight: root.bold ? Font.DemiBold : Font.Normal
        text: root.text
    }
    SkinText {
        id: label
        kind: root.kind
        textFormat: root.rich ? Text.StyledText : Text.PlainText
        font.weight: root.bold ? Font.DemiBold : Font.Normal
        text: root.text
        elide: Text.ElideRight
        width: Math.min(root.naturalWidth, Math.max(0, root.width - root.starWidth))
        Binding on color { when: root.nameColor.a > 0; value: root.nameColor }
    }
    SkinText {
        id: star
        objectName: "modifiedMark"
        visible: root.modified
        kind: "text.link"                         // the warning colour the "Modified locally" word used
        font.weight: Font.DemiBold
        text: "*"
        x: label.width + 1
        y: label.y
        SkinToolTipArea { tip: app.t("Modified locally") }
    }
}
