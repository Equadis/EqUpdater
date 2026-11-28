# QA checklist for the beta (what the automated suite cannot prove)

Automated: 1,190+ tests (core logic, every page and overlay in all six skins, installer logic, packaged self-test). This list is what a person must see. Tick on a **clean Windows user profile** with a real OctoWoW client, then once on Linux/Wine once the AppImage has been built (`LINUX.md`). Results so far: `QA_REPORT.md`. Note the build (`3.0.0-beta.1`), Windows version and GPU.

## 0. Install
- [ ] Run the installer exe with 2.x *closed*: it installs, starts, and "EqUpdater 3 Beta" is in the Start menu. 2.x's shortcuts still start 2.x.
- [ ] Run it with 2.x *open*: it refuses with a clear message and changes nothing.
- [ ] Run it again (same version): nothing breaks; the app still starts.
- [ ] Run it while EqUpdater 3 is open: refuses.
- [ ] SmartScreen / antivirus: note what appears.
- [ ] First launch: language question appears once; game found or Find-your-game panel; no empty window.

## 1. PLAY (highest priority)
- [ ] With a complete client: PLAY starts the game; the window minimises if "Minimize on launch" is on; PLAY returns when the game exits.
- [ ] Launch menu: pick VanillaFixes / WoW.exe / a .bat; the choice is remembered and shared with 2.x.
- [ ] "Clear WDB on launch": the WDB folder is emptied only when on.
- [ ] Auto Loot on/off in Tweaks, then PLAY: the behaviour in game matches (shift-loot).
- [ ] A mod in error, a missing `dlls.txt` entry, a damaged loader, the game already running: each gives a clear message and does not start a second game.
- [ ] Linux/Wine: Game launcher settings (command, prefix, environment) are honoured.

## 2. Game folder and first run
- [ ] Find: 2.x folder, OctoLauncher folder, a ZIP copy, an unfinished torrent copy are described correctly and nothing is changed by looking.
- [ ] Extract a real client ZIP to a new folder: progress, cancel (partial folder removed), result usable.
- [ ] Change folder in Settings: the old folder's records are cleared; mods/addons lists follow.
- [ ] The first-run question about mods/addons already there appears once.

## 3. Mods
- [ ] Install, update, disable, uninstall each official mod; `dlls.txt` matches.
- [ ] A hand-installed mod is listed under INSTALLED LOCALLY and adoptable ("Manage all").
- [ ] Add a custom git mod (a .dll, a .zip with files, an .mpq): the warning lists what goes where; remove it.
- [ ] Update all (mods then addons), preview shown only when something is held back; spinner; footer progress "n / total".
- [ ] 2.x and 3 agree about the same folder afterwards (open 2.x, no surprises).

## 4. Addons and MPQ
- [ ] Install/update/remove recommended addons; pfUI default profile applied once; SavedVariables untouched.
- [ ] A locally modified addon is *not* overwritten without asking.
- [ ] Custom git addon by URL; failure messages (bad URL, rate limit) are understandable.
- [ ] MPQ packs: install, update, replace (keeps `.bak`), uninstall, link a custom source.

## 5. Tweaks, Settings, Diagnostics
- [ ] Apply and Reset tweaks; open `Config.wtf` and check; a language change offers the restart.
- [ ] Settings: every toggle persists across restart; Low-memory rendering restarts and applies.
- [ ] Troubleshooting is one window: choosing a tool switches the view, Back returns, only X or Escape closes; Verify game files (read-only: nothing in the game folder changes), Login Doctor (repair asks first, keeps `.octobak`), Game Diagnostics, Export support ZIP (open it: no user name or paths).
- [ ] Open logs folder; force a crash report if possible.

## 6. Look and feel
- [ ] All five skins on every page and every dialog: nothing cut off, unreadable or overlapping; the Classic frame corners do not collide with content.
- [ ] Animated background plays smoothly, pauses when minimised, switches off from Settings; skin switch is instant.
- [ ] Window resize and maximise; minimum size; 125/150/200 % scaling; two monitors with different scaling.
- [ ] Keyboard only: Tab through the header, a page, a dialog; Escape closes overlays; Narrator/NVDA reads the nav and buttons.
- [ ] Server chip: dot, number, popover; "Show server status" off removes it.

## 6b. Account and friends
- [ ] Sign In (no service yet): the explanation appears; nothing pretends to sign in; "Create account" opens octowow.st in the browser.
- [ ] Sidebar: collapse and expand (remembered after a restart); add a friend by name and realm; the same name on another realm is a separate friend; duplicates refused; favourite, search, realm filter, sort; remove.
- [ ] Every friend shows the hollow "?" and the note explaining why; the online count is 0; nothing is requested (watch the network).
- [ ] There is no Social section in Settings. The friends list is on every page in every skin, with no collapse arrow, realm filter or sort button; Add Friend by forum name, search, favourite and remove work; the presence dot beside your avatar opens a four-entry menu (Online, Away, Do Not Disturb, Invisible).
- [ ] Narrow the window below 940 px with the sidebar open: it overlays the page instead of squeezing it.
- [ ] Turtle and Blizzard: every page, dialog, menu and tooltip looks like the skin; switching skins and restarting keep the choice.
- [ ] When OctoWoW provides sign-in and presence (`SOCIAL.md` section 4): repeat with a real account, a rate limit and an outage.

## 7. Endurance
- [ ] Leave it open 4+ hours, switching pages and skins now and then: memory in Task Manager stays near where it started.
- [ ] Sleep/resume the PC, change network, disconnect the network: no error dialogs; news and chip recover.

## 8. Not breaking 2.x
- [ ] After using 3, 2.x starts, shows the same game folder, mods and addons, and works.
- [ ] Uninstalling the beta (delete its folder) leaves 2.x untouched.
- [ ] Settings stays open when a skin, font, language or checkbox is chosen and when the default skin is restored; the scroll position is kept; each font button is drawn in its own face; Friz Quadrata and Object Sans read "(download)" until clicked, then download into the fonts folder and apply (needs the real font.download: NOT yet verified); Arial and OpenDyslexic need no download; Language is in Settings and not on the Tweaks page.
- [ ] Classic (2004): PLAY has the same steel button as Add Friend (hover, pressed, disabled).
- [ ] The skin list reads Bubbles, Classic (2004), Blizzard, Turtle, Minimal (Dark), Minimal (Light); a profile that had the removed Minimal skin now has Minimal (Dark).

- [ ] Settings shows APPEARANCE (Skin over Font, both compact) and LANGUAGE with flags; there is no Low-memory switch; the friends list never covers Settings.
- [ ] Announcements and Friends are the same distance from the window edges; the tabs are the same distance apart as the two news columns; resize and switch skins to check.
- [ ] Addons, Mods and MPQ rows show folder, link, trash, X in that order; an unavailable one is dimmed in place; Uninstall deletes the files, X leaves them.
- [ ] Footer server dot: green all online, yellow partial/unknown/old, red all offline; the popover ends with "Open source" and opens OctoBot's status page.
- [ ] Test login (needs `EQU3_SOCIAL_URL` and a running `tools/socialserver/server.py`): sign in by username, a taken name is refused, switch account, add a friend by name, favourites and search, click your dot for the four statuses, Invisible reads offline to a friend, close a launcher and watch it go offline within 30 s.

- [ ] Hosted test backend (after redeploying the Worker): sign in by username only (nothing else is asked), sign out and back in with just the name, try the same name in other capitals on a second computer (refused as already registered), a taken name is refused, add a friend on each computer, change status and watch it arrive within a second or two on the other computer, close one launcher and watch it go offline, pull a network cable and watch it reconnect, switch to Invisible and check the friend sees "Offline".
- [ ] With a real game: log in to a realm and check the friend sees "In-game" (the realm is shown only if its world-server address is known: run `tools/qa/realm_probe.py` to look, `--learn <realm>` to record it); at the login screen the friend sees "Launcher open".
- [ ] Wrench beside Settings in every skin: tooltip "Troubleshooting", opens the panel; each of the five actions does what its one-line description says (Verify and Diagnostics read only; Login Doctor edits only after Repair and a yes); X and Escape close every window; Font order is Default, Arial, Friz Quadrata, Object Sans, OpenDyslexic.
- [ ] Drop-downs (Skin, Font, Language): second click closes, outside click and Escape close, opening another closes the first; the Language list near the bottom opens upwards inside the window at 860x600. Classic with the animation off shows the Dark Portal still; focus loss keeps the frame, focus resumes it. A Launch_Stock.bat route is not called a damaged program.
- [ ] Row actions (Addons, Mods, MPQ), in each of the six skins: every action is an icon with a tooltip naming it (Install, Reinstall, Update, Manage, Check again, Replace, Open folder, Open repository, Uninstall, Stop managing); they line up from row to row, never overlap a name, and the confirmations and warnings are as before. Edit a file of an installed addon, mod and MPQ: an asterisk appears straight after its name (tooltip "Modified locally") and no "Modified locally" words; a very long name is cut with an ellipsis but the asterisk stays; restore the file and the asterisk goes.
- [ ] Blizzard skin: the text is Open Sans; Settings > Font > Skin default previews Open Sans; picking Arial or OpenDyslexic overrides it and picking Skin default returns to it; the other five skins look as before.
- [ ] Sign-in (hosted test backend, after redeploying the Worker): only a username field and a Sign in button are shown; Enter signs in; a taken name (in any capitals) is refused with one line of text; nothing mentions a key, password or code.
