import QtQuick
import EqUi

Item {
    id: root
    property string text: ""
    property bool selected: false
    property int badge: 0
    property bool unsaved: false                    // changes on this page wait for Apply: a star after the name
    property string glyph: ""
    property bool showGlyph: false
    property SkinThumb thumb: null                  // draws the pill of the tab you are on (it slides between them)
    readonly property real plainWidth: label.implicitWidth + spec.padding[0] + spec.padding[2]
    readonly property var spec: Style.theme.components["nav.tab"]
    readonly property string vstate: Style.stateOf(enabled, false, selected, hover.hovered)
    signal clicked()
    implicitWidth: plainWidth + (showGlyph ? 24 : 0)
    implicitHeight: label.implicitHeight + spec.padding[1] + spec.padding[3]
    activeFocusOnTab: true
    Accessible.role: Accessible.PageTab
    Accessible.name: text
    Keys.onSpacePressed: clicked()
    Keys.onReturnPressed: clicked()

    BorderImage {
        anchors.fill: parent
        visible: source != ""
        source: Style.pick(root.spec.textures, root.vstate, "")
        border.left: root.spec.slice[0]; border.top: root.spec.slice[1]
        border.right: root.spec.slice[2]; border.bottom: root.spec.slice[3]
    }
    Rectangle {                         // the tab you are on is a filled pill
        anchors.fill: parent
        visible: Style.pick(root.spec.textures, root.vstate, "") === "" && !(root.selected && root.thumb)
        radius: Style.round(root.spec.radius, width, height)
        color: Style.pick(root.spec.colors, root.vstate, "transparent")
    }
    SkinGlyph { id: mark; visible: root.showGlyph; kind: root.glyph; size: 18; color: label.color
                x: root.spec.padding[0]; anchors.verticalCenter: parent.verticalCenter }
    Text {
        id: label
        x: root.spec.padding[0] + (root.showGlyph ? 24 : 0)
        anchors.verticalCenter: parent.verticalCenter
        text: root.text
        color: Style.pick(root.spec.textColors, root.vstate, "#fff")
        Behavior on color { ColorAnimation { duration: Style.quick } }
        font.family: root.spec.font.family
        font.pixelSize: root.spec.font.size
        font.weight: root.spec.font.bold ? Font.DemiBold : Font.Normal
    }
    Text {                              // in the tab's padding, so the tabs do not move when it comes and goes
        objectName: "unsavedMark"
        visible: root.unsaved
        x: label.x + label.width + 1
        y: label.y - 2
        text: "*"
        color: root.selected ? label.color : Style.canary
        font.family: label.font.family
        font.pixelSize: label.font.pixelSize + 3
        font.weight: Font.DemiBold
    }
    Rectangle {                         // count badge (updates available)
        visible: root.badge > 0
        x: label.x + label.width - 4
        y: label.y - 9
        width: Math.max(16, bt.implicitWidth + 8)
        height: 16
        radius: 8
        color: Style.pick(Style.theme.components["badge"].colors, "normal", "#fa0")
        Text {
            id: bt
            anchors.centerIn: parent
            text: root.badge
            font.pixelSize: 10
            font.weight: Font.DemiBold
            color: Style.pick(Style.theme.components["badge"].textColors, "normal", "#000")
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
}
