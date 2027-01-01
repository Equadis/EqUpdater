import QtQuick
import EqUi

// One line of a group (SkinSection): what it is at the left, its control at the right, a thin rule above every line but the first.
// `info` is the explanation, behind a small i; `note` stays on screen (a state, a risk). A control too wide to sit beside its words
// goes under them. Without a `label` the control has the whole line.
Item {
    id: root
    property string label: ""
    property string info: ""
    property string hint: ""                          // small grey words right after the label (a range)
    property string infoName: ""
    property Item infoWatch: null                    // see SkinInfo.watch
    property string note: ""
    property string noteKind: "text.dim"
    property string noteName: ""
    default property alias control: slot.data
    property bool first: y <= 0                      // of its group: no rule above it
    readonly property bool wide: label === ""
    readonly property real beside: slot.childrenRect.width
    readonly property bool under: !wide && beside > 0 && probe.implicitWidth + range.room + more.room + 20 + beside > width
    readonly property real pad: wide ? 12 : 9
    width: parent ? parent.width : 0
    implicitHeight: Math.max(46, 2 * pad + (wide ? slot.height : under ? words.implicitHeight + 8 + slot.height : Math.max(words.implicitHeight, slot.height)))
    height: implicitHeight
    SkinDivider { visible: !root.first; opacity: 0.55 }
    SkinText { id: probe; visible: false; kind: "text.body"; text: root.label }
    Column {
        id: words
        visible: !root.wide
        width: root.width - (root.under || root.beside === 0 ? 0 : root.beside + 20)
        y: root.under ? root.pad : (root.height - height) / 2
        spacing: 2
        Item {
            width: parent.width
            height: Math.max(caption.implicitHeight, more.visible ? more.height : 0)
            SkinText { id: caption; kind: "text.body"; text: root.label; wrapMode: Text.Wrap; width: Math.min(implicitWidth, parent.width - more.room - range.room)
                       anchors.verticalCenter: parent.verticalCenter }
            SkinText { id: range; objectName: "rowHint"; kind: "text.dim"; text: root.hint; visible: text !== ""; font.pixelSize: Math.round(caption.font.pixelSize * 0.82)
                       readonly property real room: visible ? implicitWidth + 8 : 0
                       x: caption.width + 8; anchors.baseline: caption.baseline }
            SkinInfo { id: more; objectName: root.infoName; tip: root.info; watch: root.infoWatch ? root.infoWatch : more
                       readonly property real room: tip !== "" ? width + 6 : 0
                       x: caption.width + range.room + 6; anchors.verticalCenter: parent.verticalCenter }
        }
        SkinText { visible: text !== ""; objectName: root.noteName; kind: root.noteKind; width: parent.width; wrapMode: Text.Wrap; text: root.note }
    }
    Item {
        id: slot
        x: root.wide || root.under ? 0 : root.width - width
        y: root.wide ? root.pad : root.under ? words.y + words.implicitHeight + 8 : (root.height - height) / 2
        width: root.wide ? root.width : childrenRect.width
        height: childrenRect.height
    }
}
