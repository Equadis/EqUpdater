# Manual test checklist: what only a real game or a person can confirm

Everything else is covered by the automated tests, CI, the packaged-build checks and the live account tests (see `RELEASE_READINESS.md`).
Use your normal install. Nothing here needs a second computer. Mark each line, note the date and build.

## First, one repair
- [ ] Open EqUpdater, Settings, Game folder: it must read `D:\Octowow`. My isolated test runs wrote a test folder into the shared 2.x `config.json` (`out_dir`) and the repair needs your OK. If it is wrong, Change it back here.

## 4GB Memory Patch
- [ ] Tweaks shows **4GB Memory Patch**, ticked on a fresh profile.
- [ ] Game Diagnostics, Scan: the line reads Applied, or Already enabled by upstream (never Failed or Unsupported on a normal client).
- [ ] Untick it, Apply, Scan: reads Not applied, or Already enabled by upstream if the game ships with the flag. Tick it, Apply: Applied.
- [ ] After an in-game update or Verify game files, press PLAY: the log says the patch was reapplied (or nothing needed doing) and the game starts.
- [ ] Optional: in a busy area (a city at peak time) the client no longer runs out of memory at about 2 GB. Task Manager shows a 32-bit process above 2 GB.

## Close launcher after starting game (Settings, General)
- [ ] Off by default; the old "Minimize on game launch" still works on its own.
- [ ] On, signed in, PLAY: the window closes once the game window is up (not before). No second EqUpdater window appears.
- [ ] A friend sees you Online at the login screen and In-game with the realm once you are on a character (the realm needs a known world server).
- [ ] Task Manager: one small `EqUpdater3.exe` (about 30 to 40 MB, idle CPU) while the game runs; it disappears a few seconds after the game closes; your friend sees you Offline.
- [ ] Reopen EqUpdater while the game runs: one window, the background process goes away, friends still see you In-game.
- [ ] Choose Invisible before PLAY: friends see Offline throughout, in-game and after closing the window. Away and Do Not Disturb keep their colour.
- [ ] Sign out, then PLAY with the setting on: the window closes and nothing runs in the background.
- [ ] Break the launch on purpose (rename VanillaFixes.exe): the window stays open and shows the error.
- [ ] Kill the game from Task Manager: the background process ends, you show Offline.
- [ ] Hardcore note: closing EqUpdater or the background process must never end WoW. Confirm once with a throwaway character.

## Multi-monitor / ultrawide
- [ ] 3440x1440 appears in the game's own Video list; picking it fills the screen.
- [ ] Unplug or reorder a monitor, start the game: the list still offers the right monitor's resolutions.

## Accounts (production address not switched on yet)
- [ ] Set `EQU3_ACCOUNTS_URL=https://accounts.equadis.dev`, sign in with a verified account, add a friend, favourite them, change your picture (preset and upload), set a status.
- [ ] Restart EqUpdater and your PC: still signed in. Sign out, sign in again.
- [ ] Register with a new address: the email arrives in the inbox (not spam) within a minute; the link verifies; sign-in works in EqUpdater and on the OctoBot site.

## Installer and upgrade (your real machine)
- [ ] Install over the previous 3.0 beta: settings, skin, friends list, tweaks and the game folder are unchanged; the Apps & features entry shows the new version.
- [ ] Uninstall: settings and the game are kept.

## Linux (Wine, Proton, UMU)
- [ ] The AppImage starts, finds the game, PLAY starts through your runner.
- [ ] The 4GB patch reads Applied (the flag is in the file, so it applies under any runner).
- [ ] Close-after-play: the window closes, friends stay online, the background process ends with the game (`pgrep -a EqUpdater`).
