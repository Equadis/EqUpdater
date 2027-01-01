import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// The conversation with one friend, in place of the page. Lines read "[14:05] Name: text" in the player's local
// time, with a ruled date line where a new day starts. X or Escape goes back to the page that was open.
Item {
    id: root
    objectName: "chatPanel"
    Keys.onEscapePressed: chat.close()
    function focusLine() { line.forceActiveFocus() }
    Component.onCompleted: { focusLine(); view.toEnd() }
    Connections {
        target: chat
        function onChanged() { if (chat.open && root.peer !== chat.name) { root.peer = chat.name; line.clearText(); root.focusLine() } }
    }
    property string peer: chat ? chat.name || "" : ""          // `chat` is gone first when the window is torn down
    readonly property string title: chat ? chat.shownName || "" : ""          // what the player calls them
    readonly property string statusText: chat ? chat.statusLine || "" : ""
    readonly property color dotColour: chat && chat.dot ? chat.dot : "transparent"

    SkinPanel {
        anchors.fill: parent
        kind: "panel"
        SkinAppear { watch: root.peer }                    // another friend's conversation fades in

        Item {
            anchors.fill: parent

            Item {
                id: head
                anchors { left: parent.left; right: parent.right; top: parent.top }
                height: 38
                Rectangle { id: headDot; width: 10; height: 10; radius: 5; color: root.dotColour; anchors.verticalCenter: parent.verticalCenter }
                SkinText {
                    id: headName
                    objectName: "chatName"
                    anchors { left: headDot.right; leftMargin: 8; verticalCenter: parent.verticalCenter }
                    kind: "panel.header"; text: root.title
                    width: Math.min(implicitWidth, parent.width * 0.4); elide: Text.ElideRight
                }
                SkinText {                           // the friends list's mark for a nickname
                    id: headMark
                    objectName: "chatRenamedMark"
                    visible: chat ? chat.renamed === true : false
                    anchors { left: headName.right; leftMargin: 3; top: headName.top }
                    kind: "text.dim"; text: "*"
                }
                SkinText {
                    objectName: "chatStatus"
                    anchors { left: headMark.visible ? headMark.right : headName.right; leftMargin: 10; right: muteButton.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    kind: "text.dim"; text: root.statusText; color: Style.ink(root.dotColour, Qt.color(Style.theme.palette.panel)); elide: Text.ElideRight
                }
                SkinIconButton {                     // a speaker, with a slash through it while muted
                    id: muteButton
                    objectName: "chatMute"
                    anchors { right: closeButton.left; rightMargin: -4; verticalCenter: parent.verticalCenter }
                    kind: chat.muted ? "icon.muted" : "icon.sound"
                    tip: chat.muted ? app.t("Unmute") : app.t("Mute")
                    onClicked: chat.toggleMute("")
                }
                SkinCloseButton {
                    id: closeButton
                    objectName: "chatClose"
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    onClicked: chat.close()
                }
            }

            ListView {
                id: view
                objectName: "chatList"
                anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 8; bottom: notes.top; bottomMargin: 6 }
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                spacing: 4
                model: chat.rows
                add: SkinArrive {}
                displaced: SkinShift {}
                C.ScrollBar.vertical: SkinScrollBar {}
                function toEnd() { Qt.callLater(function () { view.forceLayout(); view.positionViewAtEnd() }) }
                onModelChanged: toEnd()
                onHeightChanged: toEnd()
                delegate: Item {
                    id: entry
                    width: view.width - 12
                    readonly property bool isDay: modelData.kind === "day"
                    height: isDay ? 28 : Math.max(body.implicitHeight, stamp.implicitHeight)
                                         + (stateText.visible ? stateText.implicitHeight : 0)

                    // ── 24 November ──
                    Item {
                        objectName: "chatDay"
                        visible: entry.isDay
                        anchors.fill: parent
                        SkinText { id: dayLabel; anchors.centerIn: parent; kind: "text.dim"; text: entry.isDay ? modelData.text : "" }
                        Rectangle { anchors { left: parent.left; right: dayLabel.left; rightMargin: 10; verticalCenter: parent.verticalCenter }
                                    height: 1; color: dayLabel.color; opacity: 0.4 }
                        Rectangle { anchors { left: dayLabel.right; leftMargin: 10; right: parent.right; verticalCenter: parent.verticalCenter }
                                    height: 1; color: dayLabel.color; opacity: 0.4 }
                    }

                    SkinText { id: stamp; objectName: "chatTime"; visible: !entry.isDay; kind: "text.dim"
                               text: entry.isDay ? "" : "[" + modelData.time + "]" }
                    SkinText { id: who; visible: !entry.isDay; x: stamp.width + 6; font.weight: Font.DemiBold
                               kind: !entry.isDay && modelData.mine ? "text.link" : "text.body"
                               text: entry.isDay ? "" : (modelData.mine ? account.username : root.title) + ":" }
                    TextEdit {                                   // plain text, selectable for copying
                        id: body
                        objectName: "chatText"
                        visible: !entry.isDay
                        x: who.x + who.width + 6
                        width: Math.max(60, entry.width - x)
                        readOnly: true
                        selectByMouse: true
                        textFormat: TextEdit.PlainText
                        wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                        text: entry.isDay ? "" : modelData.text
                        color: Style.pick(Style.theme.components["text.body"].textColors, "normal", "#fff")
                        font: stamp.font
                        renderType: Text.QtRendering
                    }
                    SkinBusyText {
                        id: stateText
                        objectName: "chatState"
                        visible: !entry.isDay && (modelData.state === "sending" || modelData.state === "failed")
                        x: body.x
                        width: body.width
                        y: Math.max(body.implicitHeight, stamp.implicitHeight)
                        wrapMode: Text.Wrap
                        kind: !entry.isDay && modelData.state === "failed" ? "text.error" : "text.dim"
                        words: !visible ? "" : modelData.state === "sending" ? app.t("Sending…")
                              : app.t("Not sent") + (modelData.why ? ": " + app.t(modelData.why) : "")
                    }
                }
            }
            SkinText {
                objectName: "chatEmpty"
                visible: view.count === 0
                SkinAppear {}
                anchors.centerIn: view
                kind: "text.dim"
                text: app.t("No messages yet.")
            }

            Column {
                id: notes
                anchors { left: parent.left; right: parent.right; bottom: inputRow.top; bottomMargin: 6 }
                SkinStatus { objectName: "chatNote"; width: parent.width
                           tone: chat.error !== "" ? "err" : "dim"
                           text: chat.error !== "" ? chat.error
                                 : !chat.available ? app.t("Messages are not available right now.")
                                 : chat.offline ? app.t("{name} is offline and will get your message later.").replace("{name}", root.title) : "" }
            }
            Item {
                id: inputRow
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                height: Math.max(line.implicitHeight, sendButton.implicitHeight)
                SkinSearchField {
                    id: line
                    objectName: "chatInput"
                    anchors { left: parent.left; right: sendButton.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    maximumLength: 500
                    placeholder: app.t("Message {name}").replace("{name}", root.title)
                    onAccepted: sendButton.send()
                }
                SkinButton {
                    id: sendButton
                    objectName: "chatSend"
                    anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                    kind: "button.primary"
                    glyph: "send"
                    iconSize: 18
                    text: app.t("Send")
                    Accessible.name: app.t("Send")
                    enabled: chat.available && line.text.trim() !== ""
                    function send() { if (enabled && chat.send(line.text)) line.clearText(); root.focusLine() }
                    onClicked: send()
                }
            }
        }
    }
}
