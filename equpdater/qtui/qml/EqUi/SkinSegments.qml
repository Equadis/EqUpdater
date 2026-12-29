import QtQuick
import EqUi

// A few choices side by side in one frame, one of them chosen: which game client EqUpdater looks after. The chosen part is
// filled with the skin's accent colour, so it is plain in every skin which one it is.
Rectangle {
    id: root
    property var options: []                                 // [{ id, label }]
    property string current: ""
    property string tip: ""
    readonly property var spec: Style.theme.components["button.small"]
    // the skin's accent, and the text colour that can be read on it (the badge's own is dark in every skin, also on a dark blue)
    readonly property color marked: Style.pick(Style.theme.components["badge"].colors, "normal", "#fa0")
    readonly property color markedText: 0.299 * marked.r + 0.587 * marked.g + 0.114 * marked.b > 0.5 ? "#1a1a1a" : "#ffffff"
    signal chosen(string id)

    implicitWidth: row.implicitWidth + 4
    implicitHeight: row.implicitHeight + 4
    radius: height / 2
    color: Style.pick(Style.theme.components["input"].colors, "normal", "#222")
    border.width: 1
    border.color: Style.pick(Style.theme.components["input"].borderColors, "normal", "#555")
    Accessible.role: Accessible.Grouping
    Accessible.name: tip

    Row {
        id: row
        anchors.centerIn: parent
        Repeater {
            model: root.options
            Rectangle {
                id: part
                objectName: "segment_" + modelData.id
                readonly property bool on: root.current === modelData.id
                readonly property bool hovered: hover.hovered
                function choose() { if (!on) root.chosen(modelData.id) }
                implicitWidth: label.implicitWidth + 16
                implicitHeight: label.implicitHeight + 2
                radius: height / 2
                color: on ? root.marked : "transparent"
                activeFocusOnTab: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData.label
                Accessible.checked: on
                Accessible.onPressAction: choose()
                Keys.onSpacePressed: choose()
                Keys.onReturnPressed: choose()
                border.width: activeFocus ? 1 : 0
                border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
                Text {
                    id: label
                    anchors.centerIn: parent
                    text: modelData.label
                    color: part.on ? root.markedText
                         : Style.pick(Style.theme.components["text.link"].textColors, part.hovered ? "hover" : "normal", "#fff")
                    font.family: root.spec.font.family
                    font.pixelSize: 11
                    font.bold: true
                    renderType: Text.QtRendering
                }
                HoverHandler { id: hover; cursorShape: part.on ? Qt.ArrowCursor : Qt.PointingHandCursor }
                TapHandler { onTapped: part.choose() }
            }
        }
    }
    SkinToolTipArea { tip: root.tip }
}
