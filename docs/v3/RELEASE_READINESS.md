# EqUpdater 3.0 beta.1: release readiness (2026-12-02)

Built from `feat/equpdater-3.0` at `aa32489` (PRs #11 to #15 merged). Nothing is merged to `main`, nothing is published.

**Verdict: ready for a pre-release to testers, not for a general release.** Nothing blocks a pre-release that I know of. Four things need a person
(listed at the end); two known issues should be decided first.

## Artifacts
| | Path | Size | SHA-256 |
|---|---|---|---|
| Windows installer | `D:\EqUpdater-release-candidate\EqUpdater3-v3.0.0-beta.1-Windows-Installer.exe` | 71,621,617 | `e48696c31baf1c9f36d9823b376cb798a1d23a6b218d503b56cb687e62f10acc` |
| Linux AppImage | `D:\EqUpdater-release-candidate\linux\dist\EqUpdater3-v3.0.0-beta.1-Linux-x86_64.AppImage` | 160,037,368 | `af7b79d906141b6d76add5c96c3bafeef167be422b2a30249aeee3cca7d6ebbe` |

The installer was built on this PC from `aa32489`. The AppImage was built by CI (Ubuntu 22.04, run 46883780202) from the same code plus one
temporary workflow file. Neither is signed (Windows Defender may flag the installer, as for 2.x).

## Verified, and how
| Area | Evidence | Where |
|---|---|---|
| Full test suite | 1749 passed locally (before the last additions); CI `tests` green on `aa32489` (Windows and Linux); 22 further Linux full-suite runs 1755 to 1757 tests, all passed | local, CI |
| 4GB Memory Patch | default on (packaged app's Tweaks page shows "4GB Memory Patch: On" on a fresh data folder); 22 unit tests on synthetic executables: flag read-back, repeat patching, off never strips an upstream flag, other patches kept, damaged files refused, running game never written, reapplied before launch after an update or repair, Diagnostics states | local, CI, packaged |
| Windows packaging | PyInstaller build, headless self-test passed (all skins, all pages, no QML errors); installer installs silently to an isolated folder | packaged |
| Install, upgrade, migration, uninstall | upgrade over an older install: stale files gone, settings, friends and a stored credential byte-identical; old settings keys dropped and the player's choices kept over two starts; uninstall removes only the program folder (14 of 14) | packaged |
| Background presence | packaged `EqUpdater3.exe --presence-daemon` against a local social server and a simulated game: friend sees the player; a second daemon exits at once; reopening the launcher ends it; the game closing ends it and friends see Offline; no stale lock, no orphan process (14 of 14). Measured: 1 process, about 39 to 40 MB, about 0.25 % of one core | packaged |
| Close launcher after starting game, hand-over | packaged window restores the session, then closes by itself; the background process takes over within about 1 s; the chosen Do Not Disturb status, friendship and sign-in are kept; one background process; it ends with the game (12 of 12). Unit tests cover "wait until the game itself runs", failed launcher, delayed start, VanillaFixes hand-over | packaged, local |
| Accounts, live (`accounts.equadis.dev`) | admin mail endpoint; scheduled R2 backup of 2 December written by the cron at 03:17:19 UTC and parsed (4 accounts, valid); two-account run 23 of 23 (requests, accept, decline, remove, favourites, presence, realm, Away, Do Not Disturb, Invisible, avatars, reconnect); one-account run 14 of 14 (sign-in, token refresh, sign-out revoke) | live |
| Linux AppImage | built (160 MB); headless self-test loads every skin and page with no QML errors | CI |

## Not verified
* **The real game.** Nothing here launched WoW. The 4GB flag's effect on in-game memory, the real window-close flow after PLAY, the realm shown to
  friends (needs a known world server) and 3440x1440 in the game's own Video list are untested.
* **Linux on a real desktop**, and the game through Wine, UMU or Proton. The AppImage was only self-tested headless. The Linux background
  process was not run (the Windows one was).
* **Packaged sign-in through the browser** (the PKCE loopback flow) against the live service: the same code was exercised from source, not by clicking
  Sign in in the packaged app.
* **The 30-day backup clean-up** on the live bucket (only two files exist); restore was tested only on a local Worker.
* **The intermittent Linux Qt crash is unresolved** (`QT_CRASH.md`): 22 clean runs, not reproduced, no root cause. CI now keeps a native backtrace if it recurs.

## Known issues to decide on before a wider release
1. **A brief "Online" on connect for Invisible players (from reading the code, not measured).** The social Worker starts every new connection as Online and
   the client sends its real status a moment later, so friends could see "Online" for the round trip. The local test server does not show it. Suggested fix:
   a new connection counts as offline until its first status message arrives. Needs a Worker change, so it was left alone.
2. **Hand-over blip:** when the window closes, friends see Offline for about 0.8 s, then the player again (about 0.2 s as plain Online first).
3. Registration is capped at 50 accounts and the default account address is still empty (see `ACCOUNTS_MIGRATION_PLAN.md`).

## Process notes
* The packaged app reads and writes the **2.x `config.json` in your real app-data folder** even when `EQU3_DATA_DIR` points elsewhere (the game folder is a
  shared record). My isolated packaged runs changed `out_dir` in it to a test folder that no longer exists. I could not restore it: that edit was blocked.
  The game folder it should hold is `D:\Octowow` (also recorded in `v3\settings.json` and the October backup). The repair is waiting for your approval; until then 2.x and any
  3.0 start without a data folder of its own would show the wrong game folder.
* The Qt crash evidence is on the branch `archive/qt-crash-hunt` (logs of all 22 runs and the final workflow).

## Needs you or a real Linux desktop
See `MANUAL_TEST_CHECKLIST.md`: the 4GB patch and close-after-play with the real game, ultrawide resolution, a real sign-in and registration email,
installing over your current beta, and the Linux AppImage with Wine, UMU or Proton.
