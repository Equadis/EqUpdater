import QtQuick
import EqUi

// The top of every window: its icon on a bright disc, its title, and the X (and the back arrow where there is somewhere to go back to).
Item {
    id: root
    property string title: ""
    property string glyph: ""
    property string titleName: ""
    property string closeName: "closeButton"
    property bool closable: true
    property bool closeEnabled: true
    property bool back: false
    property string backName: ""
    signal closeRequested()
    signal backRequested()
    readonly property real leftEdge: back ? backArrow.width + 8 : 0
    readonly property real textX: leftEdge + (disc.visible ? disc.width + 12 : 0)
    readonly property real textRoom: width - textX - (closable ? closer.width + 8 : 0)
    // what the title needs in one line (a window made to measure asks for it)
    implicitWidth: textX + probe.implicitWidth + (closable ? closer.width + 16 : 0)
    implicitHeight: Math.max(40, label.implicitHeight)
    height: implicitHeight

    SkinBackButton { id: backArrow; objectName: root.backName; visible: root.back
                     anchors.verticalCenter: parent.verticalCenter; onClicked: root.backRequested() }
    Rectangle {
        id: disc
        visible: root.glyph !== ""
        x: root.leftEdge
        anchors.verticalCenter: parent.verticalCenter
        width: 38; height: 38; radius: 19
        color: Style.pick(Style.theme.components["button.primary"].colors, "normal", "#fa0")
        SkinGlyph { anchors.centerIn: parent; kind: root.glyph; size: 22
                    color: Style.pick(Style.theme.components["button.primary"].textColors, "normal", "#fff") }
    }
    SkinText { id: probe; visible: false; kind: "panel.header"; font.pixelSize: label.font.pixelSize; text: root.title }
    SkinText {
        id: label
        objectName: root.titleName
        kind: "panel.header"
        font.pixelSize: Math.round(Style.theme.fonts.heading.size * 1.3)
        text: root.title
        x: root.textX
        width: root.textRoom
        wrapMode: Text.Wrap
        anchors.verticalCenter: parent.verticalCenter
    }
    SkinCloseButton { id: closer; objectName: root.closeName; visible: root.closable; enabled: root.closeEnabled
                      anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                      onClicked: root.closeRequested() }
}
