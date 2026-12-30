import QtQuick
import EqUi

// "There is more to say about this": a small i whose tooltip says it, for the pointer and for the keyboard.
Item {
    id: root
    property string tip: ""
    property Item watch: root                    // what the keyboard must be on (a row that is one control: the row)
    visible: tip !== ""
    implicitWidth: 20
    implicitHeight: 20
    activeFocusOnTab: visible && watch === root
    Accessible.role: Accessible.StaticText
    Accessible.name: tip
    SkinGlyph { anchors.centerIn: parent; kind: "info"; size: 16
                color: Style.pick(Style.theme.components[area.byKeyboard || hover.hovered ? "text.link" : "text.dim"].textColors, "normal", "#aaa") }
    Rectangle { anchors.fill: parent; radius: width / 2; color: "transparent"; border.width: 1
                visible: root.activeFocus && area.byKeyboard; border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
    HoverHandler { id: hover }
    SkinToolTipArea { id: area; tip: root.tip; watch: root.watch }
}
