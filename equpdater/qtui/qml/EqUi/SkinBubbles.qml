import QtQuick
import EqUi

// The bubbles rising behind a window, in a skin that has them (`background.bubbles` is their colour). They follow the "Animated
// background" setting and pause with it; still, they are just drawn. One slow timer moves them all: twelve steps a second is
// enough for something this slow, and nothing runs while the window is closed.
Item {
    id: root
    property color color: "#8fc4ee"
    property bool moving: settings.animatedBackground && app.animationsActive
    readonly property int count: Math.max(5, Math.min(18, Math.round(width * height / 16000)))
    function place(b, anywhere) {
        b.r = 3 + Math.random() * 7
        b.speed = 1.2 + Math.random() * 2.4
        b.x = b.r + Math.random() * Math.max(1, width - 4 * b.r)
        b.y = anywhere ? Math.random() * height : height - 2 * b.r
    }
    Repeater {
        id: all
        model: root.count
        Rectangle {
            property real r: 4
            property real speed: 1
            width: 2 * r; height: 2 * r; radius: r
            color: "transparent"
            border { width: 1; color: root.color }
            // they appear at the bottom and are gone by the top, so none is ever cut off at the rounded edge
            opacity: 0.4 * Math.max(0, Math.min(1, y / 40, (root.height - y - height) / 24))
            Component.onCompleted: root.place(this, true)
        }
    }
    onWidthChanged: scatter()
    onHeightChanged: scatter()
    function scatter() { for (var i = 0; i < all.count; i++) if (all.itemAt(i)) place(all.itemAt(i), true) }
    Timer {
        objectName: "bubbleTimer"
        interval: 83; repeat: true
        running: root.visible && root.moving
        onTriggered: {
            for (var i = 0; i < all.count; i++) {
                var b = all.itemAt(i)
                if (!b) continue
                b.y -= b.speed
                if (b.y < 0) root.place(b, false)
            }
        }
    }
}
