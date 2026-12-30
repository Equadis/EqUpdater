import QtQuick
import QtQuick.Controls.Basic as C
import EqUi

// Settings: groups of one-line settings (docs/v3/DESIGN.md). What a line means is behind its small i; what is wrong stays on screen.
SkinOverlay {
    id: root
    objectName: "settingsOverlay"
    property string folderError: ""
    function open() { shown = true; settings.rescanSkins(); general.rescanFonts() }
    function close() { shown = false }
    Keys.onEscapePressed: close()

    SkinScrim { box: box; onDismissed: root.close() }
    SkinWindow {
        id: box
        objectName: "settingsBox"
        maxWidth: 720
        maxHeight: 760                                    // a long window: it scrolls rather than fill a tall screen
        glyph: "settings"
        title: app.t("Settings")
        spacing: 22
        onCloseRequested: root.close()
        SkinSection {
            glyph: "folder"; title: app.t("Game folder")
            SkinRow {
                Column {
                    width: parent.width
                    spacing: 8
                    SkinSearchField {
                        id: dirField
                        objectName: "gameDirField"
                        width: parent.width
                        text: general.gameDir
                        placeholder: gameClient.folderExample
                        onAccepted: root.folderError = general.changeGameDir(text)       // Enter applies; typing alone never does
                        SkinToolTipArea { tip: app.t("Type or paste the path to your game folder, then press Enter to use it.") }
                    }
                    SkinStatus { tone: "err"; width: parent.width; text: root.folderError === "" ? "" : app.t(root.folderError) }
                    Flow {
                        objectName: "gameFolderRow"
                        width: parent.width
                        spacing: 10
                        SkinButton { objectName: "openFolderButton"; glyph: "folder"; iconOnly: true; text: app.t("Open folder"); onClicked: general.openGameDir() }
                        SkinButton { objectName: "findGameButton"; glyph: "search"; text: app.t("Find game")
                                     onClicked: { root.close(); setup.open() } }
                        SkinButton { objectName: "clientUpdateButton"; visible: gameClient.has("client_update"); glyph: "download"; text: app.t("Game client update")
                                     onClicked: { clientUpdate.open(); clientUpdate.checkAgain() } }
                    }
                    SkinText { objectName: "installedElsewhereNote"
                               visible: !gameClient.has("client_update"); width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap
                               text: app.t("OctoLauncher installs, updates and repairs this game. EqUpdater starts it and manages its addons.") }
                }
            }
            SkinRow {                                                   // Windows
                objectName: "antivirusSection"
                visible: general.isWindows && gameClient.has("mods")
                label: app.t("Antivirus")
                info: app.t("Asks Windows to stop scanning the game folder. Antivirus can wrongly block mods. Windows asks you to confirm.")
                SkinButton { objectName: "defenderButton"; text: app.t("Exclude from Defender"); onClicked: root.folderError = general.excludeFromDefender() }
            }
        }

        SkinSection {                                                   // Linux
            visible: general.hasLauncher && gameClient.has("runner")
            objectName: "launcherSection"
            glyph: "play"; title: app.t("Game launcher")
            SkinRow {
                label: app.t("Launch command")
                info: app.t("Leave empty to use Wine, or UMU if Wine is not installed. {exe} stands for the game's path; without it, the path is added at the end.")
                note: general.runnerText
                SkinSearchField {
                    objectName: "launchCommandField"
                    width: 320
                    text: general.launcher.launch_command
                    placeholder: "umu-run {exe}"
                    onEdited: function (t) { general.setLauncher("launch_command", t) }
                }
            }
            SkinRow {
                label: app.t("Wine prefix")
                SkinSearchField {
                    objectName: "winePrefixField"
                    width: 320
                    text: general.launcher.wine_prefix
                    onEdited: function (t) { general.setLauncher("wine_prefix", t) }
                }
            }
            SkinRow {
                label: app.t("Environment variables")
                info: app.t("Optional. One NAME=value per line, given only to the game when PLAY starts it – for example DXVK_HUD=fps.")
                note: general.envProblems
                noteKind: "text.error"
                Rectangle {
                    width: 320; height: 80
                    radius: 14
                    color: Style.pick(Style.theme.components["input"].colors, "normal", "#222")
                    border.color: Style.pick(Style.theme.components["input"].borderColors, "normal", "#555")
                    TextEdit {
                        objectName: "envVarsField"
                        anchors { fill: parent; margins: 10 }
                        text: general.launcher.env_vars
                        font.family: "Consolas"; font.pixelSize: 13
                        color: Style.pick(Style.theme.components["input"].textColors, "normal", "#fff")
                        selectByMouse: true
                        onTextChanged: if (text !== general.launcher.env_vars) general.setLauncher("env_vars", text)
                    }
                }
            }
        }

        SkinSection {
            glyph: "sliders"; title: app.t("General")
            SkinRow {
                label: app.t("Language")
                info: gameClient.has("tweaks") ? app.t("The language of EqUpdater and of the game. EqUpdater offers to restart to show the change.")
                                               : app.t("The language of EqUpdater. It offers to restart to show the change.")
                SkinSelect {
                    objectName: "languageSelect"
                    fitContent: true
                    enabled: !tweaks.busy
                    options: tweaks.languageChoices
                    current: { var ch = tweaks.languageChoices
                               for (var i = 0; i < ch.length; i++) if (ch[i].current) return ch[i].id
                               return "" }
                    onChosen: function (id) { tweaks.setLanguage(id) }
                }
            }
            SkinRow {                                                   // one choice: what happens once the game is running
                label: app.t("After starting game")
                info: app.t("What the launcher does once the game is really running. Friends and presence keep working in the background if it closes.")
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
            SkinSwitchRow {
                objectName: "clearWdbBox"
                visible: gameClient.has("wdb")
                text: app.t("Clear WDB on game launch")
                info: app.t("Deletes the game's WDB cache before each launch: the item and creature data it keeps is fetched again from the server.")
                checked: general.clearWdb
                onToggled: general.clearWdb = !general.clearWdb
            }
            SkinRow {                                                   // the clock used beside messages
                label: app.t("Message time format")
                SkinSelect {
                    objectName: "timeFormatSelect"
                    fitContent: true
                    options: [{ id: "24", label: app.t("24-hour") }, { id: "12", label: app.t("12-hour") }]
                    current: chat.twelveHour ? "12" : "24"
                    onChosen: function (id) { chat.setTimeFormat(id) }
                }
            }
            SkinSwitchRow {
                objectName: "discordShareBox"
                text: app.t("Share Discord Status")
                info: app.t("Display your OctoWoW activity on your Discord profile while playing.")
                infoName: "discordShareNote"
                note: general.discordStatus
                noteKind: general.discordStatusKind
                noteName: "discordStatusLine"
                checked: general.discordShare
                onToggled: general.discordShare = !general.discordShare
            }
        }

        SkinSection {
            glyph: "palette"; title: app.t("Appearance")
            SkinRow {
                label: app.t("Skin")
                Row {
                    spacing: 4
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
                    SkinIconButton { objectName: "skinsFolderButton"; glyphKind: "folder"; size: 20; width: 38; height: 38; tip: app.t("Open skins folder")
                                     onClicked: settings.openSkinsFolder() }
                }
            }
            SkinRow {
                label: app.t("Font")
                note: general.fontStatus
                noteName: "fontStatus"
                Row {
                    spacing: 4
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
                    SkinIconButton { objectName: "fontsFolderButton"; glyphKind: "folder"; size: 20; width: 38; height: 38; tip: app.t("Open fonts folder")
                                     onClicked: general.openFontsFolder() }
                }
            }
            SkinSwitchRow {
                objectName: "animatedBackgroundBox"
                text: app.t("Animated background")
                info: app.t("Also turns the movement of menus and windows on or off.")
                checked: settings.animatedBackground
                onToggled: settings.animatedBackground = !settings.animatedBackground
            }
            SkinSwitchRow {                                             // depends on the line above; its own choice is kept while that is off
                objectName: "pauseAnimationBox"
                enabled: settings.animatedBackground
                text: app.t("Pause animation on loss of focus")
                checked: settings.pauseWhenUnfocused
                onToggled: settings.pauseWhenUnfocused = !settings.pauseWhenUnfocused
            }
            SkinSwitchRow {
                objectName: "showFriendsBox"
                text: app.t("Show friends list")
                checked: !settings.friendsHidden
                onToggled: settings.friendsHidden = !settings.friendsHidden
            }
            SkinRow {                                                   // only with several monitors: which one's resolutions the game lists
                objectName: "gameMonitorRow"
                visible: gameClient.has("display") && general.monitorChoices.length > 0
                label: app.t("Game monitor")
                info: app.t("Which monitor's resolutions the game offers. EqUpdater keeps this right when Windows renumbers your monitors.")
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
            SkinRow {
                visible: settings.skinProblems.length > 0
                SkinText { width: parent.width; kind: "text.dim"; wrapMode: Text.Wrap; maximumLineCount: 6; elide: Text.ElideRight
                           text: settings.skinProblems.join("\n") }
            }
        }

        SkinSection {
            visible: gameClient.has("mods")
            glyph: "download"; title: app.t("Quick install")
            SkinRow {
                Column {
                    width: parent.width
                    spacing: 8
                    Flow {                                              // long translations put the second button below
                        objectName: "quickInstallRow"
                        width: parent.width
                        spacing: 10
                        SkinButton { objectName: "installRecommendedAddonsButton"; glyph: "puzzle"; text: app.t("Install recommended addons")
                                     enabled: !general.quickBusy
                                     onClicked: root.folderError = general.quickInstall("addons")
                                     SkinToolTipArea { tip: app.t("Installs the recommended addons that are missing, once. Addons you removed yourself are left out.") } }
                        SkinButton { objectName: "installEssentialModsButton"; glyph: "bolt"; text: app.t("Install essential mods")
                                     enabled: !general.quickBusy
                                     onClicked: root.folderError = general.quickInstall("mods")
                                     SkinToolTipArea { tip: app.t("Installs the essential mods that are missing, once. Mods you removed yourself are left out.") } }
                    }
                    SkinStatus { objectName: "quickInstallStatus"; width: parent.width
                                 text: general.quickModsText !== "" ? general.quickModsText + (general.quickAddonsText !== "" ? "  " + general.quickAddonsText : "")
                                                                    : general.quickAddonsText }
                }
            }
        }

        CloudSyncSection { objectName: "cloudSyncSection"; visible: gameClient.has("cloud_sync"); width: parent.width }

        Item {                                                          // bottom right: remove EqUpdater (installed Windows build only)
            objectName: "uninstallRow"
            visible: general.canUninstall
            width: parent.width
            height: uninstallButton.height
            SkinButton {
                id: uninstallButton
                objectName: "uninstallButton"
                glyph: "trash"
                anchors.right: parent.right
                text: app.t("Uninstall EqUpdater")
                onClicked: general.uninstall()
            }
        }
    }
}
