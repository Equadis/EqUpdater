import QtQuick
import EqUi

// A skinned tooltip for the item it sits in (fills its parent, takes no clicks). It shows while the pointer rests on the item, and
// while the keyboard is on `watch` (the item itself, unless told otherwise). Only the keyboard gives a control focus here,
// but for one that has a true `returned`: a window that the mouse closed gave it back.
Item {
    id: root
    property string tip: ""
    property Item watch: parent
    readonly property bool byKeyboard: watch !== null && watch.activeFocus && !watch.returned
    anchors.fill: parent
    HoverHandler { id: hover }
    // The tooltip popup is created only while it may show: a Popup per control, built for every delegate that scrolls into view,
    // was the main cost of scrolling long lists (measured).
    Loader {
        active: (hover.hovered || root.byKeyboard) && root.tip !== ""
        sourceComponent: Component {
            SkinTip { target: root; text: root.tip }
        }
    }
}
