import QtQuick
import EqUi

// A row leaving a list fades out.
Transition {
    NumberAnimation { property: "opacity"; to: 0; duration: Style.quick; easing.type: Easing.OutCubic }
}
