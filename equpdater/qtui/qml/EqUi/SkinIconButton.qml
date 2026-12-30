import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// An icon-only button from the skin (icon.*) with a skinned tooltip. With `glyphKind` set it draws that SkinGlyph line
// icon in the skin's link colour instead (for an action no skin has a picture for).
Item {
    id: root
    property string kind: "icon.link"
    property string tip: ""
    property string glyphKind: ""
    property int size: 16
    property bool dimmed: false               // a switch that is off: the same line icon, in grey
    // The one thing to do in its row: the icon on a bright disc, like a main button. The skin's picture is drawn in the skin's own
    // colour, which would not show on the disc, so the line icon of the same meaning is drawn instead.
    property bool filled: false
    readonly property var lines: ({ "icon.download": "download", "icon.up": "arrow-up", "icon.check": "check", "icon.refresh": "refresh", "icon.update": "download" })
    readonly property string line: glyphKind !== "" ? glyphKind : filled ? lines[kind] || "" : ""
    property bool busy: false                 // keeps a refresh arrow turning while the work it started is still going
    signal clicked()
    implicitWidth: size + 12
    implicitHeight: size + 12
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: tip
    Keys.onSpacePressed: if (enabled) clicked()
    Keys.onReturnPressed: if (enabled) clicked()
    Rectangle {
        anchors.centerIn: parent
        width: Math.min(root.width, root.height); height: width; radius: width / 2
        visible: root.filled || hover.hovered
        color: Style.pick(Style.theme.components[root.filled ? "button.primary" : "text.link"][root.filled ? "colors" : "textColors"],
                          root.filled && hover.hovered ? "hover" : "normal", "#fff")
        opacity: root.filled ? 1 : 0.18
    }
    SkinGlyph {
        objectName: "iconLineGlyph"
        visible: root.line !== ""
        kind: root.line === "" ? "folder" : root.line
        size: root.size
        color: root.filled ? Style.pick(Style.theme.components["button.primary"].textColors, "normal", "#000")
                           : root.dimmed ? "#7f8894"
                           : Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        anchors.centerIn: parent
        rotation: glyph.rotation
        opacity: root.enabled ? 1.0 : 0.35
    }
    SkinIcon {
        id: glyph
        objectName: "iconGlyph"
        visible: root.line === ""
        kind: root.kind
        size: root.size
        anchors.centerIn: parent
        opacity: root.enabled ? 1.0 : 0.35
    }
    Rectangle {
        anchors.fill: parent
        visible: root.activeFocus && root.focusReason === Qt.TabFocusReason
        color: "transparent"
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        radius: width / 2
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor; enabled: root.enabled }
    TapHandler { enabled: root.enabled; onTapped: { root.clicked(); if (root.kind === "icon.refresh") spin.start() } }
    // A refresh arrow answers a click with one full 360° turn (and keeps turning while `busy`), so the click is seen to do something.
    NumberAnimation {
        id: spin
        objectName: "iconSpin"
        target: glyph; property: "rotation"; from: 0; to: 360; duration: 700; easing.type: Easing.InOutQuad
        onFinished: { glyph.rotation = 0; if (root.busy) start() }
    }
    onBusyChanged: if (busy && root.kind === "icon.refresh" && !spin.running) spin.start()
    // The tooltip popup is created only while the pointer is over the control:
    // a Popup per control, built for every delegate that scrolls into view,
    // was the main cost of scrolling long lists (measured).
    Loader {
        active: hover.hovered && root.tip !== ""
        sourceComponent: Component {
            SkinTip { target: root; text: root.tip }
        }
    }
}
