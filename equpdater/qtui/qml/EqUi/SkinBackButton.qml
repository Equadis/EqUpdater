import QtQuick
import EqUi

// The back arrow in the top-left corner of a window or page: the mirror of SkinCloseButton (same size, same hover),
// anchored left and vertically centred in a 30 px header. No "Back" word: the tooltip and the accessible name carry it.
Item {
    id: root
    objectName: "backButton"
    property string tip: app.t("Back")
    signal clicked()
    width: 28
    height: 28
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: tip
    Keys.onSpacePressed: clicked()
    Keys.onReturnPressed: clicked()
    SkinGlyph {
        kind: "arrow-left"
        size: 16
        anchors.centerIn: parent
        color: Style.pick(Style.theme.components["text.body"].textColors, "normal", "#fff")
        opacity: hover.hovered ? 1.0 : 0.72
    }
    Rectangle {
        anchors.fill: parent
        visible: root.activeFocus && root.focusReason === Qt.TabFocusReason
        color: "transparent"
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        radius: 3
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    SkinToolTipArea { tip: root.tip }
}
