# EqUpdater 3.0: what changed from 2.1.4

## 3.1.0

**Added after the first 3.1.0 download** (download the installer again to get these):

- A spinning ring in place of the dots on loading messages.
- The microphone button works with the Forever client: it installs EqVoice 1.2.0 there, and it starts with the game while EqUpdater is open.
- A left or right click on the microphone opens its menu, and a blue download arrow on it means a newer EqVoice is out.
- Cloud sync also carries one chosen character's key bindings, chat settings and CAW DPS Meter's settings (1.12).
- "Updating..." no longer stays on screen after an update that only changed mods.

### New

* **EqVoice**, the voice chat, has a microphone button beside PLAY instead of a row in Mods (Windows, 1.12 client). It is faded until EqVoice is installed. Install, in its menu, installs it with the mods it needs, and says why if that fails. Once installed it shows a green tick; in the game, type /vc. Click it to update or uninstall it. An EqVoice you installed as a mod is kept.
* **EqLogin**, a new essential mod, saves your accounts on the login screen and switches between them. Passwords are encrypted for your computer only.
* **WoW: Forever** also shows the Mods and MPQ tabs, each saying why that client has none.
* **VanillaFixes** asks about your mod list only when the list really changes.
* **Download updates** is a blue button beside the microphone with the number of addon and mod updates. With none, a click checks again.
* **UPDATE:** when the game client is out of date, PLAY becomes a blue UPDATE button. Take the new files from OctoLauncher's copy of the game or choose a newer folder or ZIP. You can still play without updating.
* **Footer:** PLAY, EqVoice, updates and the server count stand together on the left. Discord and Ko-fi are filled round buttons on the right.
* **Themes** now share one layout, the same buttons and the same font. They differ in colours and pictures only.
* **Game client update** no longer reports your tweaked `WoW.exe` as out of date.
* **Header:** there is a gap above the account and settings buttons, and a much larger EqUpdater title sits beside those and the tabs.
* **WoW: Forever has a Tweaks page**: frame rate limits, ground clutter, glow, death effect, camera distance and background
  sound. It changes only the game's own settings file, and Reset puts your settings back.
* **Load screens:** fixed the green static beside the game's own loading screens on wide monitors, and a new season now
  installs after you close the game if it was running.
* **Look:** a canary yellow, deeper red buttons that light up under the pointer (Delete from cloud is one), a cube for Mods
  and a file for MPQ, and the server count, Discord and Ko-fi level with PLAY.
* **Windows:** a click or scroll on an open window no longer reaches what is behind it. That now includes the window's own buttons: *Yes* in a question could also open the chat of the friend behind it.
* **Tweaks:** a star on the tab marks changes that are not applied yet.
* **Scrolling:** the scroll bar stays in view while Ctrl + wheel moves a list.
* **Tweaks:** "Applying tweaks…" no longer stays on screen after they are applied.
* **Motion:** chat windows fade in and out, and footer notices, status messages and pictures fade too. The server list colours its heading (green, yellow or red) and marks a realm or the website in red when down, and the Open in Browser button slides out from a post's title.
* **Read more / Show less** now unfold and fold where you can see it; hold **Ctrl** while scrolling to go five times as far.
* **Changelog scrollbar** no longer grows, shrinks and jumps while you scroll.
* **Animations**: posts and the friends list slide open and shut, and lists move smoothly when a group is folded or a row is added or removed.
* **Auto Dismount** also gets you off your mount when you attack.
* **Arial Rounded:** *Arial Rounded MT Bold* is in Settings > Font on a PC that has it.
* **Use Custom Load Screen Art:** the Christmas pictures are gone. The continent screens now rotate the two classic pictures, and Scarlet Monastery, Scholomance, Shadowfang Keep, Gilneas City, Karazhan Crypt, Emerald Dream and the Blade's Edge arena get a different picture, with coloured sides.
* **WoW: Forever support:** a *1.12 | Forever* switch under PLAY restarts EqUpdater into the other client. Each keeps its own game folder, addons and records; your account, friends, skin and preferences are shared. For Forever, EqUpdater starts the game (Windows only for now) and manages its addons. OctoLauncher still installs and updates that game.
* **Addons for Forever:** the Addons page lists 22 addons whose packages support that client, among them Questie, Deadly Boss Mods, BigWigs, RestedXP Guides and Bartender4. EqUpdater installs, updates and removes them from their GitHub releases, and you can still add others from a Git link. An addon folder you put there yourself is replaced only after you say yes, and a copy is kept. 1.12's addons and mods cannot work in Forever.
* **Custom Git addons and mods:** type just `owner/name`, such as `shagu/pfUI`, and EqUpdater looks for it on GitHub, GitLab, Gitea, Codeberg and OctoWoW Git (mods: GitHub, Codeberg and OctoWoW Git). A single match goes straight on; if several hosts have that name, you choose from a list. A host that could not be checked is named. Full addresses work as before.
* **Hide the friends list:** the arrow in its header, or *Settings > Appearance > Show friends list*. The pages take the full width. A header button brings it back and counts unread messages and friend requests. Sign-in, chat and presence carry on.
* **Cloud sync** (optional, *Settings > Cloud sync*): back up which addons, mods and MPQs you use, your preferences and tweaks, and restore them on another computer after reviewing a preview. On 1.12 it also carries key bindings, chat settings and CAW DPS Meter's settings. Game files, paths, passwords, your sign-in name and other addons' saved settings are never uploaded.
* **Linux support report:** the support ZIP now lists likely causes of a failed launch.

### Changed

* **Fewer requests:** the player count refreshes every 3 minutes, when you return to EqUpdater and when you open it. Friends' pictures are kept on your computer.

### Fixed

* **Two computers, one account:** when both had the game open, they no longer take the friends connection from each other every few seconds.
* **Linux:** Wine, Proton and UMU no longer receive the AppImage's own library and Qt folders.
* **Linux:** `WoW.exe`, `Data` and `dlls.txt` are found however they are capitalised.
* **Linux:** restarting after a language change restarts the AppImage.

## 3.0.5

* **Linux:** the AppImage starts again on current distributions (Ubuntu 24.04 and ZorinOS 18, Debian 13, Fedora, Arch, openSUSE). It used to abort on start with `undefined symbol` messages about GLib. It now uses the system's own C++ and GLib libraries, and every release is test-started on seven distributions first.

* **Use Custom Load Screen Art:** on a wide monitor the game's own loading screens (continents, dungeons, raids, battlegrounds and events) now have coloured sides instead of black ones, taken from each picture's edges. It takes effect the next time the game starts.

## 3.0.4

### New

* **Game client updates:** EqUpdater notices when the official client has new, missing or changed files and says so beside PLAY. If files are missing or out of date, the update window opens once each time you open EqUpdater; it is also under *Settings > Game client update*. Choose a ZIP or an updated client folder you already have: only what is needed is verified and installed, and a failed update is undone. No game files are downloaded.
* **Use Custom Load Screen Art** (Tweaks > Graphics, off by default): shows event or content release art on the two continent loading screens. Dungeon, raid, battleground and event screens are unchanged. The art is downloaded from EqUpdater's GitHub, and new art is picked up by itself. It needs VanillaFixes, and takes effect the next time the game starts.
* **Rename friends:** *right-click > Rename* gives a friend your own name, marked with `*`. It stays on your computer. Clear it to go back. Replaces *Copy Name*.
* **Folding friends list:** each section has an arrow, and stays the way you left it.

### Changed

* **Auto Dismount** now also covers attacking and attack abilities, and is put back before PLAY if an update or another launcher replaced WoW.exe.
* **EqUpdater updates:** if a newer version is out, you are asked each time you open EqUpdater (before, once per version). The link beside PLAY stays.
* **Discord status:** *Share Discord Status* is on for new installs. An existing install keeps its setting.
* **PLAY** is quicker: the list of monitor resolutions is no longer read on every launch.
* **Download:** *Code > Download ZIP* on GitHub includes the Windows installer and the Linux AppImage.

### Fixed

* **Renamed addon folders** stay managed and keep updating (for example *pfUI-Octo* renamed to *pfUI*).
* **Linux:** an addon whose `.toc` file differs only in capital letters is no longer reported as missing it.
* **News:** NEW! now clears on the next launch for posts you have already been shown (posts under three days old keep it).
* **Tweaks:** an old saved copy of WoW.exe is never written over a newer game, and a tweak with no place in a new game version is skipped.

## 3.0.3
* **Auto Dismount** (Tweaks, off by default): casting a spell while mounted gets you off your mount first, instead of "You are mounted". It is built into WoW.exe, so addons cannot get in its way. Profession spells that open a menu are left alone.
* **Discord status:** a line under *Share Discord Status* says why it does or does not show (Discord not running, not answering, waiting for the game). The support ZIP has a new `discord.txt`, and the launcher and the background process share one `presence.log`. If one Discord connection point does not answer, the next is tried.
* **Tweaks:** *Reset to defaults* is now a reset icon at the bottom right, and its question wraps instead of running off the panel.
* **Settings:** while a window is open, the mouse no longer shows a hand over the page behind it.
* **Nampower** now comes from brues-code/nampower.

## 3.0.2
* **Custom MPQ:** a **+** on the MPQ tab adds a texture pack from a link. It never overwrites a file you already have.
* *Add custom git mod* and *Add custom git addon* are now **+** icons.

## 3.0.1
* **Troubleshooting** keeps clicks, scrolling and the Tab key to itself, and closing it returns you to the wrench.
* *Run again*, *Check again* and *Export support ZIP* are plain icons with tooltips, and *Launch with diagnostics* has a play icon.
* **Discord status** shows the new OctoWoW logo.
* The server popup no longer flashes old numbers when opened.
* **Verify game files** is easier to read: findings in plain words, byte counts with separators, and the rest under *Scan details*.

## 3.0.0
* *Updated files:* the Font list no longer shows the heavy and slanted Object Sans styles as fonts of their own.
* *Updated files:* upgrading now removes the old "EqUpdater 3" and "EqUpdater 3 Beta" shortcuts.
* **Send** is a paper plane, and adding a friend is a **+** beside *FRIENDS*.
* **Your own fonts**: a folder button beside *Font* opens the fonts folder; fonts put there appear in the list.
* Drop-downs in Settings are only as wide as their longest choice.
* The program is named **EqUpdater3** in the Start menu, on the desktop and in Apps & features.
* A softer, lower sound for new messages.
* A plain speaker icon for Mute, closer to the close button.

## 3.0.0 Beta 7
* A friend's whole status line (status and realm or time) is in the status colour, in the list and in the conversation.
* The conversation's **Mute** button is a speaker icon, crossed out while muted. The friend menu entry is now **Mute** / **Unmute**.

## 3.0.0 Beta 6
* **Messages between friends**: click a friend. The conversation takes the page area; X or Escape goes back. Times are your local time (12 or 24-hour in Settings), with a date line for each new day. Needs the updated account service.
* **Unread count** (1 to 99) beside a friend, a short sound on a new message (not on Do Not Disturb; *Mute* per friend).
* **In Launcher** is shown for a friend with EqUpdater open and the game closed.
* **Away** now follows use of the whole computer, not only of EqUpdater, and also applies after the launcher is closed.
* **Text no longer cut off or overlapping** in the friends list, headers, tabs and Settings, including the first friend request.
* Friends no longer show a tooltip on hover.

## 3.0.0 Beta 5
* **Game folder row**: Browse is gone (type the path and press Enter, or use *Find game*); a folder icon opens the folder and a magnifying glass finds the game.
* **Uninstall**: a red bin at the bottom right of Settings (installed Windows build), with a confirmation. Settings and game files are kept.
* **Uninstalling** now refuses while EqUpdater is open and waits for the background process, instead of leaving files behind.

## 3.0.0 Beta 4
* **Share Discord Status** (Settings > General, off by default): "Playing OctoWoW" with the realm type, realm and elapsed time on your Discord profile while the game runs, including after the launcher is closed. See `DISCORD.md`.

## 3.0.0 Beta 3
* **Version** is shown as 3.0.0-beta.3. The final 3.0 will be offered to this build as an update.
* **Includes** the fixes from the verification round.

## 3.0 (update prompt)
* **A newer EqUpdater is announced**: once a day the launcher looks at its GitHub releases. A higher version shows a footer link and asks once whether to download it. Nothing installs by itself, and files replaced under the same version do not count.

## 3.0 (install and presence fixes)
* **Install** on an available mod works again (it did nothing in the new interface).
* **Custom Git mods**: one *Add Mod* button; a release with several files asks you to choose.
* **Background presence** works again after closing the launcher: the background process now reads the same saved sign-in. An Invisible player's new connection opens as Invisible.
* **Friends** playing show as *In-game* (with the realm when it is known). Realm names now work: the world server shares the login server's address, and every connection to it was being ignored.

## 3.0 (final polish)
* **Sign-in uses real accounts** (`accounts.equadis.dev`): you sign in or register on its page in your browser, with a password and a verified e-mail. The passwordless username test service is no longer built in; names and friends made there do not carry over. Background presence uses the same account.
* **Header**: profile chip, Troubleshooter and Settings end on the Friends pane's right edge and share the tabs' row when the window is wide enough; in a narrow window they move to the row above, so nothing overlaps the tabs.
* **Status menu** shows its tick at the far right of the selected row; the coloured dot stays on the left.
* **Flags**: English is the UK flag; Spanish carries its crest.
* **Links** are underlined (colour and hover unchanged). **Tooltips** for Settings, Troubleshooter, Server Population, Discord and Donate through Ko-fi; tooltips are one clean shape with no seam, sit above or below their control and shift at window edges. Auto Loot and FOV tips have line breaks.
* **Back** buttons are a top-left arrow mirroring the X. **Button groups** share the width of their widest member; the Troubleshooting window fits its buttons and descriptions; skin and font dropdowns match; "Keep launcher open" fits its text.
* **Removed** the "restore default skin" arrow and the "Skin default" wording. **One reload arrow** everywhere (the one in *Look again*). Server population is 50% larger; the Discord and Ko-fi icons are a fifth smaller than that, and the Minimal skins use the Discord logo.
* **Version** is 3.0; the app and installer are named EqUpdater 3 (the old beta shortcut is retired on install).

## Beta 2 (3.0.0-beta.2)
* **Settings simplified.** *After starting game* is one dropdown (Keep launcher open / Minimise launcher / Close launcher) instead of two checkboxes; if both old boxes were on, Close wins. Minimise and Close act only once the game itself is seen running, never after a failed launch. *Pause animation on loss of focus* sits under *Animated background* and is greyed out (its choice kept) while the animation is off. The footer server-status switch is gone: the chip is always shown (an old "off" is dropped).
* **QUICK INSTALL** replaces the two standing "install essential mods / recommended addons" checkboxes with two one-off buttons. They install only what is missing, never what you removed yourself, report a short summary, and refuse a second run while one is in progress. Nothing installs on its own any more (folder change, startup, update, repair or migration).
* **Game folder row**: `[path] [Browse] [Find game] [folder]`. Press Enter in the field to use a typed or pasted path (quotes, `file://` URLs, UNC, Wine `Z:` paths accepted); the old Change button is gone. Applying the folder you already use resets nothing.
* **Defender exclusion**: the elevated command now reports through a normal per-user folder (the old restricted temp folder could be unwritable for the elevated process, which looked like "did not report back"). Success is reported only when Defender confirms it; an unreadable answer is settled from Defender's own event log, otherwise it is shown as *not confirmed* (not as a failure), with the facts in the log.
* **Compact Git dialogs** grow with their content instead of fixed 260/420 px boxes. **The version** sits beside the EqUpdater title (small, on its baseline) instead of in the footer (in Battle.net, where the tabs sit beside the logo, it yields to them below 960 px width).
* **OctoBot statistics**: a missing `/api/snapshot` is looked for again hourly (was daily), so deploying the Worker reaches running launchers within the hour.

## New
* **A new interface** (Qt Quick, GPU-drawn) with the same five pages: News, Tweaks, Addons, Mods, MPQ.
* **Six skins**, selected in Settings: Bubbles (default), Classic (2004), Blizzard, Turtle, Minimal (Dark), Minimal (Light) (the last two are full skins in the style of those launchers, drawn from scratch). A skin is a folder of JSON and images; players can make their own (`SKINNING.md`, `COMPONENTS.md`, `starter-skin/`). There is no skin editor or marketplace, deliberately.
* **Animated background** (WebP) that pauses when minimised or, if you choose, unfocused. Idle CPU about 0.3 % against 47 % in 2.x with the animation on.
* **News rebuilt**: cached listing and bodies, no request on scroll, NEW marks, Read more / Load more per panel, works offline from cache.
* **Find your game**: finds the folder 2.x or OctoLauncher uses, or a ZIP/torrent copy, and can extract a ZIP/TAR you downloaded, safely (no path escapes, no links, never overwrites).
* **Server status chip** in the footer (players online, whether the login server answers), from OctoBot's public files; can be turned off.
* **Diagnostics in one place**: recorded launches with a plain-language outcome, a read-only "Verify game files", Login Doctor with a confirmed repair, a redacted support ZIP.
* **Per-item progress** ("3 / 12 pfUI") for batch installs and Update all; an Update-all button with a spinner.
* **Crash reports** and a log folder; one window per data folder.
* **Low-memory rendering** option; **pooled lists** that stay smooth with hundreds of addons.
* **Startup** about 0.8 s packaged (2.x: 3.1 s). Skin switch 90 ms, tab switch 7 ms.

* **Optional account and friends** (see `SOCIAL.md`): an account chip in the header, a collapsible friends sidebar with local friend management, presence states, and a Social section in Settings. **Sign-in and live presence are not operational: OctoWoW offers no service for either yet.** The friends list works locally and says its statuses are unavailable.

## Safer
* WoW.exe, Auto Loot, dlls.txt, Config.wtf, dxvk.conf, MPQ and pfUI files are written atomically (a failed write leaves the old file), and WoW.exe is never truncated before its replacement is ready (2.x could leave a 0-byte WoW.exe).
* One lock per game folder so two operations cannot interleave.
* Skins can never run code, read the game folder or reach the network.

## Removed or different
* **No base-client download or repair** (the aria2/torrent downloader is gone). Bring your own client.
* No in-app update notice yet; install the new installer.
* Linux AppImage: built and self-tested in CI (headless); not yet tried on a real desktop or with Wine, UMU or Proton.
* Memory use is higher (graphics device): see `KNOWN_ISSUES.md`.

## Unchanged on purpose
The planner's product rules (what Update all may touch and why), recovery, confirmations, mod/addon/MPQ ownership records, the settings file shared with 2.x, every translation (en, de, es, pt-BR, ru, zh-CN), and the lifted 2.x logic itself (`equpdater/core/*`), which is the same code with the Tk calls taken out.

## Numbers
Automated tests: 1,200 (2.x branch: 881), all passing; see `TESTING.md`. Measurements and method: `PERFORMANCE.md`.

## Beta prep (2026-11-25)
* Installer: uninstall (Apps & features, `--uninstall`), silent mode with exit codes, marker file, deferred self-delete fix.
* Server status: snapshot-first client with static fallback (OctoBot PR 77, not deployed).
* Social: unavailable services can no longer disturb the launcher; every skin lays out the account chip and sidebar (Turtle WoW `navOffset`); opaque sidebar backing in narrow windows.
* Linux: AppImage build script, pruned Qt layouts, CI job (never run). New docs: `LINUX.md`, `OCTOWOW_INTEGRATION_PROPOSAL.md`, `QA_REPORT.md`.

## Beta 1 revision after manual testing (2026-11-27)
* **Friends sidebar simplified**: always visible, no collapse or hide, no realm filters or sort; friends are OctoWoW forum user names; each shows the name, avatar, a presence dot and `Status ・ Realm` (realm only while in game); favourites first, then by presence, offline last; Add / Remove Friend, search, right-click menu, online count. No character, class, level, guild or zone anywhere.
* **Presence menu** on the dot beside your avatar: Online, Away, Do Not Disturb, Invisible. Invisible is sent to the service as `invisible` (a service must show you as offline).
* **Settings > Social removed.** Fixed defaults; 10 obsolete keys are deleted from existing settings on start-up. Refresh is one batched request about every five seconds and is not a setting. Friend login notifications are gone.
* **Language moved** from the Tweaks page to Settings (same stored value, same game patch).
* **Skins**: six (the standalone Minimal is removed; its users get Minimal (Dark)); names Blizzard, Turtle, Minimal (Dark), Minimal (Light); no "· EqUpdater" suffix; fixed order.
* **Classic (2004)**: PLAY uses the same steel button texture as the other Classic buttons.
* **Settings no longer closes** when something is selected (a tap that rebuilt its own button fell through to the scrim). The skin list is only replaced when it really changes.
* **Font selector**: each option drawn in its own face; **Object Sans** added (licence not confirmed, see `fonts/README.txt`).

## Beta 1 revision 2 (2026-11-27)
* **Layout**: the friends list no longer draws over Settings (Settings is above it); one set of spacing constants (`gap`, `margin`): the navigation tabs, the News panels and the pages-to-friends gap are the same distance apart, and Announcements and Friends are the same distance from the window's left and right edges, in every skin and size.
* **Settings**: an **Appearance** group (Skin, Font: compact drop-downs, each font drawn in its own face); the **Language** drop-down shows the country flag (bundled images) for the selected language and each option; **Low-memory rendering removed** (it only changed the launcher's own window).
* **Server status**: the dot is green (every realm online), yellow (partial, degraded, unknown or old data) or red (every realm offline, never from old data); the popover keeps the overall status, players, each realm, website and login response, shows age beside a stale value, and ends with one link, **Open source ↗** (OctoBot's status page).
* **One set of row actions** on Addons, Mods and MPQ: open folder, open repository, uninstall (trash), stop managing (X), always in that order and place, from one shared component.
* **Simplification**: explanatory paragraphs moved into tooltips (Tweaks rows, Linux launcher settings), dim text enlarged by 1 px.
* **Temporary username login and a shared test backend** (development only, see `SOCIAL_TEST_BACKEND.md`): friends are kept on the server, presence is a five-second heartbeat that expires, Invisible reads as offline to others, launcher-open versus in-game and the realm are detected (`core/gamewatch.py`), and a development-only simulation and multi-launcher tool allow testing without a game or several PCs.

## Beta 1 revision 3 (2026-11-28)
* **Hosted social test backend** (`cloudflare/social`, Worker `equpdater-social`, one SQLite-backed Durable Object with WebSocket Hibernation) and its local Python twin, protocol v2: real accounts behind the username sign-in (random session token and recovery code stored only as hashes; names owned for good; recovery on another computer; tester key; rate limits, caps and a daily request ceiling; private aggregate metrics).
* **Presence is pushed, not polled**: one WebSocket per launcher, state changes sent at once, only the changer's friends told, a tiny ping as heartbeat, expiry of silent connections, reconnection with exponential back-off and jitter that restores friends and presence. Invisible never exposes activity or realm.
* **Secrets in the credential manager** (session, recovery code, tester key); never in settings or the package.
* **Realm detection investigated on a real client**: `Config.wtf` is not a reliable current realm and is no longer used; "connected to a realm" is read from the connection table; the realm is named only from a known world-server address.
* **Fonts are downloaded, not bundled**: only OpenDyslexic ships (Arial is the system's). Friz Quadrata and Object Sans show as "(download)" in Settings > Font until clicked; the click downloads the archive over HTTPS (font.download only) into the app-data fonts folder, registers it and selects it. `core/fontstore.py`; the Object Sans licence gate and `--with-unlicensed-fonts` are gone.
* Cost model and safeguards: `SOCIAL_COSTS.md`.
* **Troubleshooting is its own panel** (wrench left of Settings, per-skin icon, tooltip "Troubleshooting"): one row per tool with a one-sentence description; removed from Settings. The five [Close] text buttons are now an X in the top-right of Settings, Troubleshooting, Diagnostics, Custom source and Find your game (Cancel buttons unchanged). Escape now reaches those windows (it did not when nothing had been clicked). Font list order: Default, Arial, Friz Quadrata, Object Sans, OpenDyslexic. "Browse..." and "Find..." lose their ellipses.

## Beta 1 revision 4 (2026-11-28)
* **One drop-down for every selector** (`EqUi/SkinSelect.qml`: Skin, Font, Language): the button toggles it (the second click closes it; before, the press that closed it was followed by a click that opened it again), a press elsewhere, Escape or choosing an option closes it, and opening another closes it. It opens downwards, or upwards when there is more room above, is never taller than the room it has, scrolls inside when the options do not fit, and follows window resizes and scrolling. It lives in the window's overlay, so nothing clips it.
* **Settings text**: "Pause animated background on loss of focus" (same setting).
* **Classic (2004)** shows a still frame of its own Dark Portal animation (frame 99 of 288, the sharpest, same 800x450, same crop rule) when the animation is off, instead of an unrelated picture. A paused animation keeps its current frame and resumes on focus; with the animation off, nothing is decoding or drawn.
* **Troubleshooting is one window**: the overview (button and one-sentence description per tool) and Game Diagnostics, Verify game files, Login Doctor and the session log are views of it, with one shared state (`diag.view`). **Back** returns to the overview; only the **X** or **Escape** closes it. The separate Diagnostics overlay and its second row of tool buttons are gone.
* **Game Diagnostics layout**: **Export support ZIP** (no ellipsis; same confirmation) is the primary button at the top; the launch history shows a timestamp and a short outcome ("Early exit", "Successful", "Blocked") on equal rows with a selected state and scrolling; the detail pane (outcome, summary, errors and warnings, timeline) is one selectable, independently scrolling block that wraps long paths.
* **Redaction**: recovery and backup codes, refresh/access/id tokens, OTP codes and signed tokens (JWT) are removed from support ZIPs, in addition to passwords, tokens, URLs with credentials, user and account names.
* **Bug: a valid `.bat` was reported as "not a valid Windows program (a damaged or partial file)"**. Root cause: the launch preflight read the header of whatever file the route starts and demanded a Windows program header. A launcher script has none. Scripts (`.bat`, `.cmd`) are now judged as scripts (empty, binary or a renamed program are the only faults, and the message says "launcher script"); `.exe` and `.dll` are still checked as programs.

## Beta 1 revision 8 (2026-12-01)
* **Self-maintaining multi-monitor resolutions.** The game lists the resolutions of the right monitor on a PC with several monitors, with nothing to install or configure: EqUpdater remembers each monitor by its hardware id (so a Windows renumbering cannot point the game at a different monitor), uses the main display unless you choose another one in Settings > Game monitor, and manages the bundled VanillaMultiMonitorFix hook itself (no longer a Mods-page entry). Checked before every launch; one monitor: nothing happens. See `ULTRAWIDE.md`.

## Beta 1 revision 7 (2026-11-30)
* **Mod install errors say what happened.** A DLL the game has loaded now reads "in use by another program" (it was "Blocked by antivirus"); "antivirus" is shown only when Defender itself recorded a detection. A Defender exclusion is reported as applied only after Defender's own list contains the folder. Downloads are unpacked inside the game folder, so the one exclusion covers every write. A retry starts with a clean error. The support ZIP gains `file-operations.json` and `display-modes.json`.
* **Ultrawide**: before every launch EqUpdater checks which monitor's resolutions the game will be offered (several monitors) and, if VanillaMultiMonitorFix is installed but its monitor number is missing or stale, points it at the main display; a valid choice is never changed. `dxvk.conf` and `Config.wtf` are merged, never overwritten (a repair no longer resets resolution or window mode). See `ULTRAWIDE.md` (not yet confirmed in the game window).
* Server status drop-down toggles like the Font and Skin selectors; the Settings gear and Troubleshooting wrench have no tooltip; the update icon sits beside a mod's or addon's name and version; Update All shows a turning refresh arrow while it runs.

## Beta 1 revision 6 (2026-11-29)
* **OctoBot accounts** (code complete, deployed only to a restricted staging Worker): one account for OctoBot's website and EqUpdater. Register with a username, email and password; verify by one button in an email; sign in on OctoBot's page in your own browser (OAuth code + PKCE, so EqUpdater never sees your password); change username, password, email (new address must confirm), picture; manage sessions; delete the account. Unverified accounts cannot send or receive friend requests or show presence. scrypt password hashing, hashed single-use expiring links, lock-out and rate limits, no email address in any public response. The launcher still defaults to the temporary username test login until the service is opened (`octobot_account.ACCOUNTS_URL`, or `EQU3_ACCOUNTS_URL` to try it). Design, costs and the wipe procedure: `ACCOUNTS_DESIGN.md`.
* **Profile pictures**: 25 presets in five rows of five (Alliance and Horde men and women, the two faction flags, N'Zoth, C'Thun, Y'Shaarj) or your own, cropped on a square with a circular preview, resized to 256x256 in the browser, validated and rewritten server-side with all metadata dropped. Shown in the friends list and on OctoBot.
* **Friend requests** replace adding a friend at once: send, accept, decline, withdraw, remove (for both). Sidebar order: Favorites, Online, Offline, Friend Requests; accept/decline/withdraw icons.
* **"Online"** replaces "Launcher open". **In-game** is shown while WoW.exe runs, with the realm only when it can be told reliably.
* **Presence continues after the launcher closes while the game runs** (a small background process without the interface; it ends with the game, hands over when EqUpdater opens, never runs twice, honours Invisible and sign-out).
* **Mods, Addons and MPQ share one file-operation mechanism.** A failed write now says the real cause (file in use by the game, read-only, administrator rights, Controlled Folder Access, vanished after writing, path too long, disk full) instead of blaming the antivirus for everything, and offers one UAC restart only when administrator rights are the cause. Mod archives are unpacked in the app's staging folder, not the game folder.
* **"Ignore updates" is removed** from Addons, Mods and MPQ (saved flags are dropped). Updates are checked, never installed unasked: Update, or Stop managing.
* Settings gear tooltip; Status and Account menus share the one drop-down behaviour (toggle, outside click, Escape, flip up, scroll); Add Friend dialog: Username, X, one "Send Friend Request" button.

## Beta 1 revision 5 (2026-11-28)
* **Sign-in is a username and a button.** The temporary social login no longer asks for a beta/tester key and issues no password, recovery code, registration or verification code (the fields, dialog, "Recovery code" menu entry and "I have a recovery code" link are gone). Choose a name, press Sign in (or Enter). The name is registered the first time and is then reserved: nobody else can take it, online or not, and names are unique ignoring case. This computer keeps a random session token in the credential manager, silently; losing it loses the name (no recovery, no transfer: all test accounts will be wiped before official sign-in). Server side (Python twin and Worker, protocol v3): `/v1/recover` and the tester-key check are removed; validation, per-address rate limiting, the account and connection caps and the daily cap are unchanged; signing out no longer revokes the session; the database schema is unchanged, so existing test accounts are untouched. **The hosted Worker must be redeployed before this build can sign in against it.**
* **Blizzard skin uses Open Sans** (SIL OFL 1.1, static Regular and Bold bundled in the skin with its licence). "Skin default" in Settings > Font shows it; a font the player picked still wins; no other skin changed. A skin's `fontFiles` were silently ignored by the skin loader and now load.
* **Addons, Mods and MPQ rows use icons for actions**, one shared component (`SkinRowActions`): install and reinstall (download arrow), update (up arrow, new `icon.up` in all six skins), replace (circular arrow), manage (check), check again (circular arrow), then open folder, open repository (external link), uninstall (trash) and stop managing (X), in that order, at one size and spacing. Each has a tooltip naming the action (a version change or other detail on a second line). Mods' "Replace" was a right-click; it is now a visible icon. Descriptive states ("Local version newer", "Different source") are still words.
* **Locally modified items** show an asterisk straight after the name (`pfQuest*`, tooltip "Modified locally", the skin's warning colour, the name's own colour untouched) instead of the words; a long name is cut with an ellipsis but the asterisk stays. It goes when the item is no longer modified. Detection and the replacement safeguards are unchanged.

## Release candidate (2026-12-01)
* **Accounts** (OctoBot account service, `accounts.equadis.dev`): email verification through Resend, recovery of unverified sign-ups, the sign-in 403 fixed (EqUpdater now identifies itself), daily private backup with a tested restore, operator tools. Not the default address yet: set `EQU3_ACCOUNTS_URL` (see `ACCOUNTS_PRODUCTION.md`).
* **4GB Memory Patch** (Tweaks, on by default): the Large Address Aware flag is now a visible setting with a verified state in Game Diagnostics; reapplied before launch after an update or repair; a flag the game shipped with is never removed. See `MEMORY_PATCH.md`.
* **Close launcher after starting game** (Settings, off by default): closes the window once the game itself is running; friends and in-game presence continue in a small background process until the game closes. See `CLOSE_AFTER_PLAY.md`.
* **Multi-monitor resolutions** handled automatically (see `ULTRAWIDE.md`); still to be confirmed in the game's own video list on a 3440x1440 display.
* Translations (de, es, pt-BR, ru, zh-CN) for every new setting.

## Beta 1 final (2026-12-02)
* **Invisible is enforced by the service from the first instant**: a new connection is hidden until it says what it is (no timeout), or keeps the state of the connection it replaces.
* **Closing the launcher during a game no longer blinks Offline**: the background process connects before the launcher lets go.
* **The background process is windowless** (hidden console, no window) and logs to `<data>\logs\presence.log`.
* **`EQU3_DATA_DIR` isolates everything** (shared config, locks, caches, saved-session key); a normal install is unchanged.

## Beta 1 final fixes

* Account page moved to https://equadis.dev/account (site themes, password + confirm password, show/hide eyes). The old accounts.equadis.dev/account page redirects there; the service and sign-in cookie stay on accounts.equadis.dev.
* Friends list in sections (Favorites, Online, Away/DND, Offline) with realm and relative "last seen", offline sorted by most recent. Invisible users never show real activity or a timestamp. Last-seen needs the account service from this release.
* Short clickable warnings ("Mod errors ↗", "Addon errors ↗") open the relevant tab. Mod, addon and optional-file errors no longer disable PLAY.
* PLAY dropdown arrow toggles cleanly (no close-then-reopen); same logic for every dropdown.
* Compact Troubleshooting screen with icons; server-statistics panel renders correctly on first open; one tooltip style (centred, pointer, kept inside the window).
* Profile picture now syncs whichever official account address is configured (fixes the "E" placeholder).
* Uninstall no longer flashes a console window (`ping`): the delayed delete is PowerShell's own wait, and every background helper starts with no window.
