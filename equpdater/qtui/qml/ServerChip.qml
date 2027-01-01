import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// The footer chip, right of the round buttons: a status dot and the number of players online. Click for the
// per-realm status. Green: every realm confirmed online. Red: every realm confirmed
// offline. Yellow: anything else, including old, missing or unknown data (EqUpdater
// never reports an outage because it could not fetch an update).
Item {
    id: root
    objectName: "serverChip"
    visible: server.enabled
    implicitWidth: row.implicitWidth + 10
    implicitHeight: 31                       // the footer icons' height, so their middles line up
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: server.summary
    Keys.onSpacePressed: toggle()
    Keys.onReturnPressed: toggle()

    // The same drop-down behaviour as the Font and Skin selectors: this button opens it and closes it, a press anywhere
    // else or Escape closes it, opening another drop-down closes this one, and it stays inside the window.
    function toggle() {
        if (pop.showing) { pop.close(); return }
        if (Style.openSelect && Style.openSelect !== pop) Style.openSelect.close()
        server.refresh()
        pop.open()                           // (placed as it opens and whenever the content changes size: its real size is only known once it is open)
    }
    function place() {
        var ov = C.Overlay.overlay
        if (!ov) return
        var top = root.mapToItem(ov, 0, 0).y, left = root.mapToItem(ov, 0, 0).x
        var margin = 8, gap = 8
        var above = top - gap - margin, below = ov.height - (top + root.height) - gap - margin
        var natural = panel.implicitHeight
        if (natural <= 0) return
        var up = natural <= above || above >= below
        pop.height = Math.min(natural, Math.max(60, up ? above : below))
        pop.y = up ? -pop.height - gap : root.height + gap
        var x = Math.max(6, Math.min(left + root.width - pop.width, ov.width - pop.width - 6))
        pop.x = x - left
    }

    function dotColour(state) {
        var c = Style.theme.components
        return state === "online" ? "#3ddc84" : state === "offline" ? "#ef5350" : "#eec626"
    }

    // the same three colours as words: darker on a light skin, so they stay readable
    function inkColour(state) {
        var c = Qt.color(dotColour(state))
        return Qt.color(Style.pick(Style.theme.components["window"].colors, "normal", "#000")).hslLightness > 0.6 ? Qt.darker(c, 1.8) : c
    }

    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        spacing: 6
        Rectangle {
            objectName: "serverDot"
            property string state: server.dot
            width: 11; height: 11; radius: 5.5
            anchors.verticalCenter: parent.verticalCenter
            color: root.dotColour(state)
            border.width: 1
            border.color: Qt.darker(color, 1.4)
        }
        SkinText { kind: "text.dim"; text: server.chipText; anchors.verticalCenter: parent.verticalCenter
                   font.pixelSize: Math.round(Style.theme.fonts.dim.size * 1.2)
                   objectName: "serverChipText"
                   SkinAppear { watch: server.chipText } }
    }
    SkinToolTipArea { tip: pop.showing ? "" : app.t("Server Population") }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.toggle() }

    SkinPopup {
        id: pop
        parent: root                         // a press on the chip is not "outside": the click that follows toggles it
        modal: false
        focus: true                          // so Escape reaches it
        padding: 0
        closePolicy: C.Popup.CloseOnEscape | C.Popup.CloseOnPressOutsideParent
        background: Item {}
        width: 320
        onShowingChanged: if (showing) { Style.openSelect = pop; Qt.callLater(root.place) }
        onOpened: root.place()
        onClosed: if (Style.openSelect === pop) Style.openSelect = null
        // The size depends on what the panel holds: data arriving while it is open, or the first layout of the wrapped heading, must resize it.
        Connections {
            target: panel
            enabled: pop.showing
            function onImplicitHeightChanged() { Qt.callLater(root.place) }
        }
        Connections {
            target: C.Overlay.overlay
            enabled: pop.showing
            function onHeightChanged() { Qt.callLater(root.place) }
            function onWidthChanged() { Qt.callLater(root.place) }
        }
        contentItem: SkinPanel {
            id: panel
            objectName: "serverPopover"
            kind: "dialog"
            implicitHeight: col.implicitHeight + padTop + padBottom
            Column {
                id: col
                width: parent.width
                spacing: 6
                SkinHeading { labelName: "serverSummary"; width: parent.width; glyph: "globe"; text: server.summary
                              tint: server.summaryState === "" ? "transparent" : root.inkColour(server.summaryState) }
                Repeater {
                    model: server.lines
                    Column {
                        width: col.width
                        spacing: col.spacing
                        SkinDivider { objectName: "serverRule"; visible: modelData.rule === true; width: parent.width }
                      Row {
                        width: col.width
                        SkinBusyText { objectName: "serverLabel"; width: parent.width * (modelData.value ? 0.55 : 1); kind: modelData.tone === "dim" ? "text.dim" : "text.body"
                                   wrapMode: Text.Wrap; words: modelData.label }
                        SkinText { objectName: "serverValue"; visible: text !== ""; width: parent.width * 0.45; kind: modelData.tone === "dim" ? "text.dim" : "text.body"
                                   elide: Text.ElideRight; horizontalAlignment: Text.AlignRight; text: modelData.value
                                   Binding on color { when: !!modelData.state; value: root.inkColour(modelData.state || "degraded") } }
                      }
                    }
                }
                SkinText {
                    objectName: "serverSourceLink"
                    kind: "text.link"
                    font.underline: true
                    text: app.t("Open source") + " ↗"
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    TapHandler { onTapped: server.openSource() }
                    Accessible.role: Accessible.Link
                    Accessible.name: text
                }
            }
        }
    }
}
