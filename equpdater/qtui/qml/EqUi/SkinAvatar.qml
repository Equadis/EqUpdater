import QtQuick
import EqUi

// A round profile picture: drawn through a circular clip (a Rectangle's `clip` only cuts to a box, which left square pictures).
// A Canvas is used on purpose: shader effects and layers do not exist on Qt's software renderer (virtual machines, CI), and the
// picture must show everywhere. Pictures are square (the account site crops them), so the whole image fills the circle.
// The first letter of the name shows until the picture has loaded. Size comes from width/height.
Item {
    id: root
    property url source
    property string letter: "?"
    property bool ready: false
    implicitWidth: 28; implicitHeight: 28

    Rectangle {                                       // the disc behind the letter
        anchors.fill: parent; radius: width / 2
        color: Style.pick(Style.theme.components["button"].colors, "normal", "#333")
        SkinText { anchors.centerIn: parent; visible: !root.ready; text: root.letter; font.weight: Font.DemiBold }
    }
    Canvas {
        id: cv
        objectName: "avatarPicture"
        anchors.fill: parent
        renderTarget: Canvas.Image
        visible: root.ready
        SkinAppear {}                             // the picture comes in over the letter
        property url shown: ""                        // the address last drawn
        function load() {
            root.ready = false
            shown = ""
            if (root.source.toString() === "") { requestPaint(); return }
            if (isImageLoaded(root.source)) { shown = root.source; root.ready = true; requestPaint(); return }   // (already in the cache: no signal comes)
            loadImage(root.source)
        }
        Connections { target: root; function onSourceChanged() { cv.load() } }
        Component.onCompleted: load()
        onImageLoaded: { if (isImageLoaded(root.source)) { shown = root.source; root.ready = true } requestPaint() }
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            if (shown.toString() === "" || !isImageLoaded(shown)) return
            ctx.save()
            ctx.beginPath()
            ctx.arc(width / 2, height / 2, Math.min(width, height) / 2, 0, 2 * Math.PI)
            ctx.clip()
            ctx.drawImage(shown, 0, 0, width, height)
            ctx.restore()
        }
    }
    Rectangle {                                       // the ring
        anchors.fill: parent; radius: width / 2; color: "transparent"
        border.width: 1
        border.color: Style.pick(Style.theme.components["button"].borderColors, "normal", "#555")
    }
}
