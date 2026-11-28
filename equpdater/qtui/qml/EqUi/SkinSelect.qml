import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// A compact drop-down: the current choice on a skinned button, the choices in a skinned list. The one
// drop-down for every selector (skin, font, language):
//   * the button toggles it; a press anywhere else, Escape, or choosing an option closes it;
//   * opening one closes any other (Style.openSelect);
//   * it opens downwards, or upwards when there is more room above, never taller than the room it has,
//     and scrolls inside when the options do not fit; it follows window resizes.
// options: [{id, label, flag?, family?, enabled?}]. `flag` is a file name in qml/flags; `family`
// draws that option in its own typeface (the font selector), whatever font is in use.
Item {
    id: root
    property var options: []
    property string current: ""
    property real controlWidth: 200
    signal chosen(string id)
    readonly property var spec: Style.theme.components["button"]
    readonly property var currentOption: {
        for (var i = 0; i < options.length; i++) if (options[i].id === current) return options[i]
        return options.length ? options[0] : ({ label: "" })
    }
    readonly property bool opened: pop.opened
    readonly property bool openUp: pop.y < 0
    property double closedAt: 0            // when a press elsewhere (not our own close) closed it
    property bool closingByUs: false
    function toggle() {
        if (pop.opened) root.close()
        else if (Date.now() - closedAt < 250) { }       // this very click's press just closed it
        else root.open()
    }
    function open() {
        if (Style.openSelect && Style.openSelect !== root) Style.openSelect.close()
        Style.openSelect = root
        place()
        pop.open()
    }
    function close() { closingByUs = true; pop.close() }
    // Choose the side with more room and a height that fits it, in window coordinates.
    function place() {
        var ov = C.Overlay.overlay
        if (!ov) return
        var top = button.mapToItem(ov, 0, 0).y
        var margin = 8, gap = 2
        var below = ov.height - (top + button.height) - gap - margin
        var above = top - gap - margin
        var natural = list.contentHeight + pop.topPadding + pop.bottomPadding
        var up = natural > below && above > below
        var room = Math.max(60, up ? above : below)
        pop.height = Math.min(natural, room)
        pop.y = up ? -pop.height - gap : button.height + gap
    }
    Connections {
        target: C.Overlay.overlay
        enabled: pop.opened
        function onHeightChanged() { Qt.callLater(root.place) }      // after the window has laid itself out again
        function onWidthChanged() { Qt.callLater(root.place) }
    }
    // While open, keep the placement right when the button moves (a resize, a scrolled page).
    Timer { interval: 100; repeat: true; running: pop.opened; onTriggered: root.place() }
    Component.onCompleted: Style.selects = Style.selects.concat([root])
    Component.onDestruction: Style.selects = Style.selects.filter(function (s) { return s !== root })
    implicitWidth: controlWidth
    implicitHeight: 28
    width: controlWidth
    height: 28

    SkinButton {
        id: button
        anchors.fill: parent
        iconKind: ""
        onClicked: root.toggle()
        text: ""
        // the label row is drawn here so a flag and a typeface can sit in it
        Row {
            anchors { left: parent.left; leftMargin: 8; right: arrow.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
            spacing: 8
            Image {
                visible: !!root.currentOption.flag
                source: root.currentOption.flag ? Qt.resolvedUrl("../flags/" + root.currentOption.flag + ".png") : ""
                width: 24; height: 16; sourceSize.width: 48; sourceSize.height: 32
                anchors.verticalCenter: parent.verticalCenter
                smooth: true
            }
            Text {
                text: root.currentOption.label
                width: parent.width - (root.currentOption.flag ? 32 : 0)
                elide: Text.ElideRight
                anchors.verticalCenter: parent.verticalCenter
                color: Style.pick(button.spec.textColors, button.vstate, "#fff")
                font.family: root.currentOption.family ? root.currentOption.family : button.spec.font.family
                font.pixelSize: button.spec.font.size
                renderType: Text.QtRendering
            }
        }
        SkinIcon { id: arrow; kind: "icon.arrow-down"; size: 10
                   anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } }
    }

    C.Popup {
        id: pop
        parent: button
        y: button.height + 2
        width: Math.max(button.width, 180)
        padding: Style.theme.components["menu"].padding[0]
        focus: true
        // Qt closes it on a press anywhere else, including on the button itself: that press has already
        // closed it when the click arrives, so the click must not open it again (see toggle()).
        closePolicy: C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutside
        modal: false
        onClosed: { root.closedAt = root.closingByUs ? 0 : Date.now(); root.closingByUs = false; if (Style.openSelect === root) Style.openSelect = null }
        background: Rectangle {
            color: Style.pick(Style.theme.components["menu"].colors, "normal", "#222")
            border.color: Style.pick(Style.theme.components["menu"].borderColors, "normal", "#444")
            border.width: Style.theme.components["menu"].borderWidth
            radius: Style.theme.components["menu"].radius
        }
        contentItem: ListView {
            id: list
            objectName: "selectList"
            clip: true
            model: root.options
            boundsBehavior: Flickable.StopAtBounds
            interactive: contentHeight > height
            implicitHeight: contentHeight
            C.ScrollBar.vertical: SkinScrollBar {}
            delegate: Item {
                objectName: "selectOption"
                readonly property string label: modelData.label
                readonly property string optionId: modelData.id
                width: list.width
                height: Style.theme.components["menu.item"].minHeight
                readonly property bool usable: modelData.enabled !== false
                Rectangle {
                    anchors.fill: parent
                    color: Style.pick(Style.theme.components["menu.item"].colors,
                                      ma.containsMouse && parent.usable ? "hover" : "normal", "transparent")
                }
                Row {
                    x: 10; anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    Image {
                        visible: !!modelData.flag
                        source: modelData.flag ? Qt.resolvedUrl("../flags/" + modelData.flag + ".png") : ""
                        width: 24; height: 16; sourceSize.width: 48; sourceSize.height: 32
                        anchors.verticalCenter: parent.verticalCenter
                        smooth: true
                    }
                    Text {
                        text: modelData.label
                        anchors.verticalCenter: parent.verticalCenter
                        color: Style.pick(Style.theme.components["menu.item"].textColors,
                                          !parent.parent.usable ? "disabled" : modelData.id === root.current ? "selected" : "normal",
                                          Style.pick(Style.theme.components["text.body"].textColors, "normal", "#fff"))
                        font.family: modelData.family ? modelData.family : Style.theme.fonts.body.family
                        font.pixelSize: Style.theme.fonts.body.size
                        font.bold: modelData.id === root.current
                        renderType: Text.QtRendering
                    }
                }
                MouseArea {
                    id: ma
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: parent.usable
                    onClicked: { root.close(); root.chosen(modelData.id) }
                }
            }
        }
    }
}
