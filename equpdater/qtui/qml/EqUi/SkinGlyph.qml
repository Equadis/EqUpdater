import QtQuick
import EqUi

// A small line icon drawn in the text colour it is given (so it suits every skin, light or dark, with no image per skin).
// `kind` is a name in Glyphs.qml.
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
        if (Glyphs.bodies[kind]) { c.path = Glyphs.bodies[kind]; c.fill() }
        if (kind === "discord") c.lineWidth = 0.6                 // a filled mark with two eyes: a thick outline would close them
        c.path = Glyphs.paths[kind] || Glyphs.paths["folder"]
        if (Glyphs.solid.indexOf(kind) >= 0) c.fill()
        c.stroke()
    }
}
