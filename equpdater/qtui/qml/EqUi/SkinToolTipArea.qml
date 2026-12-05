import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// A skinned tooltip for the item it sits in (fills its parent, takes no clicks).
Item {
    id: root
    property string tip: ""
    anchors.fill: parent
    HoverHandler { id: hover }
    // The tooltip popup is created only while the pointer is over the control:
    // a Popup per control, built for every delegate that scrolls into view,
    // was the main cost of scrolling long lists (measured).
    Loader {
        active: hover.hovered && root.tip !== ""
        sourceComponent: Component {
            SkinTip { target: root; text: root.tip }
        }
    }
}
