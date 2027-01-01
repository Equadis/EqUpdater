import QtQuick
import EqUi

// Rows making room for others, or closing up, slide there. One still fading in when it is moved finishes visible.
Transition {
    NumberAnimation { properties: "x,y"; duration: Style.move; easing.type: Easing.OutCubic }
    NumberAnimation { property: "opacity"; to: 1; duration: Style.quick }
}
