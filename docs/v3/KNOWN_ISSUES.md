# Known issues and limits (3.0)

Checked 2026-12-04. "Not verified" means the code is tested with stand-ins but has not been seen working for real. 3.0 is a
pre-release; 2.1.4 is the official version.

## Needs a person before an official release

1. **PLAY against a real game** from this build (`QA_CHECKLIST.md`, item 1).
2. **Closing the packaged launcher while signed in and playing.** Tested with separate processes, a stand-in game and a local server.
3. **N'Zoth and C'Thun realm names** on a live connection. Y'Shaarj has been seen on a real client.
4. **The installer on a clean PC:** window, shortcuts, SmartScreen. It is not code-signed.
5. **Linux:** the AppImage builds and passes its headless self-test in CI. It has not run on a real desktop, and Wine, UMU and Proton launching are untested.
6. **The in-game video list** showing 3440x1440 on a several-monitor PC (`ULTRAWIDE.md`).
7. **Defender exclusion** through a real UAC prompt.
8. **HiDPI at 150-200 % and screen readers.** Also hours-long runs.

## Mods

* **SuperWoW can be blocked by Windows Defender.** On 2026-12-04 Defender quarantined the SuperWoW 2.2 release download as `Trojan:Win32/Suschil!rfn`, so it did not install. Whether that is a false positive has not been established. EqUpdater now says Defender removed the file instead of showing `Errno 22`.
* The other ten listed mods were installed, checked, updated and removed from their real release downloads on 2026-12-04.
* A mod's files are only replaced when they are not in use: close the game before updating.

## Share Discord Status

* **Not verified against a real Discord.** Tested with a stand-in, and with a real local pipe and socket. The picture, Flatpak and Snap Discord, and the packaged builds with Discord running still need a person.
* With the launcher closed, the background process runs until the game closes. The installer asks you to close EqUpdater while it runs: close the game first.
* The activity can drop for a few seconds while the launcher closes or reopens. The elapsed time does not restart.
* If the game starts while EqUpdater is not running at all, nothing is shown until EqUpdater is opened.
* Linux: a sandboxed Discord may not show the activity of a program outside its sandbox.

## Presence

* Realm names come from the world server the game is connected to (OctoWoW's three addresses, plus routes named in `mods/OctoLogin.log`). An unknown address shows "In-game" only. `Config.wtf` is not used.
* The game's connections are read from every running `WoW.exe`, not only the one in the chosen folder. With two clients on two realms, no realm is shown.
* If the background process cannot connect within 8 seconds as the launcher closes, friends can see Offline until it does.

## Accounts

* Accounts are optional. The app signs in at `accounts.equadis.dev`.
* **Capacity:** 1,000 accounts and 1,000 simultaneous connections. Load-tested on a local copy only, never on Cloudflare's network, and not for sign-up or sign-in (password hashing).
* **Email:** at most 95 a day and 2,900 a month (Resend's free plan allows 100 and 3,000). Sign-up mail stops at 75 a day so resends and password resets keep working. A launch day can reach that.
* The service is still the Worker named `octobot-accounts-staging`; there is no separate production copy.
* Server changes in this branch (connection limit, paged backups) take effect only when the Worker is deployed.
* **Backups** are not a single point in time: rows changed while one is being taken may or may not be in it. Restore signs everybody out. A restore of a very large backup has not been timed against Cloudflare's CPU limit.
* Names and friends from the old username-only test service did not carry over.

## Behaviour you will notice

* Memory is higher than 2.x (about 186-217 MB idle against 98 MB). *Settings > Low-memory rendering* is gone.
* The server chip can be dim and "out of date": it reads OctoBot's public data, which is refreshed less often than promised. The footer count and status are OctoBot's, not EqUpdater's.
* Forum requests still identify as `EqUpdater/2.1.4`, the pattern OctoWoW's protection was tuned to.
* A Qt bug leaks memory when an animated WebP is reloaded; EqUpdater avoids reloading.
* An intermittent native Qt crash has been seen in long automated runs (`QT_CRASH.md`). Not seen in use.

## Missing from 2.x

* No base-client download or repair; verifying game files is read-only.
* No skin editor, marketplace or in-app skin import. Video skin backgrounds are not in the package.
* 7z and RAR archives cannot be extracted by "Find your game".
* No native dark title bar, no direct import of old *Octo Updater* settings, no per-item progress for MPQ downloads.

## Open decisions

* **Artwork rights:** the Classic (2004) frame and login art and the race and flag avatars need confirmation before a public release (`SKIN_ASSETS.md`).
* Friz Quadrata and Object Sans are downloaded on request from font.download; that download has not been run against the real site, and their licences are the foundries' own.

## Reporting

See `BETA.md`. Include the support ZIP (the wrench beside Settings > Troubleshooting) and your skin.
