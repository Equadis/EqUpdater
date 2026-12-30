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
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Style.quick; easing.type: Easing.OutCubic } }
    leftPadding: 11
    rightPadding: 11
    topPadding: 7 + (above ? 0 : arrowH)
    bottomPadding: 7 + (above ? arrowH : 0)
    width: Math.min(300, Math.ceil(Math.max(metrics.advanceWidth, metrics.boundingRect.width)) + leftPadding + rightPadding + 2)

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
    background: Canvas {
        // Body and pointer are ONE outline (one fill, one stroke): there is no seam where the arrow joins the body.
        id: shape
        objectName: "tipShape"
        readonly property color fill: Style.pick(tt.spec.colors, "normal", "#222")
        readonly property color line: Style.pick(tt.spec.borderColors, "normal", "#444")
        onFillChanged: requestPaint()
        onLineChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections { target: tt; function onAboveChanged() { shape.requestPaint() } function onPointerXChanged() { shape.requestPaint() } }
        onPaint: {
            var c = getContext("2d")
            c.reset()
            var w = width, h = height, ah = tt.arrowH, aw = tt.arrowW, r = 8, o = 0.5
            var top = tt.above ? 0 : ah, bot = tt.above ? h - ah : h
            var px = Math.max(aw / 2 + r, Math.min(tt.pointerX, w - aw / 2 - r))
            c.beginPath()
            c.moveTo(r + o, top + o)
            if (!tt.above) { c.lineTo(px - aw / 2, top + o); c.lineTo(px, o); c.lineTo(px + aw / 2, top + o) }
            c.lineTo(w - r - o, top + o)
            c.arcTo(w - o, top + o, w - o, top + r + o, r)
            c.lineTo(w - o, bot - r - o)
            c.arcTo(w - o, bot - o, w - r - o, bot - o, r)
            if (tt.above) { c.lineTo(px + aw / 2, bot - o); c.lineTo(px, h - o); c.lineTo(px - aw / 2, bot - o) }
            c.lineTo(r + o, bot - o)
            c.arcTo(o, bot - o, o, bot - r - o, r)
            c.lineTo(o, top + r + o)
            c.arcTo(o, top + o, r + o, top + o, r)
            c.closePath()
            c.fillStyle = fill
            c.fill()
            c.strokeStyle = line
            c.lineWidth = 1
            c.stroke()
        }
    }
}
