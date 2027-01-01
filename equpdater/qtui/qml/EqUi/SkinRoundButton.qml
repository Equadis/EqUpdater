import QtQuick
import EqUi

// A round button of the footer: a filled disc in the colours of PLAY (`kind`: a button component of the skin) and one glyph on it.
// `faded`: what it stands for is not here yet, or there is nothing to do; it can still be clicked. `badge`: how many.
// `busy`: the arrow turns while its work goes on, and it takes no click. `ok`: a green disc with a white tick (all is well here).
// `update`: a blue disc with a download arrow, in place of the "!" or the tick (a newer version is out).
Item {
    id: root
    property string kind: "button.play"
    property string glyph: ""
    property string tip: ""
    property bool faded: false
    property bool busy: false
    property bool alert: false               // a red "!": something here needs the player
    property bool ok: false                  // a green tick: it is installed and well
    property bool update: false
    property int badge: 0
    property real size: 42
    property int glyphSize: Math.round(size * 0.52)
    readonly property var spec: Style.theme.components[kind]
    readonly property string vstate: Style.stateOf(enabled, tap.pressed, false, hover.hovered)
    readonly property color ink: Style.pick(spec.textColors, vstate, "#000")
    signal clicked()
    signal menuRequested()

    implicitWidth: size
    implicitHeight: size
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: tip
    Keys.onSpacePressed: click()
    Keys.onReturnPressed: click()
    Keys.onMenuPressed: menuRequested()
    function click() { if (enabled && !busy) clicked() }

    Item {
        anchors.fill: parent
        opacity: root.faded && !root.busy ? (hover.hovered || root.activeFocus ? 0.75 : 0.45) : 1
        Behavior on opacity { NumberAnimation { duration: Style.quick; easing.type: Easing.OutCubic } }
        Rectangle {
            objectName: "disc"
            anchors.fill: parent
            radius: width / 2
            color: Style.pick(root.spec.colors, root.vstate, "transparent")
            border.color: Style.pick(root.spec.borderColors, root.vstate, "transparent")
            border.width: root.spec.borderWidth
        }
        SkinGlyph {
            anchors.centerIn: parent
            visible: !root.busy
            kind: root.glyph
            size: root.glyphSize
            color: root.ink
        }
        SkinGlyph {
            objectName: "turning"
            anchors.centerIn: parent
            visible: root.busy
            kind: "refresh"
            size: root.glyphSize
            color: root.ink
            NumberAnimation on rotation { running: root.busy; from: 0; to: 360; duration: 1000; loops: Animation.Infinite }
            onVisibleChanged: if (!visible) rotation = 0
        }
    }
    Rectangle {
        objectName: "roundBadge"
        visible: (root.badge > 0 || root.alert) && !root.busy && !root.update
        SkinAppear {}
        anchors { right: parent.right; top: parent.top; rightMargin: -5; topMargin: -4 }
        width: Math.max(18, number.implicitWidth + 10); height: 18; radius: 9
        color: root.alert ? "#ed4245" : Style.pick(Style.theme.components["badge"].colors, "normal", "#fa0")
        border.width: 1
        border.color: Style.pick(Style.theme.components["window"].colors, "normal", "#000")
        Text {
            id: number
            anchors.centerIn: parent
            text: root.alert ? "!" : Math.min(99, root.badge)
            color: root.alert ? "#ffffff" : Style.on(parent.color)
            font.pixelSize: 11
            font.weight: Font.DemiBold
        }
    }
    Rectangle {
        objectName: "okBadge"
        visible: root.ok && !root.alert && !root.update && root.badge === 0 && !root.busy
        SkinAppear {}
        anchors { right: parent.right; top: parent.top; rightMargin: -5; topMargin: -4 }
        width: 18; height: 18; radius: 9
        color: "#3ba55d"
        border.width: 1
        border.color: Style.pick(Style.theme.components["window"].colors, "normal", "#000")
        SkinGlyph { anchors.centerIn: parent; kind: "check"; size: 11; color: "#ffffff" }
    }
    Rectangle {
        objectName: "updateBadge"
        visible: root.update && !root.busy
        SkinAppear {}
        anchors { right: parent.right; top: parent.top; rightMargin: -5; topMargin: -4 }
        width: 18; height: 18; radius: 9
        color: Style.pick(Style.theme.components["button.update"].colors, "normal", "#5865f2")
        border.width: 1
        border.color: Style.pick(Style.theme.components["window"].colors, "normal", "#000")
        SkinGlyph { anchors.centerIn: parent; kind: "download"; size: 11; color: Style.pick(Style.theme.components["button.update"].textColors, "normal", "#fff") }
    }
    Rectangle {      // focus ring: only while keyboard-focused
        anchors.fill: parent
        anchors.margins: -4
        visible: root.activeFocus
        color: "transparent"
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        border.width: 2
        radius: width / 2
    }
    HoverHandler { id: hover; enabled: root.enabled; cursorShape: Qt.PointingHandCursor }
    TapHandler { id: tap; enabled: root.enabled; onTapped: root.click() }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: root.menuRequested() }
    SkinToolTipArea { tip: root.tip }
}
