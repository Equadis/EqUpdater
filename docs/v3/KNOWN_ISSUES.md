# Known issues and limits (3.0)

## Accounts (3.0)
* The app signs in with real accounts at `accounts.equadis.dev`. **Registration is capped at 50 accounts** and sign-up mail is capped (80 a day); see `ACCOUNTS_PRODUCTION.md` before inviting more people.
* Names and friends from the old username-only test service (betas and early builds) do not carry over; sign in or register again.
* Older notes below that describe the username-only test backend are history: it is no longer built in.

Honest list, most serious first. "Not verified" means the code exists and its logic is tested with fakes, but it has not been seen working for real.

## New in Beta 2 and not yet seen on a real system
* **Defender exclusion:** the answer-file change (a per-user folder instead of a restricted temp folder) is the likely fix for "did not report back", but it has not been proven with a real UAC prompt. If it still fails you now get "not confirmed" (or a plain refusal) with the facts in the session log.
* **Linux AppImage:** still not run on a real desktop.
* **Battle.net skin:** the version label beside the title is hidden below 960 px window width, where the tabs need the room.
* OctoBot statistics come from the new `/api/snapshot` (about a minute fresh); launchers on Beta 1 look for it once a day.

## Not verified on a real system (needs a person)
1. **PLAY against a real game.** The whole launch pipeline (dlls.txt check, Auto Loot, preflight, spawn, minimise, watch, failure messages) is tested with the process start replaced. It has not been run against a real `WoW.exe` or `VanillaFixes.exe` by the developer in this build. `QA_CHECKLIST.md` item 1.
2. **Real installs of mods and addons over the network.** Install/update/uninstall/stash/rollback logic is the 2.x code and is covered by tests with fake releases; a live end-to-end install in 3.0 has not been done.
3. **The installer on a clean machine.** It was run into a temporary folder through its own code and the installed copy passed its self-test; the real installer window, Start-menu entry, desktop shortcut and SmartScreen behaviour have not been seen.
4. **Windows Defender exclusion** (the UAC prompt) and **Linux "Game launcher"** settings: logic tested with the system call replaced.
5. **Linux and Wine, macOS:** 3.0 has no AppImage and was not run on Linux at all. The Linux code paths are the 2.x ones; the Qt front end is expected to work but is untested there.
6. **HiDPI and screen readers.** Qt scales automatically and controls carry accessibility roles and names, but nothing has been checked at 150-200 % scaling or with Narrator/NVDA.
7. **Long runs.** A 5-minute scripted soak is flat; hours have not been run.

## Ultrawide and mod errors (revision 7; `ULTRAWIDE.md`)
* **Not verified in the game window:** that the in-game video list shows 3440x1440 on a several-monitor PC. The mechanism was measured (see `ULTRAWIDE.md`); the final check needs the game open on the affected PC.
* Defender's exclusion list is readable only by an administrator; whether the folder is excluded is read from Defender's own log (event 5007). A very old log may have rolled over, in which case the state shows "unknown".

## OctoBot accounts (revision 6; `ACCOUNTS_DESIGN.md`)
* **Not public yet.** Real email delivery (Resend) has not been run: it needs an API key and a verified sender domain. Until then the staging service captures mail for testing only.
* **Realm names** come from the world server the game is connected to (OctoWoW's three addresses, plus routes named in `mods/OctoLogin.log`). An unknown address shows "In-game" only. `Config.wtf` is not used. N'Zoth and C'Thun are from the client's log, not yet seen on a live connection.
* **Avatar art rights unverified:** the 20 race icons come from OctoBot's Dressing Room assets and the two flags from Wowhead's icon library; confirm distribution rights before a public release.
* The old username-only test service (`equpdater-social`) is untouched and still the default; its accounts are not wiped.

## Account and friends (beta 1 addition; `SOCIAL.md`)
* **Sign-in does not work, because there is nothing to sign in to.** OctoWoW has published no OAuth/OIDC service or API; the Sign In button says so. EqUpdater will not ask for your forum password or scrape the site. The sign-in code (OAuth with PKCE) is tested against a fake server only.
* **Friend statuses are unavailable**, because OctoWoW offers no character-presence service. The list is local; every friend shows a hollow "?" and the sidebar says why. Nothing is shared about you; the Social privacy settings are saved for when a service exists.
* Adding a friend by **forum user name** needs a service that resolves accounts to characters; the option is explained but unavailable.

## Behaviour you will notice
* **Memory is higher than 2.x**: about 186-217 MB idle against 98 MB, mostly the graphics driver. *Settings > Low-memory rendering* (restart) saves 30-45 MB at a little more CPU. Packaged start-up is about 0.8 s.
* **The server chip is often dim and "out of date".** It reads OctoBot's public files on GitHub Pages, which are refreshed far less often than promised (hours, measured). It never shows the server as offline because *EqUpdater* could not fetch an update; only OctoBot's own recent probe can colour the dot. A fresh, once-a-minute feed needs a change on OctoBot's side that has been proposed, not made (`OCTOBOT.md`).
* **No update notice.** 2.x showed "Update available" for itself; 3 does not. Update by running the new installer.
* **The footer count and status are not EqUpdater's measurement**; they are OctoBot's.
* **Not code-signed.** Windows SmartScreen and some antivirus programs distrust new unsigned programs. (A false positive is reported to the antivirus vendor by the project, not by you.)
* **Forum requests still identify as `EqUpdater/2.1.4`.** OctoWoW's protection was tuned to that pattern; the beta keeps it until they say a new version string is fine.
* **First launch after installing takes a few seconds longer**: the installer warms Qt's QML cache once.
* **A Qt bug** leaks memory when an animated WebP is reloaded; EqUpdater avoids reloading (a skin's animation stays loaded once visited, about 5 MB per animated skin).

## Missing or different from 2.x, on purpose
* **No base-client download or repair** (aria2/torrent removed): extract or point at a client you have. Verify game files is read-only.
* **No skin editor, marketplace or in-app skin import**: skins are folders you edit yourself.
* **Video skin backgrounds** (MP4/WebM) are not in the package (QtMultimedia left out to save 25 MB); no official skin uses one.
* **7z and RAR archives** cannot be extracted by "Find your game"; use your archive program, then choose the folder.
* No "pending client reconcile", "mirror status" or aria2 firewall notice (all belonged to the downloader).

## Missing from 2.x and not planned for the beta
* A native dark title bar (3 uses the system frame).
* Importing settings of the older *Octo Updater* directly into 3 (2.x did this on its first run; run 2.x once first, or enter the game folder again).
* Per-item progress for MPQ downloads and first-run installs (a single item shows the busy bar).

## Open decisions
* **Classic (2004) artwork**: the frame, button frame and login scene were supplied by the project owner and look game-derived. Redistribution rights must be confirmed before a public build (`SKIN_ASSETS.md`). Until then do not share the beta publicly.
* **OctoBot static snapshot** (option C in `OCTOBOT.md`): needs the OctoBot owner's approval.
* Whether the beta may use a new User-Agent string with OctoWoW's protection.

## Beta 1 final fixes: what to know

* An intermittent native Qt crash was seen twice in long automated runs on a development PC (not reproducible alone, not seen in use); stack capture is on in `tools/check.py` (`QT_CRASH.md`).
* Only warnings for conditions that exist are shown; there is no separate game-file (MPQ) warning because EqUpdater has no such state.
* Friends last-seen starts empty and fills as people go offline after the account service update.
* The tooltip look follows the written spec (no reference image was received).

## Reporting
See `BETA.md`. Please include the support ZIP (the wrench beside Settings > Troubleshooting) and your skin.

## Added in beta prep (see `QA_REPORT.md` for what was and was not verified)
* The OctoBot snapshot endpoint is not deployed; the footer chip uses the static feed, which is often hours old, and says so.
* The Linux AppImage is built and self-tested headless in CI, but has not been run on a real desktop. Starting the game through Wine, UMU or Proton is untested.
* The installer is unsigned (SmartScreen may warn).
* **Friz Quadrata and Object Sans are not bundled** (2026-11-28): Settings > Font offers them as "(download)"; a click fetches them from font.download into the app-data fonts folder. Their licences are the foundries' own (Object Sans: free trial, personal use only). The download has been tested against a fake network only; **the real font.download addresses have not been contacted**, and a site that blocks automated clients (a bot check) would make the download fail with a message.
* At the smallest window (860 px) the friends list is 210 px wide and long status lines are cut with an ellipsis.
* Friends are added by forum user name only and are not confirmed with the other person: there is no service to ask.

## Temporary test login and friends (2026-11-27)
* Sign-in by username has **no password**: anyone who can reach the test backend can claim any free name. It is for testing only and exposes no real account data.
* There is **no hosted test backend yet** (`devsocial.DEFAULT_URL` is empty). Out of the box the launcher shows "Sign-in is not available yet"; set `EQU3_SOCIAL_URL` (or host the server and put its address in `DEFAULT_URL`) to use it. Across machines it needs an https address (plain http works on a private network).
* Realm detection reads the realm the game itself writes to `WTF/Config.wtf` during the run; it has **not been verified with a real OctoWoW client logging into each realm**. When the client has not said, a player shows as `In-game` without a realm.
* The Low-memory rendering setting is gone (it never affected the game).

## Hosted test backend, realm detection, Object Sans (2026-11-28)
* The launcher in this beta signs in against a **hosted test backend** (`devsocial.DEFAULT_URL`, Cloudflare Worker `equpdater-social`). Signing in needs only a username. The deployed Worker must be redeployed with this build's server code before sign-in works against it. A release must clear that address.
* **Realm is usually not shown**: the launcher can tell "game open" from "connected to a realm", but it names the realm only from a known world-server address (none is published yet), never from `Config.wtf`. Players show as "In-game" without a realm until OctoWoW publishes the addresses or a tester records them (`tools/qa/realm_probe.py --learn`). See `SOCIAL_TEST_BACKEND.md`.
* **Cross-machine behaviour has not been verified**: the hosted backend has only been exercised from one computer.
* **Bundled fonts**: OpenDyslexic (SIL OFL) ships in `fonts/`, and the Blizzard skin carries its own Open Sans (SIL OFL, with its licence, in `skins/battle-net/fonts/`); Arial is the system's own (on a system without it Qt substitutes a similar sans). The two Friz Quadrata files stay in the source tree for the legacy 2.x build only; the 3.0 package and app ignore them. Object Sans files were removed from the repository tree (they remain in git history of commit cf2dedd and earlier).
* Losing the local credentials (the credential manager entry for the username) means the username is lost: there is no password, recovery or transfer, by design, while this is a test system. All test usernames and friendships will be wiped before official sign-in.

## Account email and sign-in (2026-12-01)
* **Real delivery to an inbox is only confirmed once someone opens the mail.** The `RESEND_API_KEY` secret is set, Resend accepted a send from `OctoBot <noreply@mail.equadis.dev>` (so the key and domain work), but a secret added in the dashboard took a few minutes to reach the running Durable Object: until then registration answered "email is not set up". Redeploy after changing any secret. See `ACCOUNTS_PRODUCTION.md`.
* The account service is the **staging** Worker (`octobot-accounts-staging.eqvoice.workers.dev`, a Durable Object, not D1); there is no separate production deployment yet, and a build uses it only when `EQU3_ACCOUNTS_URL` is set.
* An address typed wrongly at registration cannot receive its link: sign in and use "change email" on the account page (it needs the password), or register again with the right address only if the first address is the same.

## Display compatibility: what has not been verified (2026-12-01)
* **The in-game resolution list has not been confirmed.** The hook returns the right monitor when loaded into a 32-bit test process, but nobody has yet logged into the game with this build and read Esc > Video. Treat the ultrawide problem as open until 3440x1440 is seen there.
* **Multiple graphics cards**: only one GPU (an RTX 3080) was available. The code uses the same Windows device list the game uses, so it should behave the same, but it has not run on a two-GPU desk.
* **32:9 and other unusual monitors**: covered by tests that simulate them; no real 32:9 monitor was tried.
* **Fresh installation in the game window**: tested with a simulated game folder, not a clean install played to the login screen.
* **Direct WoW.exe launch** (the option that skips VanillaFixes) cannot load the display fix. EqUpdater says so in the launch log (shown as a problem) and the game then lists whichever monitor Windows numbers first. Start through VanillaFixes for the right list.
* **Linux, Wine, UMU and Proton** are not handled by the display check (it needs the Windows display API).
* **Identical monitor models**: told apart by each monitor's own EDID serial number. A monitor with no serial (or two with the same serial, as some cheap panels report) falls back to Windows' order, which can swap after a reconnect; the choice may then point at the other twin until it is picked again in Settings > Game monitor.
* **A VanillaMultiMonitorFix build EqUpdater does not recognise** is never overwritten; its monitor number is still managed, but its behaviour is the build's own.

## Known beta limitations (beta 1, 2026-12-02)
These are known and accepted for a first beta; they are not release blockers. Report what you see.
* **The real game was never launched by the automated checks.** The 4GB Memory Patch's effect on in-game memory, the real window-close flow after PLAY, the realm shown to friends (needs a known world server) and 3440x1440 in the game's Video list are for testers to confirm (`MANUAL_TEST_CHECKLIST.md`).
* **Linux is untested on a real desktop.** The AppImage builds in CI and passes its headless self-test; the Linux background process and Wine, UMU and Proton launching were not run.
* **Intermittent Linux Qt crash in CI (`QT_CRASH.md`):** a captured backtrace pointed at test teardown, since changed; no segfault since. Earlier crashes had no stack, so it stays watched.
* **Accounts are optional, capped and not the default.** The account service address is empty unless `EQU3_ACCOUNTS_URL` is set; registration is capped at 50 accounts; sign-up email uses Resend's free tier (100 a day). See `ACCOUNTS_MIGRATION_PLAN.md`.
* **Sign-in through the browser from the packaged app** was exercised from source and with the packaged program's saved-session code, not by clicking Sign in in the packaged window.
* **Older beta builds** keep the old visibility behaviour client-side only; the server now hides a connection until it has said what it is, so an old client is safe too (checked live: a client that never sends a status stays offline).
* **Legacy Worker social tests** (`tests/test_v3_social_worker.py`, run only with `EQU3_TEST_WORKER=1`) fail against the current account-mode Worker; they predate account mode and are not part of CI. The account-mode Worker tests (`tests/test_v3_accounts_worker.py`, 48) pass.
* **Backup retention and restore** were tested locally; on the live bucket only the first scheduled backups exist.

## Fixed in release validation (2026-12-02)
* **Invisible on connect.** The service showed every new connection as Online until its first status message (about 70 ms, measured on the live service), and turned a client that never sent a status Online. Now a connection stays hidden (or keeps the state of the connection it replaces) until it says what it is, with no timeout: checked live from a second account, 11 of 11 (`PRESENCE_VISIBILITY_EVIDENCE.md`).
* **Hand-over blink.** Closing the launcher while the game runs no longer shows Offline to friends: the background process connects first and inherits what friends were shown.
* **Configuration isolation.** `EQU3_DATA_DIR` now moves everything (the shared 2.x config, locks, caches and the saved-session key), so an isolated instance can no longer change a real player's configuration. A normal install is unchanged.
* **Background process windows.** It is started with a hidden console and `SW_HIDE` and logs to `<data>/logs/presence.log`. No console process or console window was seen during the packaged hand-over; a command prompt reported by a tester could not be reproduced, so this is a precaution until confirmed.
