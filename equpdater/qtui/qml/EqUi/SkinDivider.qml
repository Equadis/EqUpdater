import QtQuick
import EqUi

// The thin rule between rows and sections.
Rectangle {
    width: parent ? parent.width : 0
    height: 1
    color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444")
}
