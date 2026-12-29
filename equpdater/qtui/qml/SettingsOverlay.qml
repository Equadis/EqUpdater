import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Settings. Game folder, launch and auto-install options, font, language
// (follows the Language tweak), skin and animation, session log. Skins are
// only selected here: open the folder, pick one, restore the default.
Item {
    id: root
    objectName: "settingsOverlay"
    visible: false
    property string folderError: ""
    function open() { visible = true; settings.rescanSkins(); general.rescanFonts() }
    function close() { if (visible) { visible = false } }
    focus: visible
    onVisibleChanged: if (visible) forceActiveFocus()          // so Escape reaches this window
    Keys.onEscapePressed: close()

    Rectangle {
        anchors.fill: parent
        color: Style.pick(Style.theme.components["scrim"].colors, "normal", "#99000000")
        HoverHandler { cursorShape: Qt.ArrowCursor }          // not the hand of whatever lies under the dim layer
        // Close only for a tap that really landed outside the window. A TapHandler on the scrim
        // also sees taps inside the window (the window's own handler does not stop siblings
        // below it), and a control that is rebuilt by its own click, as a theme change does,
        // lets its tap through. That is what used to close Settings on every selection.
        TapHandler {
            onTapped: function (ep) {
                var l = box.mapFromItem(null, ep.scenePosition.x, ep.scenePosition.y)
                if (l.x < 0 || l.y < 0 || l.x > box.width || l.y > box.height) root.close()
            }
        }
    }
    SkinPanel {
        id: box
        kind: "dialog"
        width: Math.min(640, parent.width - 40)
        height: Math.min(640, parent.height - 40)
        anchors.centerIn: parent
        TapHandler { }                                    // swallow clicks

        Item {
            id: head
            anchors { left: parent.left; right: parent.right; top: parent.top }
            height: 30
            SkinText { kind: "panel.header"; text: app.t("SETTINGS")
                       anchors.verticalCenter: parent.verticalCenter }
            SkinCloseButton { anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                              onClicked: root.close() }
        }

        Flickable {
            id: flick
                        anchors { left: parent.left; right: parent.right; top: head.bottom; bottom: parent.bottom
                      topMargin: 8 }
            contentWidth: width
            contentHeight: col.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            C.ScrollBar.vertical: SkinScrollBar {}

            Column {
                id: col
                width: flick.width - 14
                spacing: 8

                // ── GAME FOLDER ────────────────────────────────────────
                SkinText { kind: "text.heading"; text: app.t("GAME FOLDER") }
                Row {                                                  // [path] [folder] [find game]
                    spacing: 8
                    width: parent.width
                    SkinSearchField {
                        id: dirField
                        objectName: "gameDirField"
                        width: parent.width - openButton.width - findButton.width - 2 * parent.spacing
                        text: general.gameDir
                        placeholder: gameClient.folderExample
                        onAccepted: root.folderError = general.changeGameDir(text)       // Enter applies; typing alone never does
                        SkinToolTipArea { tip: app.t("Type or paste the path to your game folder, then press Enter to use it.") }
                    }
                    SkinIconButton { id: openButton; objectName: "openFolderButton"; kind: "icon.folder"; tip: app.t("Open folder")
                                     anchors.verticalCenter: parent.verticalCenter; onClicked: general.openGameDir() }
                    SkinIconButton { id: findButton; objectName: "findGameButton"; kind: "icon.search"; tip: app.t("Find game")
                                     anchors.verticalCenter: parent.verticalCenter
                                     onClicked: { root.close(); setup.open() } }
                }
                SkinText { visible: root.folderError !== ""; width: parent.width; wrapMode: Text.Wrap; kind: "text.error"; text: app.t(root.folderError) }
                SkinText { objectName: "installedElsewhereNote"
                           visible: !gameClient.has("client_update"); width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap
                           text: app.t("OctoLauncher installs, updates and repairs this game. EqUpdater starts it and manages its addons.") }
                Rectangle { width: parent.width; height: 1
                            color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }

                // ── ANTIVIRUS (Windows) ─────────────────────────────────
                Column {
                    objectName: "antivirusSection"
                    visible: general.isWindows && gameClient.has("mods")
                    width: parent.width
                    spacing: 6
                    SkinText { kind: "text.heading"; text: app.t("ANTIVIRUS") }
                    SkinButton {
                        objectName: "defenderButton"
                        kind: "button.small"
                        text: app.t("Exclude from Defender")
                        onClicked: root.folderError = general.excludeFromDefender()
                        SkinToolTipArea { tip: app.t("Asks Windows to stop scanning the game folder. Antivirus can wrongly block mods. Windows asks you to confirm.") }
                    }
                    Rectangle { width: parent.width; height: 1
                                color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
                }

                // ── GAME LAUNCHER (Linux) ───────────────────────────────
                Column {
                    visible: general.hasLauncher && gameClient.has("runner")
                    objectName: "launcherSection"
                    width: parent.width
                    spacing: 6
                    SkinText { kind: "text.heading"; text: app.t("GAME LAUNCHER") }
                    SkinText { kind: "text.body"; text: app.t("Launch command")
                               SkinToolTipArea { tip: app.t("Leave empty to use Wine, or UMU if Wine is not installed. {exe} stands for the game's path; without it, the path is added at the end.") } }
                    SkinSearchField {
                        objectName: "launchCommandField"
                        width: parent.width
                        text: general.launcher.launch_command
                        placeholder: "umu-run {exe}"
                        onEdited: function (t) { general.setLauncher("launch_command", t) }
                    }
                    SkinText { kind: "text.body"; text: app.t("Wine prefix") }
                    SkinSearchField {
                        objectName: "winePrefixField"
                        width: parent.width
                        text: general.launcher.wine_prefix
                        onEdited: function (t) { general.setLauncher("wine_prefix", t) }
                    }
                    SkinText { width: parent.width; kind: "text.dim"; text: general.runnerText; wrapMode: Text.Wrap }
                    SkinText { kind: "text.body"; text: app.t("Environment variables")
                               SkinToolTipArea { tip: app.t("Optional. One NAME=value per line, given only to the game when PLAY starts it – for example DXVK_HUD=fps.") } }
                    Rectangle {
                        width: parent.width; height: 70
                        color: Style.pick(Style.theme.components["input"].colors, "normal", "#222")
                        border.color: Style.pick(Style.theme.components["input"].borderColors, "normal", "#555")
                        TextEdit {
                            objectName: "envVarsField"
                            anchors { fill: parent; margins: 6 }
                            text: general.launcher.env_vars
                            font.family: "Consolas"; font.pixelSize: 12
                            color: Style.pick(Style.theme.components["input"].textColors, "normal", "#fff")
                            selectByMouse: true
                            onTextChanged: if (text !== general.launcher.env_vars) general.setLauncher("env_vars", text)
                        }
                    }
                    SkinText { visible: general.envProblems !== ""; width: parent.width; kind: "text.error"
                               wrapMode: Text.Wrap; text: general.envProblems }
                    Rectangle { width: parent.width; height: 1
                                color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }
                }

                // ── GENERAL ────────────────────────────────────────────
                SkinText { kind: "text.heading"; text: app.t("GENERAL") }
                SkinCheckBox { objectName: "clearWdbBox"; visible: gameClient.has("wdb"); text: app.t("Clear WDB on game launch")
                               checked: general.clearWdb; onToggled: general.clearWdb = !general.clearWdb
                               SkinToolTipArea { tip: app.t("Deletes the game's WDB cache before each launch: the item and creature data it keeps is fetched again from the server.") } }
                Row {                                                  // one choice: what happens once the game is running
                    spacing: 10
                    SkinText { kind: "text.body"; text: app.t("After starting game"); anchors.verticalCenter: parent.verticalCenter
                               SkinToolTipArea { tip: app.t("What the launcher does once the game is really running. Friends and presence keep working in the background if it closes.") } }
                    SkinSelect {
                        objectName: "afterLaunchSelect"
                        fitContent: true
                        options: [{ id: "keep", label: app.t("Keep launcher open") },
                                  { id: "minimize", label: app.t("Minimise launcher") },
                                  { id: "close", label: app.t("Close launcher") }]
                        current: general.afterLaunch
                        onChosen: function (id) { general.afterLaunch = id }
                    }
                }
                Row {                                                  // the clock used beside messages
                    spacing: 10
                    SkinText { kind: "text.body"; text: app.t("Message time format"); anchors.verticalCenter: parent.verticalCenter }
                    SkinSelect {
                        objectName: "timeFormatSelect"
                        fitContent: true
                        options: [{ id: "24", label: app.t("24-hour") }, { id: "12", label: app.t("12-hour") }]
                        current: chat.twelveHour ? "12" : "24"
                        onChosen: function (id) { chat.setTimeFormat(id) }
                    }
                }
                SkinCheckBox { text: app.t("Animated background")
                               objectName: "animatedBackgroundBox"
                               checked: settings.animatedBackground
                               onToggled: settings.animatedBackground = !settings.animatedBackground }
                SkinCheckBox {                                          // depends on the box above; its own choice is kept while that is off
                    objectName: "pauseAnimationBox"
                    x: 26
                    enabled: settings.animatedBackground
                    opacity: enabled ? 1 : 0.5
                    text: app.t("Pause animation on loss of focus")
                    checked: settings.pauseWhenUnfocused
                    onToggled: settings.pauseWhenUnfocused = !settings.pauseWhenUnfocused
                }
                SkinCheckBox {
                    objectName: "discordShareBox"
                    text: app.t("Share Discord Status")
                    checked: general.discordShare
                    onToggled: general.discordShare = !general.discordShare
                }
                SkinText {
                    objectName: "discordShareNote"
                    x: 26
                    width: parent.width - x
                    kind: "text.dim"
                    wrapMode: Text.Wrap
                    text: app.t("Display your OctoWoW activity on your Discord profile while playing.")
                }
                SkinText {
                    objectName: "discordStatusLine"
                    x: 26
                    width: parent.width - x
                    visible: text !== ""
                    kind: general.discordStatusKind
                    wrapMode: Text.Wrap
                    text: general.discordStatus
                }
                Rectangle { width: parent.width; height: 1
                            color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }

                SkinButton { objectName: "clientUpdateButton"; visible: gameClient.has("client_update"); kind: "button.small"; text: app.t("Game client update")
                             onClicked: { clientUpdate.open(); clientUpdate.checkAgain() } }

                // ── QUICK INSTALL ──────────────────────────────────────
                SkinText { visible: gameClient.has("mods"); kind: "text.heading"; text: app.t("QUICK INSTALL") }
                Flow {                                                  // long translations put the second button below
                    objectName: "quickInstallRow"
                    visible: gameClient.has("mods")
                    width: parent.width
                    spacing: 8
                    SkinButton { objectName: "installRecommendedAddonsButton"; kind: "button.small"; text: app.t("Install recommended addons")
                                 enabled: !general.quickBusy
                                 onClicked: root.folderError = general.quickInstall("addons")
                                 SkinToolTipArea { tip: app.t("Installs the recommended addons that are missing, once. Addons you removed yourself are left out.") } }
                    SkinButton { objectName: "installEssentialModsButton"; kind: "button.small"; text: app.t("Install essential mods")
                                 enabled: !general.quickBusy
                                 onClicked: root.folderError = general.quickInstall("mods")
                                 SkinToolTipArea { tip: app.t("Installs the essential mods that are missing, once. Mods you removed yourself are left out.") } }
                }
                SkinText { objectName: "quickInstallStatus"
                           visible: text !== ""; width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap
                           text: general.quickModsText !== "" ? general.quickModsText + (general.quickAddonsText !== "" ? "  " + general.quickAddonsText : "")
                                                             : general.quickAddonsText }
                Rectangle { visible: gameClient.has("mods"); width: parent.width; height: 1
                            color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }

                CloudSyncSection { objectName: "cloudSyncSection"; visible: gameClient.has("cloud_sync"); width: parent.width }

                // ── APPEARANCE ─────────────────────────────────────────
                SkinText { kind: "text.heading"; text: app.t("APPEARANCE") }
                Grid {
                    columns: 2
                    columnSpacing: 12; rowSpacing: 8
                    verticalItemAlignment: Grid.AlignVCenter
                    SkinText { kind: "text.body"; text: app.t("Skin"); width: 60 }
                    Row {
                        spacing: 6
                        SkinSelect {
                            id: skinChoice
                            objectName: "skinSelect"
                            fitContent: true
                            options: { var out = []
                                       for (var i = 0; i < settings.skins.length; i++)
                                           out.push({ id: settings.skins[i].id, label: settings.skins[i].name })
                                       return out }
                            current: settings.currentSkin
                            onChosen: function (id) { settings.setSkin(id) }
                        }
                        SkinIconButton { objectName: "skinsFolderButton"; kind: "icon.folder"; tip: app.t("Open skins folder")
                                         onClicked: settings.openSkinsFolder() }
                    }
                    SkinText { kind: "text.body"; text: app.t("Font"); width: 60 }
                    Row {
                        spacing: 6
                        SkinSelect {
                            objectName: "fontSelect"
                            controlWidth: skinChoice.width          // the same width as Skin above; the list may be wider
                            // The "use the skin's own font" entry is shown as that font's name, and only when no other entry is that font
                            // (then choosing that entry is the same thing).
                            readonly property string sameAsSkin: {
                                var ch = general.fontChoices
                                for (var i = 0; i < ch.length; i++) if (ch[i].id !== "" && ch[i].installed && ch[i].family === skin.nativeFont) return ch[i].id
                                return ""
                            }
                            options: { var out = [], ch = general.fontChoices
                                       for (var i = 0; i < ch.length; i++) {
                                           if (ch[i].id === "" && sameAsSkin !== "") continue
                                           // each option is drawn in its own typeface, whatever font is in use now;
                                           // a font that is not installed is offered as a download (to the fonts folder)
                                           out.push({ id: ch[i].id, enabled: !ch[i].locked && general.fontBusy === "",
                                                      label: ch[i].id === "" ? skin.nativeFont
                                                             : ch[i].installed ? ch[i].family
                                                             : ch[i].family + " (" + app.t("download") + ")",
                                                      family: ch[i].id === "" ? skin.nativeFont : ch[i].family,
                                                      installed: ch[i].installed })
                                       }
                                       return out }
                            current: general.fontOverride === "" && sameAsSkin !== "" ? sameAsSkin : general.fontOverride
                            onChosen: function (id) {
                                var ch = general.fontChoices, missing = false
                                for (var i = 0; i < ch.length; i++) if (ch[i].id === id && !ch[i].installed) missing = true
                                if (missing) general.downloadFont(id); else general.setFontOverride(id)
                            }
                        }
                        SkinIconButton { objectName: "fontsFolderButton"; kind: "icon.folder"; tip: app.t("Open fonts folder")
                                         onClicked: general.openFontsFolder() }
                    }
                }
                SkinCheckBox {
                    objectName: "showFriendsBox"
                    text: app.t("Show friends list")
                    checked: !settings.friendsHidden
                    onToggled: settings.friendsHidden = !settings.friendsHidden
                }
                Row {                                         // only with several monitors: which one's resolutions the game lists
                    objectName: "gameMonitorRow"
                    visible: gameClient.has("display") && general.monitorChoices.length > 0
                    spacing: 8
                    SkinText { kind: "text.body"; text: app.t("Game monitor"); width: Math.max(100, implicitWidth); anchors.verticalCenter: parent.verticalCenter
                               SkinToolTipArea { tip: app.t("Which monitor's resolutions the game offers. EqUpdater keeps this right when Windows renumbers your monitors.") } }
                    SkinSelect {
                        objectName: "gameMonitorSelect"
                        fitContent: true
                        options: { var out = [], ch = general.monitorChoices
                                   for (var i = 0; i < ch.length; i++)
                                       out.push({ id: ch[i].id, label: ch[i].id === "" ? app.t("Main display (automatic)")
                                                                      : ch[i].id === "off" ? app.t("Off (do not manage)") : ch[i].label })
                                   return out }
                        current: general.gameMonitor
                        onChosen: function (id) { general.setGameMonitor(id) }
                    }
                }
                SkinText {
                    objectName: "fontStatus"
                    visible: general.fontStatus !== ""
                    width: parent.width
                    kind: "text.dim"
                    wrapMode: Text.Wrap
                    text: general.fontStatus
                }
                SkinText {
                    visible: settings.skinProblems.length > 0
                    width: parent.width
                    kind: "text.dim"
                    wrapMode: Text.Wrap
                    text: settings.skinProblems.join("
")
                    maximumLineCount: 6
                    elide: Text.ElideRight
                }
                Rectangle { width: parent.width; height: 1
                            color: Style.pick(Style.theme.components["divider"].colors, "normal", "#444") }

                // ── LANGUAGE ───────────────────────────────────────────
                SkinText { kind: "text.heading"; text: app.t("LANGUAGE") }
                SkinSelect {
                    objectName: "languageSelect"
                    fitContent: true
                    enabled: !tweaks.busy
                    options: tweaks.languageChoices
                    current: { var ch = tweaks.languageChoices
                               for (var i = 0; i < ch.length; i++) if (ch[i].current) return ch[i].id
                               return "" }
                    onChosen: function (id) { tweaks.setLanguage(id) }
                    SkinToolTipArea { tip: gameClient.has("tweaks") ? app.t("The language of EqUpdater and of the game. EqUpdater offers to restart to show the change.")
                                                                 : app.t("The language of EqUpdater. It offers to restart to show the change.") }
                }
                Item {                                          // bottom right: remove EqUpdater (installed Windows build only)
                    objectName: "uninstallRow"
                    visible: general.canUninstall
                    width: parent.width
                    height: uninstallButton.height
                    SkinIconButton {
                        id: uninstallButton
                        objectName: "uninstallButton"
                        kind: "icon.trash"
                        size: 20
                        anchors.right: parent.right
                        tip: app.t("Uninstall EqUpdater")
                        onClicked: general.uninstall()
                    }
                }
            }
        }
    }
}
