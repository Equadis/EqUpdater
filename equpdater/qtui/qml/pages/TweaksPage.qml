import QtQuick
import QtQuick.Controls.Basic as C
import Qt.labs.qmlmodels
import EqUi

// Tweaks: one scrolling list (the only scroll authority on the page), rows
// from the Python model, edits go back through tweaks.setValue (clamped there).
SkinPanel {
    id: root
    property bool confirmReset: false
    Component.onCompleted: tweaks.open()

    SkinPageHead {
        id: head
        anchors { left: parent.left; right: parent.right; top: parent.top }
        glyph: "sliders"
        title: app.t("Tweaks")
    }

    // A row's piece of the card its group is drawn on: the first is round at the top, the last at the bottom.
    component Slice: Item {
        id: slice
        property bool first: false
        property bool last: false
        default property alias row: inside.data
        width: ListView.view ? ListView.view.width - 16 : 0
        height: inside.childrenRect.height
        readonly property var spec: Style.theme.components["card"]
        Item {
            anchors.fill: parent
            clip: true
            Rectangle {
                readonly property real r: slice.spec.radius
                y: slice.first ? 0 : -r
                width: parent.width; height: parent.height + (slice.first ? 0 : r) + (slice.last ? 0 : r)
                radius: r
                color: Style.pick(slice.spec.colors, "normal", "transparent")
                border.width: slice.spec.borderWidth
                border.color: Style.pick(slice.spec.borderColors, "normal", "transparent")
            }
        }
        Item { id: inside; x: 16; width: parent.width - 32; height: parent.height }
    }

    ListView {
        id: list
        objectName: "tweaksList"
        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: actions.top
                  topMargin: 6; bottomMargin: 12 }
        clip: true
        model: tweaks.model
        add: SkinArrive {}
        displaced: SkinShift {}
        boundsBehavior: Flickable.StopAtBounds
        rightMargin: 12
        C.ScrollBar.vertical: SkinScrollBar {}
        delegate: DelegateChooser {
            role: "kind"
            DelegateChoice {
                roleValue: "section"
                delegate: Item {
                    width: ListView.view.width - 16
                    height: 52
                    readonly property var known: ({ GENERAL: ["settings", app.t("General")], CAMERA: ["camera", app.t("Camera")],
                                                    GRAPHICS: ["image", app.t("Graphics")], SOUND: ["sound", app.t("Sound")] })[model.label] || ["sliders", model.label]
                    SkinHeading { glyph: parent.known[0]; text: parent.known[1]
                                  anchors { left: parent.left; leftMargin: 4; right: parent.right; bottom: parent.bottom; bottomMargin: 8 } }
                }
            }
            DelegateChoice {
                roleValue: "number"
                delegate: Slice {
                    first: model.first
                    last: model.last
                    SkinRow {
                        first: model.first
                        label: app.t(model.label) + (model.changed ? "  •" : "")
                        // "What it does. [min–max]": the range is read beside the name, the words behind the i
                        readonly property var parts: /^(.*?)\s*(?:\[([^\]]*)\])?\s*$/.exec(model.tip !== "" ? app.t(model.tip) : "")
                        info: parts ? parts[1] : ""
                        hint: parts && parts[2] ? parts[2] : ""
                        note: model.id === "fieldOfView" ? app.t("Suggested for this display:") + " " + tweaks.fovHint : ""
                        SkinNumberField {
                            width: 150
                            value: model.value !== undefined && model.value !== null ? model.value : 0
                            from: model.min !== undefined ? model.min : 0
                            to: model.max !== undefined ? model.max : 100
                            step: model.step || 1
                            enabled: !tweaks.busy
                            onCommitted: function (t) { tweaks.setValue(model.id, t) }
                        }
                    }
                }
            }
            DelegateChoice {
                roleValue: "checkbox"
                delegate: Slice {
                    first: model.first
                    last: model.last
                    SkinSwitchRow {
                        first: model.first
                        text: app.t(model.label) + (model.changed ? "  •" : "")
                        info: model.tip !== "" ? app.t(model.tip) : ""
                        checked: model.value === true
                        enabled: !tweaks.busy
                        onToggled: tweaks.setValue(model.id, !checked)
                    }
                }
            }
            DelegateChoice {
                roleValue: "splash"
                delegate: Slice {
                    first: model.first
                    last: model.last
                    SkinSwitchRow {
                        objectName: "customSplashBox"
                        first: model.first
                        text: app.t(model.label)
                        info: app.t(model.tip)
                        note: splash.message
                        noteKind: "text.error"
                        checked: splash.on
                        enabled: !splash.busy
                        onToggled: splash.setOn(!splash.on)
                    }
                }
            }
        }
    }

    // Sized by what it holds (the message is a line of its own above the buttons), so nothing is squeezed against the list.
    Column {
        id: actions
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        spacing: 10
        SkinStatus { width: parent.width; tone: tweaks.messageIsError ? "err" : "ok"; text: tweaks.message }
        Item {                                          // Apply at the left, Reset (an icon) at the right
            width: parent.width
            height: applyButton.implicitHeight
            visible: !root.confirmReset
            SkinAppear {}
            Row {
                spacing: 12
                anchors { left: parent.left; right: resetButton.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                SkinButton {
                    id: applyButton
                    mayLoad: true
                    kind: "button.primary"
                    glyph: "check"
                    text: !tweaks.busy ? app.t("Apply") : gameClient.has("game_language") ? app.t("Patching…") : app.t("Applying tweaks…")
                    enabled: tweaks.dirty && !tweaks.busy
                    onClicked: tweaks.apply()
                }
                SkinStatus {
                    visible: !tweaks.hasGame
                    tone: "warn"
                    width: parent.width - x
                    anchors.verticalCenter: parent.verticalCenter
                    text: tweaks.missingText
                }
            }
            SkinButton {
                id: resetButton
                objectName: "tweaksReset"
                glyph: "reset"
                text: app.t("Reset to defaults")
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
            SkinAppear {}
            SkinText {
                width: parent.width
                kind: "text.body"
                wrapMode: Text.Wrap
                text: gameClient.has("game_language")
                      ? app.t("Every tweak goes back to its default value.") + " " + app.t("Your current values are not kept.")
                      : app.t("Every setting changed here goes back to what it was before.")
            }
            Row {
                spacing: 10
                SkinButton { kind: "button.primary"; glyph: "reset"; text: app.t("Reset tweaks?")
                             onClicked: { root.confirmReset = false; tweaks.resetToDefaults() } }
                SkinButton { glyph: "close"; text: app.t("Cancel"); onClicked: root.confirmReset = false }
            }
        }
    }
}
