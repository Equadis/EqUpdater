import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// THE tooltip (SkinToolTipArea and SkinIconButton both use it): centred on the control it belongs to, with a small pointer towards it,
// above or below depending on room, kept inside the window (the pointer keeps aiming at the control when the tip has to shift).
C.ToolTip {
    id: tt
    objectName: "skinTip"
    property Item target: null                       // the control (the tip is a child of it)
    readonly property var spec: Style.theme.components["tooltip"]
    readonly property real arrowH: 8
    readonly property real arrowW: 18
    readonly property real margin: 6                 // the least distance to keep from the window's edge
    property bool above: true
    property real pointerX: width / 2                // where the pointer is, in the tip's own coordinates
    parent: target
    visible: true
    delay: 450
    leftPadding: 9
    rightPadding: 9
    topPadding: 5 + (above ? 0 : arrowH)
    bottomPadding: 5 + (above ? arrowH : 0)
    width: Math.min(300, Math.ceil(metrics.advanceWidth) + leftPadding + rightPadding + 2)

    TextMetrics {
        id: metrics
        text: tt.text
        font.family: Style.theme.fonts.dim.family
        font.pixelSize: Style.theme.fonts.dim.size
    }

    // Choose the side with room, centre on the control, clamp into the window, aim the pointer at the control's centre.
    function place() {
        var ov = C.Overlay.overlay
        if (!ov || !target) return
        var tl = target.mapToItem(ov, 0, 0)
        var gap = 2
        var spaceAbove = tl.y - margin
        var spaceBelow = ov.height - (tl.y + target.height) - margin
        above = spaceAbove >= height + gap || spaceAbove >= spaceBelow
        var centre = tl.x + target.width / 2
        var left = Math.max(margin, Math.min(centre - width / 2, ov.width - width - margin))
        x = left - tl.x
        y = above ? -height - gap : target.height + gap
        pointerX = Math.max(arrowW, Math.min(centre - left, width - arrowW))
    }
    onAboutToShow: place()
    onWidthChanged: place()
    onHeightChanged: place()
    onAboveChanged: place()
    Connections {
        target: C.Overlay.overlay
        enabled: tt.visible
        function onWidthChanged() { tt.place() }
        function onHeightChanged() { tt.place() }
    }

    contentItem: Text {
        text: tt.text
        wrapMode: Text.Wrap
        color: Style.pick(tt.spec.textColors, "normal", "#fff")
        font.family: Style.theme.fonts.dim.family
        font.pixelSize: Style.theme.fonts.dim.size
    }
    background: Item {
        // The pointer: a square turned 45 degrees, half hidden under the body, so what shows is a triangle bordered on its two outer sides.
        Rectangle {
            id: pointer
            objectName: "tipPointer"
            width: 12
            height: 12
            rotation: 45
            x: tt.pointerX - width / 2
            y: (tt.above ? body.height : tt.arrowH) - height / 2
            color: body.color
            border.color: body.border.color
            border.width: 1
        }
        Rectangle {
            id: body
            x: 0
            y: tt.above ? 0 : tt.arrowH
            width: parent.width
            height: parent.height - tt.arrowH
            color: Style.pick(tt.spec.colors, "normal", "#222")
            border.color: Style.pick(tt.spec.borderColors, "normal", "#444")
            border.width: 1
            radius: 3
        }
    }
}
