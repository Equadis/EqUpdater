import QtQuick
import EqUi

// The one modal question the Python side may ask at a time (dialog.ask blocks
// its caller in a nested event loop until answer() is called).
Item {
    id: root
    objectName: "dialogHost"
    visible: dialog.open
    focus: dialog.open
    Keys.onEscapePressed: dialog.answer(false)
    // The question takes the keyboard (so Space cannot press the button behind it again) and gives it back.
    property Item previousFocus: null
    function takeFocus() { previousFocus = Window.activeFocusItem; forceActiveFocus() }
    onVisibleChanged: {
        if (visible) takeFocus()
        else if (previousFocus && previousFocus.visible) previousFocus.forceActiveFocus()
    }
    Component.onCompleted: if (visible) takeFocus()
    SkinFocusTrap { scope: root; active: root.visible }
    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }          // not the hand of whatever lies under the dim layer
        TapHandler { }                                  // modal: swallow clicks
    }
    SkinPanel {
        kind: "dialog"
        width: Math.min(520, parent.width - 60)
        height: col.implicitHeight + 40
        anchors.centerIn: parent
        Column {
            id: col
            width: parent.width
            spacing: 14
            SkinText { kind: "panel.header"; text: dialog.title; width: parent.width
                       wrapMode: Text.Wrap }
            SkinText { kind: "text.body"; text: dialog.body; width: parent.width
                       wrapMode: Text.Wrap }
            Row {
                id: buttonRow
                spacing: 10
                anchors.right: parent.right
                // a group: every visible button is as wide as the widest one
                readonly property real groupW: Math.max(b1.visible ? b1.implicitWidth : 0, b2.visible ? b2.implicitWidth : 0,
                                                        b3.visible ? b3.implicitWidth : 0, b4.visible ? b4.implicitWidth : 0)
                SkinButton {
                    id: b1
                    width: buttonRow.groupW
                    visible: dialog.kind === "yes_no" || dialog.kind === "ok_cancel" || dialog.kind === "yes_no_cancel"
                    kind: "button.primary"
                    text: dialog.kind === "ok_cancel" ? app.t("OK") : app.t("Yes")
                    onClicked: dialog.answer(true)
                }
                SkinButton {
                    id: b2
                    width: buttonRow.groupW
                    visible: dialog.kind === "yes_no" || dialog.kind === "ok_cancel" || dialog.kind === "yes_no_cancel"
                    text: dialog.kind === "ok_cancel" ? app.t("Cancel") : app.t("No")
                    onClicked: dialog.answer(false)
                }
                SkinButton {
                    id: b3
                    width: buttonRow.groupW
                    visible: dialog.kind === "yes_no_cancel"
                    text: app.t("Cancel")
                    onClicked: dialog.cancel()
                }
                SkinButton {
                    id: b4
                    width: buttonRow.groupW
                    visible: dialog.kind === "info" || dialog.kind === "error"
                    kind: "button.primary"
                    text: app.t("OK")
                    onClicked: dialog.answer(true)
                }
            }
        }
    }
}
