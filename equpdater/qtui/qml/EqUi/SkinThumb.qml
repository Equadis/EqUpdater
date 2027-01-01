import QtQuick
import EqUi

// The filled pill under the chosen one of a few things. It slides from where it is to `target`, from wherever a new choice catches it;
// at rest it simply is where the target is, so it needs no help when the target moves or grows.
Rectangle {
    id: root
    property Item target: null
    property Item at: null                    // the target it is on, or on its way to
    property rect from
    property real part: 1                     // how far along it is
    function lerp(a, b) { return a + (b - a) * part }
    visible: at !== null
    x: at ? lerp(from.x, at.x) : 0
    y: at ? lerp(from.y, at.y) : 0
    width: at ? lerp(from.width, at.width) : 0
    height: at ? lerp(from.height, at.height) : 0
    radius: height / 2
    color: Style.accent
    onTargetChanged: {
        slide.stop()
        from = Qt.rect(x, y, width, height)
        var travels = at !== null && target !== null && Style.move > 0
        part = travels ? 0 : 1
        at = target
        if (travels) slide.start()
    }
    NumberAnimation { id: slide; target: root; property: "part"; to: 1; duration: Style.move; easing.type: Easing.OutCubic }
}
