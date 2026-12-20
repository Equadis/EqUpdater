import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Tweaks: one scrolling list (the only scroll authority on the page), rows
// from the Python model, edits go back through tweaks.setValue (clamped there).
SkinPanel {
    id: root
    property bool confirmReset: false
    Component.onCompleted: tweaks.open()

    Item {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: 34
        SkinText { kind: "panel.header"; text: app.t("TWEAKS"); anchors.verticalCenter: parent.verticalCenter }
    }
    Rectangle {
        id: rule
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 6 }
        height: 1
        color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444")
    }

    ListView {
        id: list
        anchors { left: parent.left; right: parent.right; top: rule.bottom; bottom: actions.top
                  topMargin: 6; bottomMargin: 12 }
        clip: true
        model: tweaks.model
        boundsBehavior: Flickable.StopAtBounds
        rightMargin: 12
        C.ScrollBar.vertical: SkinScrollBar {}
        delegate: Item {
            id: d
            width: ListView.view.width - 16
            height: model.kind === "section" ? 38 : Math.max(40, rowCol.implicitHeight + 12)
            SkinText {
                visible: model.kind === "section"
                kind: "text.heading"
                text: app.t(model.label)
                anchors { left: parent.left; bottom: parent.bottom; bottomMargin: 4 }
            }
            Item {
                visible: model.kind !== "section"
                anchors.fill: parent
                Column {
                    id: rowCol
                    anchors { left: parent.left; right: control.left; rightMargin: 16
                              verticalCenter: parent.verticalCenter }
                    spacing: 2
                    SkinText {
                        kind: "text.body"
                        text: app.t(model.label) + (model.changed ? "  •" : "")
                        font.bold: true
                        // the explanation is a tooltip, not a permanent paragraph under every row
                        SkinToolTipArea { tip: model.tip !== "" ? app.t(model.tip) : "" }
                    }
                    SkinText {
                        kind: "text.dim"
                        width: parent.width
                        visible: model.id === "fieldOfView"
                        text: app.t("Suggested for this display:") + " " + tweaks.fovHint
                    }
                    SkinText {
                        kind: "text.error"
                        width: parent.width
                        wrapMode: Text.Wrap
                        visible: model.kind === "splash" && splash.message !== ""
                        text: splash.message
                    }
                }
                Item {
                    id: control
                    width: 150
                    height: 30
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    SkinNumberField {
                        visible: model.kind === "number"
                        anchors.fill: parent
                        value: model.kind === "number" ? model.value : 0
                        from: model.min !== undefined ? model.min : 0
                        to: model.max !== undefined ? model.max : 100
                        step: model.step || 1
                        enabled: !tweaks.busy
                        onCommitted: function (t) { tweaks.setValue(model.id, t) }
                    }
                    SkinCheckBox {
                        objectName: model.kind === "splash" ? "customSplashBox" : ""
                        visible: model.kind === "splash"
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        checked: splash.on
                        enabled: !splash.busy
                        text: checked ? app.t("On") : app.t("Off")
                        onToggled: splash.setOn(!splash.on)
                    }
                    SkinCheckBox {
                        visible: model.kind === "checkbox"
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        checked: model.value === true
                        enabled: !tweaks.busy
                        text: checked ? app.t("On") : app.t("Off")
                        onToggled: tweaks.setValue(model.id, !checked)
                    }
                }
                Rectangle {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    height: 1
                    color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444")
                    opacity: 0.5
                }
            }
        }
    }

    // Sized by what it holds (the message is a line of its own above the buttons), so nothing is squeezed against the list.
    Column {
        id: actions
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        spacing: 10
        SkinText {
            visible: tweaks.message !== ""
            kind: tweaks.messageIsError ? "text.error" : "text.ok"
            text: tweaks.message
            width: parent.width
            elide: Text.ElideRight
        }
        Item {                                          // Apply at the left, Reset (an icon) at the right
            width: parent.width
            height: applyButton.implicitHeight
            visible: !root.confirmReset
            Row {
                spacing: 12
                anchors.verticalCenter: parent.verticalCenter
                SkinButton {
                    id: applyButton
                    kind: "button.primary"
                    text: tweaks.busy ? app.t("Patching…") : app.t("Apply")
                    enabled: tweaks.dirty && !tweaks.busy
                    onClicked: tweaks.apply()
                }
                SkinText {
                    visible: !tweaks.hasGame
                    kind: "text.dim"
                    anchors.verticalCenter: parent.verticalCenter
                    text: app.t("WoW.exe not found – run Update first.")
                }
            }
            SkinIconButton {
                objectName: "tweaksReset"
                glyphKind: "reset"
                size: 20
                tip: app.t("Reset to defaults")
                enabled: !tweaks.busy
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                onClicked: root.confirmReset = true
            }
        }
        Column {                                        // the question wraps on its own lines; the buttons never share them
            objectName: "tweaksResetConfirm"
            width: parent.width
            spacing: 10
            visible: root.confirmReset
            SkinText {
                width: parent.width
                kind: "text.body"
                wrapMode: Text.Wrap
                text: app.t("Every tweak goes back to its default value.") + " "
                      + app.t("Your current values are not kept.")
            }
            Row {
                spacing: 10
                SkinButton { kind: "button.primary"; text: app.t("Reset tweaks?")
                             onClicked: { root.confirmReset = false; tweaks.resetToDefaults() } }
                SkinButton { text: app.t("Cancel"); onClicked: root.confirmReset = false }
            }
        }
    }
}
