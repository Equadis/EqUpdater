import QtQuick
import EqUi

// A row new to a list fades in.
Transition {
    NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Style.move; easing.type: Easing.OutCubic }
}
