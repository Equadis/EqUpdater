import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Every menu and drop-down: it fades in and grows the last bit out of the control it belongs to, and fades out faster.
// `showing` is true from the click that opens it to the click that closes it (Qt's own `opened` waits for the movement to end).
C.Popup {
    id: root
    property bool showing: false
    property bool fromBelow: y < 0                           // it opens upwards, so it grows from its bottom edge
    transformOrigin: fromBelow ? C.Popup.Bottom : C.Popup.Top
    onAboutToShow: showing = true
    onAboutToHide: showing = false
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Style.quick; easing.type: Easing.OutCubic }
        NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: Style.quick; easing.type: Easing.OutCubic }
    }
    exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: Style.quick * 0.7; easing.type: Easing.OutCubic } }
}
