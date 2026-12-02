# EqUpdater 3.0.0-beta.1: release readiness (2026-12-02)

**Verdict: ready to publish as a public beta.** Nothing known blocks it. What is not covered is listed below as beta limitations: they
need a real game, a real Linux desktop or real users, and are not worth more automated cycles.

Built from `feat/equpdater-3.0` (PRs #11 to #17 merged). Not merged to `main`; nothing published.

## Final builds
| | Path | Size | SHA-256 |
|---|---|---|---|
| Windows installer | `D:\EqUpdater-release-candidate\final\EqUpdater3-v3.0.0-beta.1-Windows-Installer.exe` | 71,627,774 | `795e8478e87f956edb52c6293403da6b8e48b713264856acb6175e6fab7aa14b` |
| Linux AppImage | `D:\EqUpdater-release-candidate\final\EqUpdater3-v3.0.0-beta.1-Linux-x86_64.AppImage` | 160,041,464 | `51669d5260a1efa45c62f52e2d42b01d4dfccde4f25955b7ab844553f2d505a2` |

The installer was built on the development PC; the AppImage by CI (Ubuntu 22.04, run 46900593963) from the same code. Neither is signed
(Windows Defender may flag the installer, as it does for 2.x).

## What was fixed in the last cycle
| Issue | Fix | Evidence |
|---|---|---|
| Configuration isolation: an instance given `EQU3_DATA_DIR` still used the real 2.x `config.json` (game folder), locks, caches and saved-session key | the override now covers everything; the credential key follows the folder | 9 tests on a canary folder (6 fail without the fix); packaged build: real config, v3 settings, friends file, credential entries and folder listing identical before and after the packaged runs |
| Invisible players briefly shown Online on connect; a client that sent no status became Online | the Worker (and the Python reference server) hide a connection until it says what it is, or it inherits the state of the connection it replaces; no timeout | live, from a second account, every frame recorded: 5 of 11 before, 11 of 11 after (`PRESENCE_VISIBILITY_EVIDENCE.md`); 6 Worker tests (3 fail on the old code) |
| Offline blip (about 0.8 s) when the launcher closes during a game | the background process connects first and inherits what friends were shown; the launcher lets go when it is up | packaged: 57 samples after the window closed, 0 offline; unit test with every frame recorded |
| A command-prompt window reported after closing the launcher | **not reproduced.** The background process now starts with a hidden console, `SW_HIDE` and its own process group, outside the launcher's job where allowed, and writes `<data>\logs\presence.log` | no console process or window seen during the packaged hand-over; tests that a console program started this way and its child show no window |

## Verified, and how
| Area | Evidence |
|---|---|
| Regression | standard suite 1781 passed; 48 account-Worker tests passed (local workerd); CI green on every PR; Linux AppImage headless self-test (all skins and pages, no QML errors) |
| 4GB Memory Patch | on by default in the packaged Tweaks page; 22 unit tests on synthetic executables (flag read back, repeatable, off never strips an upstream flag, other patches kept, damaged files refused, running game never written, reapplied before launch) |
| Install, upgrade, migration, uninstall | packaged installer to an isolated folder: stale files replaced, settings, friends and a stored credential byte-identical, old settings keys dropped and choices kept, uninstall removes only the program folder (14 of 14) |
| Background presence (packaged) | 14 of 14: friend sees the player, a second daemon exits at once, reopening the launcher ends it, the game closing ends it and friends see Offline, no stale lock, no orphan process. Measured: one process, about 38 to 39 MB, about 0.2 % of one core |
| Close launcher after starting game (packaged hand-over) | 12 of 12: the window restores the session and closes itself; the background process takes over; friendship, sign-in and the chosen Do Not Disturb survive; it ends with the game |
| Accounts, live (`accounts.equadis.dev`) | Worker deployed (version `acf7e4c8`; rollback `0ce9cbcb-e6f8-492f-881f-9dafa7b4c297`); mail endpoint, account count, backup before the deploy; scheduled 03:17 UTC backup of 2 December written and parsed; two-account run 23 of 23 (requests, accept, decline, remove, favourites, presence, realm, Away, Do Not Disturb, Invisible, avatars, reconnect); sign-in and token refresh |
| Cleanup | dedicated test accounts removed (3 accounts remain); no test credentials left in Credential Manager; the staging limits are unchanged (50 accounts) |

## Known beta limitations (not blockers; see `KNOWN_ISSUES.md`)
* The real game was never launched by any check: the 4GB flag's effect in game, the real window-close flow after PLAY, the realm shown to friends and
  3440x1440 in the game's Video list are for testers (`MANUAL_TEST_CHECKLIST.md`).
* Linux was only checked headless in CI: no real desktop, and no game through Wine, UMU or Proton.
* The intermittent Linux Qt crash in CI is unresolved (`QT_CRASH.md`): 22 clean runs, not reproduced, CI now keeps a native backtrace if it recurs.
* Accounts are optional and off by default (no built-in address; set `EQU3_ACCOUNTS_URL`), capped at 50, on Resend's free mail tier. See `ACCOUNTS_MIGRATION_PLAN.md`.
* Sign-in by clicking Sign in in the packaged window (browser round trip) was exercised from source, not clicked in the package.
* The command-prompt report is unconfirmed (see above): if it still appears, `presence.log` and the window's title are what is needed.
* `tests/test_v3_social_worker.py` (legacy-mode Worker tests, only with `EQU3_TEST_WORKER=1`) predate account mode and fail; not part of CI.

## Process notes
* Two of my own test drivers wrote into your real 2.x `config.json` (the game folder) before they were isolated. Both times `out_dir` was restored to
  `D:\Octowow` with a backup beside the file (`config.json.pre-restore*.bak`), changing only that value. The packaged app itself is verified untouched.
* A stray folder `D:\d\EqUpdater-release-candidate` (a path mix-up) can be deleted; the real backups are in `D:\EqUpdater-release-candidate\backups`.
* Crash evidence: branch `archive/qt-crash-hunt`.

## Needs you (or a real Linux desktop)
Publishing (your approval), the real-game checks in `MANUAL_TEST_CHECKLIST.md`, and, if you want, reporting the command-prompt window's title.
