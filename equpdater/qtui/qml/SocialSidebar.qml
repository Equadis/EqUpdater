import QtQuick
import QtQuick.Controls.Basic as C
import Qt.labs.qmlmodels
import EqUi

// The friends list, on every page and in every skin (component "sidebar"). The player can hide all of it
// (Main.qml then shows a button in the header that brings it back). No filters, no sort. Favorites, Online, Offline, then Friend Requests, each of which folds away.
// Each friend is the forum user name, a presence dot, and "Status ・ Realm" (the realm only
// while playing). The list is local; statuses come from a presence service when one exists
// and read "Unavailable" otherwise: never "Offline" just because a friend is not in EqUpdater.
Item {
    id: root
    objectName: "socialSidebar"
    readonly property real fullWidth: Style.theme.layout.sidebarWidth || 260
    // A little narrower in a small window so the page beside it keeps its room.
    width: win.width < 1000 ? Math.min(fullWidth, 210) : fullWidth
    clip: true

    SkinPanel {
        anchors.fill: parent
        kind: "sidebar"

        Item {
            anchors.fill: parent
            Item {
                id: head
                anchors { left: parent.left; right: addButton.left; rightMargin: 4; top: parent.top }
                height: 42
                SkinGlyph { id: headMark; kind: "friends"; size: 24; anchors.verticalCenter: parent.verticalCenter
                            color: Style.pick(Style.theme.components["panel.header"].textColors, "normal", "#fa0") }
                Column {
                    anchors { left: headMark.right; leftMargin: 10; right: parent.right; verticalCenter: parent.verticalCenter }
                    SkinText { kind: "panel.header"; text: app.t("FRIENDS"); width: parent.width; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 9 }
                    SkinText { objectName: "onlineCount"; kind: "text.dim"; text: social.onlineText; width: parent.width; fontSizeMode: Text.HorizontalFit; minimumPixelSize: 8 }
                }
            }
            SkinIconButton {
                id: addButton
                objectName: "addFriendButton"
                anchors { right: hideButton.left; verticalCenter: head.verticalCenter }
                glyphKind: "user-plus"
                size: 20
                tip: app.t("Add Friend")
                onClicked: social.openAdd()
            }
            SkinIconButton {
                id: hideButton
                objectName: "hideFriendsButton"
                anchors { right: parent.right; verticalCenter: head.verticalCenter }
                glyphKind: "hide-right"
                size: 20
                tip: app.t("Hide friends list")
                onClicked: settings.friendsHidden = true
            }
            SkinSearchField {
                id: search
                objectName: "friendSearch"
                anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 6 }
                glyph: "search"
                placeholder: app.t("Search friends")
                onEdited: function (t) { social.setSearch(t) }
            }

            ListView {
                id: list
                objectName: "friendList"
                anchors { left: parent.left; right: parent.right; top: search.bottom; topMargin: 6; bottom: parent.bottom }
                clip: true
                model: social.model
                boundsBehavior: Flickable.StopAtBounds
                reuseItems: true
                C.ScrollBar.vertical: SkinScrollBar {}
                delegate: DelegateChooser {
                    role: "kind"
                    DelegateChoice {
                        roleValue: "header"
                        delegate: Item {
                            objectName: "sectionHeader"
                            width: ListView.view.width - 8
                            height: Math.max(32, headingText.implicitHeight + 6)
                            TapHandler { onTapped: social.toggleGroup(model.group) }
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            Accessible.role: Accessible.Button
                            Accessible.name: headingText.text
                            SkinGlyph { id: foldArrow; objectName: "foldArrow"; size: 16; color: headingText.color; anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                                       kind: model.collapsed ? "chevron-right" : "chevron-down" }
                            SkinText { id: headingText; width: parent.width - foldArrow.width - 12; wrapMode: Text.Wrap
                                       anchors.verticalCenter: parent.verticalCenter; kind: "text.heading"
                                       font.pixelSize: Style.theme.fonts.body.size
                                       text: model.group === "requests" && model.count === 0 ? model.title
                                            : model.title + "  " + model.count }
                        }
                    }
                    DelegateChoice {
                        roleValue: "request"
                        delegate: Item {
                            id: req
                            objectName: "requestRow"
                            width: ListView.view.width - 8
                            height: Math.max(48, reqText.implicitHeight + 6)      // a long status wraps: never cut off
                            readonly property bool incoming: model.direction === "incoming"
                            Rectangle {
                                anchors.fill: parent
                                color: Style.pick(Style.theme.components["menu.item"].colors, rh.hovered ? "hover" : "normal", "transparent")
                                radius: 12
                            }
                            SkinAvatar {
                                id: rAvatar
                                x: 6; anchors.verticalCenter: parent.verticalCenter
                                width: 34; height: 34
                                source: model.avatarUrl || ""
                                letter: (model.name || "?").charAt(0).toUpperCase()
                            }
                            Column {
                                id: reqText
                                anchors { left: rAvatar.right; leftMargin: 10; right: rButtons.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                                spacing: 1
                                SkinText { objectName: "requestName"; width: parent.width; text: model.name; font.bold: true; elide: Text.ElideRight }
                                SkinText { objectName: "requestStatus"; width: parent.width; kind: "text.dim"; text: model.statusLine; wrapMode: Text.Wrap }
                            }
                            Row {
                                id: rButtons
                                anchors { right: parent.right; rightMargin: 2; verticalCenter: parent.verticalCenter }
                                spacing: 0
                                SkinIconButton { objectName: "requestAccept"; visible: req.incoming; kind: "icon.check"; filled: true; size: 14
                                                 tip: app.t("Accept"); onClicked: social.acceptRequest(model.name) }
                                SkinIconButton { objectName: "requestDecline"; visible: req.incoming; kind: "icon.close"; size: 14
                                                 tip: app.t("Decline"); onClicked: social.declineRequest(model.name) }
                                SkinIconButton { objectName: "requestWithdraw"; visible: !req.incoming; kind: "icon.close"; size: 14
                                                 tip: app.t("Withdraw request"); onClicked: social.withdrawRequest(model.name) }
                            }
                            HoverHandler { id: rh }
                            Accessible.role: Accessible.ListItem
                            Accessible.name: model.name + ", " + model.statusLine
                        }
                    }
                    DelegateChoice {
                        delegate: Item {
                            id: entry
                            objectName: "friendRow"
                            width: ListView.view.width - 8
                            height: Math.max(48, friendText.implicitHeight + 6)
                            readonly property bool away: model.state === "unknown" || model.state === "offline"
                            opacity: model.stale ? 0.65 : 1
                            Rectangle {
                                anchors.fill: parent
                                color: Style.pick(Style.theme.components["menu.item"].colors, hh.hovered ? "hover" : "normal", "transparent")
                                radius: 12
                            }
                            Item {                                   // avatar (the first letter until a service gives one)
                                id: avatar
                                x: 6; anchors.verticalCenter: parent.verticalCenter
                                width: 34; height: 34
                                opacity: entry.away ? 0.6 : 1
                                SkinAvatar { id: fImg; objectName: "friendAvatar"; anchors.fill: parent; source: model.avatarUrl || ""
                                             letter: (model.name || "?").charAt(0).toUpperCase() }
                                Rectangle {
                                    id: dot
                                    objectName: "friendDot"
                                    width: 10; height: 10; radius: 5
                                    anchors { right: parent.right; bottom: parent.bottom; rightMargin: -2; bottomMargin: -2 }
                                    color: model.dot
                                    border.width: 2
                                    border.color: Style.pick(Style.theme.components["window"].colors, "normal", "#111")
                                }
                            }
                            Column {
                                id: friendText
                                anchors { left: avatar.right; leftMargin: 10; right: unreadBadge.visible ? unreadBadge.left : parent.right
                                          rightMargin: 6; verticalCenter: parent.verticalCenter }
                                spacing: 1
                                Row {
                                    width: parent.width
                                    spacing: 3
                                    SkinText {
                                        objectName: "friendName"
                                        width: Math.min(implicitWidth, parent.width - (renamedMark.visible ? renamedMark.width + parent.spacing : 0))
                                        text: model.name
                                        font.bold: true
                                        elide: Text.ElideRight
                                    }
                                    SkinText { id: renamedMark; objectName: "renamedMark"; visible: model.renamed === true
                                               kind: "text.dim"; text: "*" }
                                }
                                Flow {                               // "In-game · Realm": the separator is drawn; a long one wraps
                                    objectName: "friendStatus"
                                    width: parent.width
                                    spacing: 5
                                    // the whole line wears the status colour (green Online, yellow Away, red DND); an offline friend is dim
                                    SkinText { id: st; kind: "text.dim"; text: model.status
                                               color: model.state === "offline" || model.state === "unknown" ? Style.pick(spec.textColors, vstate, "#888")
                                                      : Style.ink(Qt.color(model.dot), Qt.color(Style.theme.palette.panel))
                                               width: Math.min(implicitWidth, parent.width); wrapMode: Text.WordWrap
                                               fontSizeMode: Text.HorizontalFit; minimumPixelSize: 8 }
                                    Item { visible: model.suffix !== ""; width: 3; height: st.font.pixelSize + 2
                                           Rectangle { width: 3; height: 3; radius: 1.5; anchors.centerIn: parent
                                                       color: st.color } }
                                    SkinText { objectName: "friendSuffix"; visible: model.suffix !== ""; kind: "text.dim"; text: model.suffix; color: st.color
                                               width: Math.min(implicitWidth, parent.width); wrapMode: Text.Wrap }
                                }
                            }
                            Rectangle {                              // unread messages, as Discord shows them
                                id: unreadBadge
                                objectName: "unreadBadge"
                                visible: model.unread > 0
                                anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
                                width: Math.max(18, unreadText.implicitWidth + 10); height: 18; radius: 9
                                color: "#ed4245"
                                Text {
                                    id: unreadText
                                    objectName: "unreadText"
                                    anchors.centerIn: parent
                                    text: Math.min(99, model.unread || 0)
                                    color: "#ffffff"; font.pixelSize: 11; font.bold: true
                                }
                            }
                            HoverHandler { id: hh; cursorShape: Qt.PointingHandCursor }
                            TapHandler { acceptedButtons: Qt.LeftButton; onTapped: chat.openChat(model.id) }
                            TapHandler { acceptedButtons: Qt.RightButton
                                         onTapped: { ctx.friendId = model.id; ctx.fav = model.favourite; ctx.muted = model.muted === true
                                                     ctx.popup() } }
                            activeFocusOnTab: true
                            Keys.onReturnPressed: chat.openChat(model.id)
                            Accessible.role: Accessible.ListItem
                            Accessible.name: model.name + ", " + model.statusLine
                        }
                    }
                }
            }
            SkinText {
                objectName: "verifyNote"
                visible: social.needsVerification
                anchors { left: parent.left; right: parent.right; top: search.bottom; topMargin: 24 }
                kind: "text.error"; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
                text: app.t("Verify your email address to use friends. Check your inbox.")
            }
            SkinText {
                objectName: "noFriendsNote"
                visible: social.friendCount === 0 && !social.needsVerification && list.count === 0     // never over a request
                anchors { left: parent.left; right: parent.right; top: search.bottom; topMargin: 24 }
                kind: "text.dim"; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter
                text: app.t("No friends yet.")
            }
        }
    }

    SkinActionMenu {
        id: ctx
        objectName: "friendMenu"
        property string friendId: ""
        property bool fav: false
        property bool muted: false
        parent: C.Overlay.overlay
        function popup() { x = Math.max(6, root.mapToItem(C.Overlay.overlay, 0, 0).x - 170)
                           open()
                           y = Math.min(C.Overlay.overlay.height - implicitHeight - 8, root.mapToItem(C.Overlay.overlay, 0, 0).y + 120) }
        entries: [
            { id: "message", glyph: "chat", label: app.t("Message") },
            { id: "mute", glyph: ctx.muted ? "sound" : "mute", label: ctx.muted ? app.t("Unmute") : app.t("Mute") },
            { id: "fav", glyph: "star", label: ctx.fav ? app.t("Unfavorite") : app.t("Favorite") },
            { id: "rename", glyph: "pencil", label: app.t("Rename") },
            { separator: true },
            { id: "remove", glyph: "trash", label: app.t("Remove Friend"), tone: "danger" }
        ]
        onChosen: function (id) {
            if (id === "message") chat.openChat(friendId)
            else if (id === "mute") chat.toggleMute(friendId)
            else if (id === "fav") social.toggleFavourite(friendId)
            else if (id === "remove") social.removeFriend(friendId)
            else if (id === "rename") social.openRename(friendId)
        }
    }
}
