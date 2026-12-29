import QtQuick

// A small line icon drawn in the text colour it is given (so it suits every skin, light or dark, with no image per skin).
// kind: "shield-check" | "stethoscope" | "activity" | "folder" | "file-text" | "arrow-left" | "play" | "export" | "reset" | "friends" | "hide-right". Drawn on a 24 x 24 grid, scaled to `size`.
Canvas {
    id: root
    property string kind: "folder"
    property int size: 16
    property color color: "#ffffff"
    width: size
    height: size
    onKindChanged: requestPaint()
    onColorChanged: requestPaint()
    onSizeChanged: requestPaint()
    onPaint: {
        var c = getContext("2d")
        c.reset()
        c.scale(width / 24, height / 24)
        c.strokeStyle = root.color
        c.fillStyle = root.color
        c.lineWidth = 2
        c.lineCap = "round"
        c.lineJoin = "round"
        c.beginPath()
        if (kind === "shield-check") {
            c.moveTo(12, 3); c.lineTo(19, 5.5); c.lineTo(19, 11.5)
            c.bezierCurveTo(19, 16.5, 15.5, 19.5, 12, 21)
            c.bezierCurveTo(8.5, 19.5, 5, 16.5, 5, 11.5)
            c.lineTo(5, 5.5); c.closePath()
            c.moveTo(9, 12); c.lineTo(11, 14); c.lineTo(15, 10)
        } else if (kind === "stethoscope") {
            c.moveTo(6, 3.5); c.lineTo(6, 10)
            c.bezierCurveTo(6, 14.5, 9, 16, 12, 16)
            c.bezierCurveTo(15, 16, 18, 14.5, 18, 10)
            c.lineTo(18, 3.5)
            c.moveTo(12, 16); c.lineTo(12, 18.5)
            c.moveTo(14.5, 20.5); c.arc(12, 20.5, 2.5, 0, Math.PI * 2)
        } else if (kind === "activity") {
            c.moveTo(3, 12); c.lineTo(7, 12); c.lineTo(10, 4); c.lineTo(14, 20); c.lineTo(17, 12); c.lineTo(21, 12)
        } else if (kind === "arrow-left") {
            c.moveTo(19, 12); c.lineTo(5, 12)
            c.moveTo(11, 5.5); c.lineTo(4.5, 12); c.lineTo(11, 18.5)
        } else if (kind === "play") {                                     // a solid right-pointing triangle
            c.moveTo(7, 4); c.lineTo(19.5, 12); c.lineTo(7, 20); c.closePath()
            c.fill()
        } else if (kind === "export") {                                   // an arrow leaving a tray
            c.moveTo(12, 15); c.lineTo(12, 3.5)
            c.moveTo(7.5, 8); c.lineTo(12, 3.5); c.lineTo(16.5, 8)
            c.moveTo(5, 14); c.lineTo(5, 20); c.lineTo(19, 20); c.lineTo(19, 14)
        } else if (kind === "reset") {                                    // an arrow running back round (counter-clockwise)
            c.arc(12, 12, 9, Math.PI, -2.39, true)
            c.lineTo(3, 8)
            c.moveTo(3, 3); c.lineTo(3, 8); c.lineTo(8, 8)
        } else if (kind === "friends") {                                  // two people, the second half behind the first
            c.arc(9, 8, 4, 0, Math.PI * 2)
            c.moveTo(2, 20.5); c.bezierCurveTo(2, 12.8, 16, 12.8, 16, 20.5)
            c.moveTo(16, 4.4); c.bezierCurveTo(20.4, 5.2, 20.4, 10.8, 16, 11.6)
            c.moveTo(19, 14.6); c.bezierCurveTo(21, 15.7, 22, 17.6, 22, 20.5)
        } else if (kind === "hide-right") {                               // an arrow pushing against the right edge
            c.moveTo(3, 12); c.lineTo(15, 12)
            c.moveTo(10, 6.5); c.lineTo(15.5, 12); c.lineTo(10, 17.5)
            c.moveTo(20.5, 4.5); c.lineTo(20.5, 19.5)
        } else if (kind === "file-text") {
            c.moveTo(6, 3); c.lineTo(14, 3); c.lineTo(19, 8); c.lineTo(19, 21); c.lineTo(6, 21); c.closePath()
            c.moveTo(14, 3); c.lineTo(14, 8); c.lineTo(19, 8)
            c.moveTo(9, 13); c.lineTo(16, 13)
            c.moveTo(9, 17); c.lineTo(16, 17)
        } else {                                                          // folder
            c.moveTo(3, 6); c.lineTo(9, 6); c.lineTo(11, 8.5); c.lineTo(21, 8.5); c.lineTo(21, 19); c.lineTo(3, 19); c.closePath()
        }
        c.stroke()
    }
}
