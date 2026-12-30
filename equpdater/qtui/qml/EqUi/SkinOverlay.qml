import QtQuick
import EqUi

// The layer a window sits on, over the whole launcher. `shown` opens and closes it: the window fades in and grows the last few
// hundredths to its size, and fades out faster than it came. A closing window is already out of the way: it takes no click and no key.
// `opened` is the moment to fill fields and choose where the keyboard goes (by default it goes to the layer, so Escape reaches it).
Item {
    id: root
    property bool shown: false
    property bool built: false                               // so the first opening moves too
    property real at: shown && built ? 1 : 0                 // 0 gone, 1 there
    readonly property real rise: 0.97 + 0.03 * at            // the window's scale (SkinWindow)
    property bool answering: false
    signal aboutToOpen()
    signal opened()
    signal closed()
    visible: shown || at > 0
    enabled: shown
    opacity: at
    Behavior on at { NumberAnimation { duration: root.shown ? Style.move : Style.quick; easing.type: Easing.OutCubic } }
    function settle() {
        var now = shown && enabled && visible
        if (now === answering) return
        answering = now
        if (now) { aboutToOpen(); forceActiveFocus(); opened() } else { focus = false; closed() }
    }
    onShownChanged: settle()
    onEnabledChanged: settle()
    onVisibleChanged: settle()
    Component.onCompleted: { built = true; settle() }
}
