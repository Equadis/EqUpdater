import QtQuick
import EqUi

// One button for every skin: textures per state (nine-slice) or plain colours.
// kind picks the component id: button, button.primary, button.play, ...
Item {
    id: root
    property string kind: "button"
    property string text: ""
    property bool selected: false
    property bool danger: false            // removes something: a red button
    property bool iconOnly: false          // just the icon, round; the words are its tooltip
    property bool bare: false              // no button behind the icon
    property string iconKind: ""
    property string glyph: ""              // a line icon drawn in the label colour (SkinGlyph), for buttons whose skin has no picture for it
    property int iconSize: 16
    property bool busy: false              // keeps a refresh arrow turning while the work it started is still going
    property bool flatLeft: false          // one half of a split button: that side is straight, not round
    property bool flatRight: false
    property string fontFamily: ""         // a label drawn in one fixed face (the font selector's previews)
    readonly property var spec: Style.theme.components[kind]
    readonly property bool hovered: hover.hovered
    readonly property bool pressed: tap.pressed
    readonly property string vstate: Style.stateOf(enabled, pressed, selected, hovered)
    property bool mayLoad: false           // the label can be a loading message: a spinner then stands in for its dots
    readonly property bool loading: mayLoad && Style.isLoading(text)
    property bool ownTap: false            // inside something clickable: a click here is not a click on that too
    signal clicked()

    implicitWidth: iconOnly ? implicitHeight : row.implicitWidth + spec.padding[0] + spec.padding[2]
    implicitHeight: Math.max(spec.minHeight, row.implicitHeight + spec.padding[1] + spec.padding[3])
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Keys.onSpacePressed: if (enabled) clicked()
    Keys.onReturnPressed: if (enabled) clicked()

    readonly property string tex: danger || bare ? "" : Style.pick(spec.textures, vstate, "")
    readonly property color ink: danger ? "#ffffff" : bare ? Style.pick(Style.theme.components["text.link"].textColors, vstate, "#fff")
                                                           : Style.pick(spec.textColors, vstate, "#fff")

    Rectangle {
        readonly property real r: Style.round(root.spec.radius, width, height)
        anchors.fill: parent
        visible: root.tex === "" && !root.bare
        color: root.danger ? (root.hovered && root.enabled ? Style.dangerHover : Style.danger) : Style.pick(root.spec.colors, root.vstate, "transparent")
        border.color: root.danger ? Qt.lighter(color, 1.55) : Style.pick(root.spec.borderColors, root.vstate, "transparent")
        border.width: root.spec.borderWidth
        radius: r
        topLeftRadius: root.flatLeft ? 0 : r
        bottomLeftRadius: topLeftRadius
        topRightRadius: root.flatRight ? 0 : r
        bottomRightRadius: topRightRadius
        opacity: root.spec.opacity * (root.danger && !root.enabled ? 0.5 : 1)
    }
    BorderImage {
        anchors.fill: parent
        visible: root.tex !== ""
        source: root.tex
        border.left: root.spec.slice[0]
        border.top: root.spec.slice[1]
        border.right: root.spec.slice[2]
        border.bottom: root.spec.slice[3]
        smooth: true
    }
    Rectangle {      // focus ring: only while keyboard-focused
        anchors.fill: parent
        anchors.margins: -4
        visible: root.activeFocus          // a click does not give focus: only the keyboard does
        color: "transparent"
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        border.width: 2
        radius: Style.round(root.spec.radius, width, height)
    }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8
        SkinGlyph {
            id: mark
            visible: root.glyph !== "" && !root.loading
            kind: root.glyph === "" ? "folder" : root.glyph
            size: root.iconSize + 2
            color: root.ink
            anchors.verticalCenter: parent.verticalCenter
        }
        SkinIcon {
            visible: root.iconKind !== ""
            kind: root.iconKind === "" ? "icon.refresh" : root.iconKind
            size: root.iconSize
            anchors.verticalCenter: parent.verticalCenter
        }
        SkinSpinner { visible: root.loading; size: root.spec.font.size + 3; color: root.ink; anchors.verticalCenter: parent.verticalCenter }
        Text {
            visible: root.text !== "" && !root.iconOnly
            text: root.loading ? Style.withoutDots(root.text) : root.text
            color: root.ink
            font.family: root.fontFamily !== "" ? root.fontFamily : root.spec.font.family
            font.pixelSize: root.spec.font.size
            font.weight: root.spec.font.bold ? Font.DemiBold : Font.Normal
            font.underline: root.kind === "button.link"          // text that is a link says so
            anchors.verticalCenter: parent.verticalCenter
            renderType: Text.QtRendering
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor; enabled: root.enabled }
    TapHandler { id: tap; enabled: root.enabled; gesturePolicy: root.ownTap ? TapHandler.ReleaseWithinBounds : TapHandler.DragThreshold; onTapped: { root.clicked(); if (root.glyph === "refresh") spin.start() } }
    SkinToolTipArea { visible: root.iconOnly; tip: root.iconOnly ? root.text : "" }
    // a refresh arrow answers a click with one full turn, so the click is seen to do something
    NumberAnimation { id: spin; objectName: "iconSpin"; target: mark; property: "rotation"; from: 0; to: 360; duration: 700; easing.type: Easing.InOutQuad
                      onFinished: { mark.rotation = 0; if (root.busy) start() } }
    onBusyChanged: if (busy && glyph === "refresh" && !spin.running) spin.start()
}
