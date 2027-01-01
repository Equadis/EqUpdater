import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic as C
import EqUi
import "pages"

Window {
    id: win
    visible: true
    width: 1060
    height: 750
    minimumWidth: 860
    minimumHeight: 600
    title: "EqUpdater"
    color: Style.pick(Style.theme.components["window"].colors, "normal", "#000")

    // Only these two facts reach Python; it decides what animates.
    onVisibilityChanged: function (v) { app.setWindowState(win.visibility === Window.Minimized, win.active) }
    onActiveChanged: app.setWindowState(win.visibility === Window.Minimized, win.active)
    Component.onCompleted: app.windowShown()

    readonly property var layout: Style.theme.layout
    // One set of spacing constants for the whole shell (the skin's own numbers, read once here):
    // `gap` separates the two News panels and the pages from the friends list;
    // `margin` is the outer margin on both sides, so Announcements and Friends sit the same
    // distance from the window's left and right edges.
    readonly property real gap: layout.panelGap
    readonly property real margin: layout.contentMargin
    // Every client has every tab. `needs` names what a client must have for the page's content (core/clients.py); without it
    // the page says why there is nothing.
    readonly property var pages: [
        { id: "news", label: app.t("News"), glyph: "megaphone", needs: "" }, { id: "tweaks", label: app.t("Tweaks"), glyph: "sliders", needs: "tweaks" },
        { id: "addons", label: app.t("Addons"), glyph: "puzzle", needs: "" }, { id: "mods", label: app.t("Mods"), glyph: "box", needs: "mods" },
        { id: "mpq", label: app.t("MPQ"), glyph: "mpq", needs: "mpq" }
    ]

    Connections {
        target: app
        function onMinimizeRequested() { win.showMinimized() }
        function onTabChanged() { chat.close() }          // anything that moves to a page leaves the conversation
        function onDebugAction(name) {
            if (name === "settings") win.openSettings()
            else if (name === "troubleshooting") win.openTroubleshooting()
            else if (name === "menu") menu.toggleFrom(play)
            else if (name === "server") footerChip.toggle()
            else if (name.indexOf("diag:") === 0) diag.openView(name.substring(5))
            else { chat.close(); app.tab = name }
        }
        function onScreenshotRequested(path) {
            win.contentItem.grabToImage(function (r) { r.saveToFile(path) })
        }
    }

    Background { anchors.fill: parent }

    // ── header: logo left, navigation right, settings gear ─────────────
    Item {
        id: header
        objectName: "headerArea"
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: win.layout.headerHeight
        // Two rows on the right (account and buttons, then the tabs) with a gap above them; the EqUpdater lettering sits centred
        // beside them, at 80% of their height.
        readonly property real topGap: 16
        readonly property real rowGap: 12
        readonly property real blockHeight: nav.y + nav.height - topGap
        readonly property var titleFont: Style.theme.components["text.title"].font
        TextMetrics {                                // the ink of the lettering at 100 px: from the top of "d" to the foot of "p"
            id: titleInk
            font.family: header.titleFont.family; font.weight: header.titleFont.bold ? Font.DemiBold : Font.Normal; font.pixelSize: 100
            text: "EqUpdater"
        }
        TextMetrics { id: capInk; font: titleInk.font; text: "E" }     // the capitals: what the eye reads as the title's middle
        // In a small window with a long account name or long tab names it is as large as fits beside them.
        readonly property real controlsW: accountChip.implicitWidth + 12 + (friendsButton.visible ? 32 + 4 : 0) + 32 + 4 + 32
        readonly property real titleRoom: width - Math.max(win.layout.navRight + nav.plainWidth, win.margin + controlsW)
                                          - (win.margin + win.layout.logoSize + logoRow.spacing) - 12
        readonly property int titleSize: Math.max(24, Math.min(Math.round(0.64 * blockHeight * 100 / Math.max(1, titleInk.tightBoundingRect.height)),
                                                               Math.floor(titleRoom * 100 / Math.max(1, titleInk.advanceWidth))))
        FontMetrics { id: titleBox; font.family: header.titleFont.family; font.weight: header.titleFont.bold ? Font.DemiBold : Font.Normal
                      font.pixelSize: header.titleSize }
        // trims the text's own line box to that ink, so the box of the lettering is what you see
        readonly property real titlePad: -(titleBox.ascent + titleInk.tightBoundingRect.y * titleSize / 100)
                                         + (blockHeight - titleInk.tightBoundingRect.height * titleSize / 100) / 2
        Row {
            id: logoRow
            anchors { left: parent.left; leftMargin: win.margin; top: parent.top; topMargin: header.topGap }
            spacing: 14
            SkinIcon { objectName: "headerLogo"; kind: "icon.logo"; size: win.layout.logoSize
                       // its middle on the middle of the capitals, not of the box that "p" and "d" stretch
                       y: Math.round(header.titlePad + titleBox.ascent
                                     + (capInk.tightBoundingRect.y + capInk.tightBoundingRect.height / 2) * header.titleSize / 100 - height / 2) }
            Item {                                   // the title and, on its baseline, the version: they read as one heading
                id: heading
                width: wordmark.width + (versionLabel.visible ? 6 + versionLabel.width : 0)
                height: header.blockHeight
                Row {                                // "Eq" in the title colour, "Updater" in the brand yellow
                    id: wordmark
                    objectName: "wordmark"
                    SkinText { id: wordmarkEq; objectName: "wordmarkEq"; kind: "text.title"; text: "Eq"; font.pixelSize: header.titleSize
                               topPadding: header.titlePad; height: header.blockHeight }
                    SkinText { objectName: "wordmarkUpdater"; kind: "text.title"; text: "Updater"; font.pixelSize: header.titleSize
                               topPadding: header.titlePad; height: header.blockHeight
                               color: Style.canary }
                }
                SkinText {
                    id: versionLabel
                    objectName: "versionLabel"
                    // never under the tabs: it goes when they reach it
                    visible: logoRow.x + win.layout.logoSize + logoRow.spacing + wordmark.width + 6 + implicitWidth + 8 <= nav.x + nav.width * (1 - nav.scale)
                    kind: "text.dim"
                    text: "v" + app.version
                    font.pixelSize: Math.max(11, Math.round(header.titleSize * 0.2))
                    opacity: 0.8
                    x: wordmark.width + 6
                    y: wordmark.y + wordmarkEq.y + wordmarkEq.baselineOffset - baselineOffset     // on the title's baseline
                }
            }
        }
        // The control group (account chip, the friends button while the list is hidden, troubleshooter, settings) ends where the
        // Friends pane and the footer icons end, on its own row above the tabs.
        Item {                                       // the pill under the tab you are on slides to the next one
            x: nav.x; y: nav.y; width: nav.width; height: nav.height
            scale: nav.scale; transformOrigin: nav.transformOrigin
            SkinThumb {
                id: tabThumb
                objectName: "tabThumb"
                readonly property var spec: Style.theme.components["nav.tab"]
                readonly property bool drawn: Style.pick(spec.textures, "selected", "") === ""       // else the skin has a picture for it
                opacity: drawn ? 1 : 0
                color: Style.pick(spec.colors, "selected", "transparent")
                radius: Style.round(spec.radius, width, height)
                target: { for (var i = 0; i < tabs.count; i++) if (!chat.open && win.pages[i].id === app.tab) return tabs.itemAt(i); return null }
            }
        }
        Row {
            id: nav
            objectName: "navRow"
            x: parent.width - width - win.layout.navRight
            y: header.topGap + gear.height + header.rowGap
            spacing: 2                             // each tab's own padding does the rest
            // long translations in a small window: the tabs shrink towards their right edge rather than cover the title
            readonly property real room: x + width - (logoRow.x + win.layout.logoSize + logoRow.spacing + wordmark.width + 10)
            // the tabs have their icons when those fit beside the title and its version
            readonly property real plainWidth: { var w = 0; for (var i = 0; i < tabs.count; i++) if (tabs.itemAt(i)) w += tabs.itemAt(i).plainWidth + spacing; return w }
            readonly property real iconRoom: header.width - logoRow.x - win.layout.logoSize - logoRow.spacing - (wordmark.width + 14 + versionLabel.implicitWidth)
                                             - win.layout.navRight - 16
            readonly property bool icons: plainWidth + 24 * tabs.count <= iconRoom
            transformOrigin: Item.Right
            scale: width > 0 ? Math.min(1, room / width) : 1
            Repeater {
                id: tabs
                model: win.pages
                SkinNavTab {
                    thumb: tabThumb
                    glyph: modelData.glyph
                    showGlyph: nav.icons
                    text: modelData.label
                    selected: !chat.open && app.tab === modelData.id          // no tab is lit while a conversation is open
                    badge: modelData.id === "mods" ? app.modUpdates
                         : modelData.id === "addons" ? app.addonUpdates
                         : modelData.id === "mpq" ? app.mpqUpdates : 0
                    unsaved: modelData.id === "tweaks" && tweaks.dirty
                    onClicked: { chat.close(); app.tab = modelData.id }
                }
            }
        }
        AccountChip {
            id: accountChip
            anchors { right: friendsButton.left; rightMargin: 12; verticalCenter: gear.verticalCenter }
        }
        // Shows and hides the friends list: its own colour while shown, grey while hidden, when it also carries the list's marks
        SkinIconButton {
            id: friendsButton
            objectName: "friendsToggle"
            dimmed: settings.friendsHidden
            width: 32; height: 32
            anchors { right: wrench.left; rightMargin: 4 }
            y: gear.y
            glyphKind: "friends"
            size: 24
            tip: settings.friendsHidden ? app.t("Show friends list") : app.t("Hide friends list")
            onClicked: settings.friendsHidden = !settings.friendsHidden
            Rectangle {
                objectName: "friendsAttentionBadge"
                visible: settings.friendsHidden && social.attentionCount > 0
                anchors { right: parent.right; rightMargin: -3; top: parent.top; topMargin: -2 }
                width: Math.max(16, attentionText.implicitWidth + 8); height: 16; radius: 8
                color: "#ed4245"                             // the unread mark's own red (SocialSidebar.qml)
                Text {
                    id: attentionText
                    objectName: "friendsAttentionText"
                    anchors.centerIn: parent
                    text: Math.min(99, social.attentionCount)
                    color: "#ffffff"; font.pixelSize: 10; font.weight: Font.DemiBold
                }
            }
        }
        // Troubleshooting: the wrench sits immediately left of Settings and is built exactly like it
        Item {
            id: wrench
            objectName: "troubleshootingWrench"
            property bool returned: false                                 // see SkinToolTipArea
            onActiveFocusChanged: if (!activeFocus) returned = false
            width: 32; height: 32
            anchors { right: gear.left; rightMargin: 4 }
            y: gear.y
            activeFocusOnTab: true
            Accessible.role: Accessible.Button
            Accessible.name: app.t("Troubleshooting")
            Keys.onSpacePressed: { win.troubleByKey = true; win.openTroubleshooting() }
            Keys.onReturnPressed: { win.troubleByKey = true; win.openTroubleshooting() }
            Rectangle {      // focus ring: not when the mouse opened Troubleshooting and has closed it
                anchors.fill: parent
                visible: wrench.activeFocus && !wrench.returned
                color: "transparent"
                border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff")
                radius: width / 2
            }
            Rectangle { anchors.fill: parent; radius: width / 2; visible: wh.hovered; opacity: 0.18
                        color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
            SkinGlyph { kind: "wrench"; size: 24; anchors.centerIn: parent
                        color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
            HoverHandler { id: wh; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: { win.troubleByKey = false; win.openTroubleshooting() } }
            SkinToolTipArea { tip: app.t("Troubleshooter") }
        }
        Item {
            id: gear
            objectName: "settingsGear"
            width: 32; height: 32
            anchors { right: parent.right; rightMargin: win.margin }       // the same right edge as the friends pane and the footer icons
            y: header.topGap
            activeFocusOnTab: true
            Accessible.role: Accessible.Button
            Accessible.name: app.t("Settings")
            Keys.onSpacePressed: win.openSettings()
            Rectangle { anchors.fill: parent; radius: width / 2; visible: gh.hovered; opacity: 0.18
                        color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
            Rectangle { anchors.fill: parent; radius: width / 2; visible: gear.activeFocus; color: "transparent"
                        border.color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
            SkinGlyph { kind: "settings"; size: 24; anchors.centerIn: parent
                        color: Style.pick(Style.theme.components["text.link"].textColors, "normal", "#fff") }
            HoverHandler { id: gh; cursorShape: Qt.PointingHandCursor }
            TapHandler { onTapped: win.openSettings() }
            SkinToolTipArea { tip: app.t("Settings") }
        }
    }

    // ── pages: created on first visit, then kept (instant switching) ───
    // The friends list sits to the right of the pages at every supported window size. Hidden, it leaves them the whole width.
    SocialSidebar {
        id: sidebar
        property real shown: settings.friendsHidden ? 0 : 1           // slides off the right edge and back
        Behavior on shown { NumberAnimation { duration: Style.reveal; easing.type: Easing.OutCubic } }
        visible: shown > 0
        opacity: shown
        z: 20
        anchors { right: parent.right; top: header.bottom; bottom: footer.top; bottomMargin: 8
                  rightMargin: win.margin - (1 - shown) * (width + win.margin) }
    }
    Item {
        id: content
        objectName: "pageArea"
        anchors { left: parent.left; right: parent.right; top: header.bottom; bottom: footer.top
                  leftMargin: win.margin
                  rightMargin: win.margin + (sidebar.width + win.gap) * sidebar.shown
                  bottomMargin: 8 }
        Repeater {
            model: win.pages
            Loader {
                anchors.fill: parent
                active: app.visited.indexOf(modelData.id) >= 0
                visible: !chat.open && app.tab === modelData.id
                source: modelData.needs !== "" && !gameClient.has(modelData.needs) ? "pages/NotForClientPage.qml"
                      : modelData.id === "news" ? "pages/NewsPage.qml"
                      : modelData.id === "tweaks" ? "pages/TweaksPage.qml"
                      : modelData.id === "mods" ? "pages/ModsPage.qml"
                      : modelData.id === "addons" ? "pages/AddonsPage.qml"
                      : modelData.id === "mpq" ? "pages/MpqPage.qml"
                      : "pages/PlaceholderPage.qml"
                onVisibleChanged: if (visible && status === Loader.Ready && Style.quick > 0) arrive.restart()
                NumberAnimation on opacity { id: arrive; running: false; from: 0; to: 1; duration: Style.quick; easing.type: Easing.OutCubic }
                onLoaded: if (item.pageName !== undefined) item.pageName = modelData.label
            }
        }
        Loader {                                      // a conversation with a friend takes the whole page area
            id: conversation
            objectName: "conversation"
            anchors.fill: parent
            active: chat.open || opacity > 0          // it stays while it fades out, and takes no input meanwhile
            enabled: chat.open
            opacity: chat.open ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: chat.open ? Style.move : Style.quick; easing.type: Easing.OutCubic } }
            source: "ChatPanel.qml"
        }
    }

    // ── footer: status, PLAY, EqVoice, updates, players online (left), links (right) ──
    Item {
        id: footer
        objectName: "footerArea"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: win.layout.footerHeight
        Column {
            id: footerColumn
            anchors { left: parent.left; leftMargin: win.margin
                      verticalCenter: parent.verticalCenter }
            spacing: 8
            SkinBusyText {
                objectName: "statusLine"
                x: Math.max(0, (play.width - width) / 2)          // centred over PLAY
                kind: app.statusIsError ? "text.error" : "text.body"
                font.weight: Font.DemiBold
                font.underline: app.statusPage !== ""              // a warning with somewhere to go reads as a link
                // (what PLAY says goes first: it is not "ready" while it reads UPDATE)
                words: clientUpdate.needed && app.statusText === app.t("Ready to play") ? app.t("Game client update available") : app.statusText
                SkinAppear { watch: app.statusText }
                // A warning with somewhere to go is a link: the whole line is the target (Mod errors, Addon errors).
                MouseArea {
                    anchors.fill: parent
                    enabled: app.statusPage !== ""
                    visible: enabled
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { chat.close(); app.openStatusPage() }
                }
            }
            Row {
                id: playRow
                spacing: 14
                SkinSplitButton {
                    id: play
                    objectName: "playButton"
                    update: clientUpdate.needed                       // a new game client is out: UPDATE opens the window that installs it
                    text: !update ? launch.playText : clientUpdate.state === "installing" ? app.t("Updating…") : app.t("UPDATE")
                    enabled: launch.canPlay || update                 // (it can be updated before it can be played)
                    menuEnabled: launch.canPlay
                    menuOpen: menu.visible
                    onClicked: { menu.close(); if (update) clientUpdate.open(); else launch.play() }
                    onArrowClicked: menu.toggleFrom(play)
                }
                SkinRoundButton {                     // EqVoice: faded with a "!" until installed, then a green tick, or a blue arrow when there is a newer one. Either click: its menu
                    id: micButton
                    objectName: "voiceButton"
                    visible: voice.available
                    size: play.height
                    glyph: "mic"
                    faded: !voice.installed
                    alert: !voice.installed || voice.failed
                    ok: voice.installed && !voice.failed
                    update: voice.update
                    busy: voice.installing
                    tip: voiceMenu.showing ? "" : voice.tip
                    enabled: !app.busy || voice.installing
                    onClicked: voiceMenu.toggleFrom(micButton)
                    onMenuRequested: voiceMenu.toggleFrom(micButton)
                    SkinActionMenu { id: voiceMenu; objectName: "voiceMenu"; entries: voice.entries; onChosen: function (id) { voice.choose(id) } }
                }
                // One fixed slot holds every state, so nothing beside it moves: blue with the number of updates; faded when there are
                // none (a click then looks again); its arrow turns while it looks or updates.
                Item {
                    id: updateAllSlot
                    objectName: "updateAllSlot"
                    width: play.height; height: play.height
                    readonly property bool turning: app.updateAllRunning || app.checkingUpdates
                    readonly property bool lastFailed: app.updateAllFailed       // (always read: the bridge learns of a run by being asked during it)
                    SkinRoundButton {
                        objectName: "updateAllButton"
                        size: parent.height
                        kind: "button.update"
                        glyph: "download"
                        badge: app.updateAllCount
                        faded: app.updateAllCount === 0
                        busy: parent.turning
                        enabled: !app.busy || parent.turning
                        tip: app.updateAllRunning ? app.t("Updating…") : app.checkingUpdates ? app.t("Checking for updates…")
                             : (app.updateAllCount === 0 ? app.t("Addons and mods are up to date. Click to check again.")
                                : app.updateAllCount === 1 ? app.t("Update all addons and mods (1 update available)")
                                : app.t("Update all addons and mods ({count} updates available)").replace("{count}", app.updateAllCount))
                               + (updateAllSlot.lastFailed ? "\n" + app.t("The last update did not finish. See the log.") : "")
                        onClicked: if (app.updateAllCount > 0) app.updateAll(); else app.checkUpdates()
                    }
                }
                ServerChip { id: footerChip; anchors.verticalCenter: parent.verticalCenter }
            }
            Item {
                id: underPlay
                width: 1; height: clientSwitch.height
                SkinSegments {                       // which game client EqUpdater looks after: under PLAY
                    id: clientSwitch
                    objectName: "clientSwitch"
                    x: Math.round((play.width - width) / 2)
                    options: gameClient.choices
                    current: gameClient.selected
                    tip: app.t("Which game EqUpdater looks after. Each has its own folder, addons and settings. EqUpdater restarts to switch.")
                    onChosen: function (id) { gameClient.choose(id) }
                }
                Row {                                // what is going on, beside the switch: the buttons above stay where they are
                    x: play.width + playRow.spacing
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 14
                    SkinProgressBar {
                        objectName: "batchProgress"
                        opacity: visible ? 1 : 0                  // comes in softly
                        Behavior on opacity { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } }
                        visible: app.busy
                        width: 200
                        anchors.verticalCenter: parent.verticalCenter
                        indeterminate: !app.progressActive
                        value: app.progressValue
                    }
                    SkinBusyText {
                        objectName: "batchProgressText"
                        opacity: visible ? 1 : 0                  // comes in softly
                        Behavior on opacity { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } }
                        visible: app.busy && app.progressActive
                        anchors.verticalCenter: parent.verticalCenter
                        kind: "text.dim"
                        words: app.progressText
                    }
                    SkinButton {
                        objectName: "clientUpdateNotice"
                        opacity: visible ? 1 : 0                  // comes in softly
                        Behavior on opacity { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } }
                        visible: clientUpdate.notice !== "" && !app.busy
                        height: Math.min(implicitHeight, underPlay.height + 6)
                        anchors.verticalCenter: parent.verticalCenter
                        kind: "button.notice"
                        iconSize: 13
                        glyph: "download"
                        text: clientUpdate.notice
                        onClicked: clientUpdate.open()
                    }
                }
            }
        }
        Row {
            objectName: "footerLinks"
            anchors { right: parent.right; rightMargin: win.margin }
            y: footerColumn.y + playRow.y + play.y + (play.height - height) / 2      // level with the middle of PLAY
            spacing: 14
            SkinButton {
                objectName: "launcherUpdate"
                opacity: visible ? 1 : 0                  // comes in softly
                Behavior on opacity { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } }
                visible: app.updateVersion !== ""
                anchors.verticalCenter: parent.verticalCenter
                kind: "button.notice"
                iconSize: 13
                glyph: "download"
                text: app.t("Update available: v{version}").replace("{version}", app.updateVersion)
                onClicked: app.downloadUpdate()
            }
            Repeater {
                model: [{ k: "discord", url: app.discordUrl, label: "Discord" },
                        { k: "support", url: app.supportUrl, label: app.t("Donate through Ko-fi") }]
                SkinRoundButton {
                    objectName: "footerLink_" + modelData.k
                    size: play.height
                    glyph: modelData.k === "support" ? "coffee" : modelData.k
                    tip: modelData.label
                    Accessible.role: Accessible.Link
                    onClicked: app.openUrl(modelData.url)
                }
            }
        }
    }

    SkinMenu {
        id: menu
        objectName: "playMenu"
        heading: launch.heading
        entries: launch.entries
        onChosen: function (label) { launch.chooseDefault(label); close() }
        onAboutToShow: { launch.refresh(); place() }
        // Above the button, left edges in line, as in 2.x. Placed on every
        // open (and when its content changes size), not bound once.
        // (the menu is a child of the PLAY button, so x and y are in the button's coordinates)
        function place() {
            var o = play.mapToItem(C.Overlay.overlay, 0, 0)
            x = 0
            y = Math.max(4, o.y - height - 6) - o.y
        }
        onOpened: place()
        onHeightChanged: if (visible) place()
    }

    // Overlays are built the first time they are wanted, not at start-up.
    LazyOverlay { id: settingsL; z: 90; source: "SettingsOverlay.qml" }      // above the friends list (z 20)
    LazyOverlay { id: troubleL; z: 90; source: "TroubleshootingOverlay.qml"; wanted: diag.isOpen }   // all troubleshooting tools: one window
    LazyOverlay { z: 90; source: "CustomOverlay.qml"; wanted: customSrc.isOpen }
    LazyOverlay { z: 90; source: "SetupOverlay.qml"; wanted: setup.isOpen }
    LazyOverlay { z: 91; source: "ClientUpdateOverlay.qml"; wanted: clientUpdate.isOpen }
    LazyOverlay { z: 91; source: "CloudSyncOverlay.qml"; wanted: cloudSync.isOpen }
    LazyOverlay { z: 95; source: "LanguageOverlay.qml"; wanted: general.languagePromptOpen }
    LazyOverlay { z: 100; source: "DialogHost.qml"; wanted: dialog.open }

    LazyOverlay { z: 92; source: "AddFriendOverlay.qml"; wanted: social.addOpen }
    LazyOverlay { z: 92; source: "RenameFriendOverlay.qml"; wanted: social.renameOpen }
    LazyOverlay { z: 93; source: "LoginOverlay.qml"; wanted: account.loginOpen }

    // One plain surface over everything while this EqUpdater ends and the next one starts (main.py: restart_app, hand_over).
    Rectangle {
        id: cover
        objectName: "cover"
        anchors.fill: parent
        z: 1000
        color: win.color
        opacity: app.covered ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Style.move; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; enabled: app.covered; hoverEnabled: true; acceptedButtons: Qt.AllButtons
                    onWheel: function (w) { w.accepted = true } }
        SkinText { objectName: "coverText"; kind: "text.dim"; anchors.centerIn: parent; text: app.coverText
                   width: Math.min(implicitWidth, parent.width - 80); horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap }
        Connections {
            target: app
            function onCoverChanged() {
                if (!app.covered) return
                if (Style.openSelect) Style.openSelect.close()          // a list lies above the window's own items
                cover.forceActiveFocus()
            }
        }
        Keys.onPressed: function (e) { e.accepted = true }
    }

    function openSettings() {
        settingsL.seen = true
        if (settingsL.item) settingsL.item.open()
    }
    function openTroubleshooting() {
        diag.openView("overview")
    }
    // Closing Troubleshooting puts the keyboard back on the wrench that opens it.
    property bool troubleByKey: false
    property bool troubleWasOpen: false
    Connections {
        target: diag
        function onOpenChanged() {
            if (win.troubleWasOpen && !diag.isOpen)
                Qt.callLater(function () { wrench.returned = !win.troubleByKey; wrench.forceActiveFocus() })
            win.troubleWasOpen = diag.isOpen
        }
    }
}
