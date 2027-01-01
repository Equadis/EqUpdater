import QtQuick
import EqUi

// Fades an item in when it is shown, and again when `watch` changes (a new message in the same place). Put one inside the item.
// Not for an item whose opacity is bound to something: the fade would break the binding.
Connections {
    id: root
    property var watch
    property NumberAnimation fade: NumberAnimation { target: root.target; property: "opacity"; from: 0; to: 1
                                                     duration: Style.move; easing.type: Easing.OutCubic }
    function play() { if (target && target.visible && Style.quick > 0) fade.restart() }
    function onVisibleChanged() { play() }
    property QtObject watcher: QtObject { property var value: root.watch; onValueChanged: root.play() }
}
