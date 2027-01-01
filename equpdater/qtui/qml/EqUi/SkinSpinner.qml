import QtQuick
import EqUi

// A ring that goes round while something is loading, breathing between full and half opacity.
Canvas {
    id: root
    objectName: "spinner"
    property color color: "#ffffff"
    property real size: 16
    width: size; height: size
    antialiasing: true
    onColorChanged: requestPaint()
    onSizeChanged: requestPaint()
    onPaint: {
        var c = getContext("2d"), w = Math.max(2, size * 0.15), r = (size - w) / 2, m = size / 2
        c.reset()
        c.lineWidth = w
        c.strokeStyle = Qt.rgba(color.r, color.g, color.b, 0.25)
        c.beginPath(); c.arc(m, m, r, 0, 2 * Math.PI); c.stroke()
        c.strokeStyle = color
        c.lineCap = "round"
        c.beginPath(); c.arc(m, m, r, -Math.PI / 2, Math.PI * 0.75); c.stroke()
    }
    NumberAnimation on rotation { running: root.visible; from: 0; to: 360; duration: 900; loops: Animation.Infinite }
    SequentialAnimation on opacity {
        running: root.visible; loops: Animation.Infinite
        NumberAnimation { from: 1; to: 0.5; duration: 700; easing.type: Easing.InOutSine }
        NumberAnimation { from: 0.5; to: 1; duration: 700; easing.type: Easing.InOutSine }
    }
}
