import QtQuick
import EqUi

// Keeps Tab and Shift+Tab inside `scope` while a modal window is up, and rings the control the keyboard
// reached. Shortcuts run before the focused item, so Qt's own focus chain cannot walk out of the window.
Item {
    id: root
    property Item scope
    property bool active: false
    property Item reached: null

    function contains(item) {
        for (var p = item; p; p = p.parent)
            if (p === scope) return true
        return false
    }
    function step(forward) {
        var from = Window.activeFocusItem
        var it = from && contains(from) ? from : scope
        for (var i = 0; i < 2000; i++) {
            it = it.nextItemInFocusChain(forward)
            if (!it) return
            if (it !== scope && it.activeFocusOnTab && contains(it)) {
                it.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason)
                reached = it
                return
            }
        }
    }

    Shortcut { enabled: root.active; sequence: "Tab"; onActivated: root.step(true) }
    Shortcut { enabled: root.active; sequences: ["Shift+Tab", "Backtab", "Shift+Backtab"]; onActivated: root.step(false) }

    Rectangle {
        objectName: "focusRing"
        parent: root.reached ? root.reached : root
        visible: root.reached !== null && root.reached.activeFocus
        x: -2; y: -2
        width: parent ? parent.width + 4 : 0
        height: parent ? parent.height + 4 : 0
        color: "transparent"
        border.width: 1
        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
        radius: 3
    }
}
