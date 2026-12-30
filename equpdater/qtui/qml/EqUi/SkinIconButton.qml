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
    property bool danger: false               // removes something: drawn red
    property bool dimmed: false               // a switch that is off: the same line icon, in grey
    // The one thing to do in its row: the icon on a bright disc, like a main button. The skin's picture is drawn in the skin's own
    // colour, which would not show on the disc, so the line icon of the same meaning is drawn instead.
    property bool filled: false
    // One drawing for each meaning, everywhere: the line icons, which the window heads use too. (A skin's picture is left only for what has none.)
    readonly property var lines: ({ "icon.download": "download", "icon.up": "arrow-up", "icon.check": "check", "icon.refresh": "refresh", "icon.update": "download",
                                    "icon.folder": "folder", "icon.link": "external", "icon.remove": "trash", "icon.trash": "trash",
                                    "icon.close": "close", "icon.sound": "sound", "icon.muted": "mute", "icon.send": "send", "icon.search": "search",
                                    "icon.add": "plus", "icon.arrow-down": "chevron-down", "icon.release": "close", "icon.settings": "settings", "icon.wrench": "wrench" })
    readonly property string line: glyphKind !== "" ? glyphKind : lines[kind] || ""
    property bool tinted: false               // the same disc, only a tint of the bright one: something to do, but not now
    property bool busy: false                 // keeps a refresh arrow turning while the work it started is still going
    property bool ownTap: false               // inside something clickable: a click here is not a click on that too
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
        visible: root.filled || root.tinted || hover.hovered
        color: Style.pick(Style.theme.components[root.filled ? "button.primary" : "text.link"][root.filled ? "colors" : "textColors"],
                          root.filled && hover.hovered ? "hover" : "normal", "#fff")
        opacity: root.filled ? 1 : root.tinted && hover.hovered ? 0.32 : 0.18
    }
    SkinGlyph {
        objectName: "iconLineGlyph"
        visible: root.line !== ""
        kind: root.line === "" ? "folder" : root.line
        size: root.size
        color: root.filled ? Style.pick(Style.theme.components["button.primary"].textColors, "normal", "#000")
                           : root.dimmed ? "#7f8894"
                           : root.danger ? (hover.hovered ? Qt.lighter(Style.dangerHover, 1.2) : Style.dangerHover)
                           : Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        anchors.centerIn: parent
        rotation: glyph.rotation
        opacity: root.enabled ? 1.0 : 0.22
    }
    SkinIcon {
        id: glyph
        objectName: "iconGlyph"
        visible: root.line === ""
        kind: root.kind
        size: root.size
        anchors.centerIn: parent
        opacity: root.enabled ? 1.0 : 0.22
    }
    Rectangle {
        anchors.fill: parent
        visible: area.byKeyboard
        color: "transparent"
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        radius: width / 2
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor; enabled: root.enabled }
    TapHandler { enabled: root.enabled; gesturePolicy: root.ownTap ? TapHandler.ReleaseWithinBounds : TapHandler.DragThreshold; onTapped: { root.clicked(); if (root.kind === "icon.refresh") spin.start() } }
    // A refresh arrow answers a click with one full 360° turn (and keeps turning while `busy`), so the click is seen to do something.
    NumberAnimation {
        id: spin
        objectName: "iconSpin"
        target: glyph; property: "rotation"; from: 0; to: 360; duration: 700; easing.type: Easing.InOutQuad
        onFinished: { glyph.rotation = 0; if (root.busy) start() }
    }
    onBusyChanged: if (busy && root.kind === "icon.refresh" && !spin.running) spin.start()
    SkinToolTipArea { id: area; tip: root.tip }
}
