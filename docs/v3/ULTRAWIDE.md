# Ultrawide resolutions missing from the in-game list: investigation (2026-12-01)

**Symptom.** The game's video settings list resolutions only up to 1920x1080 on a PC whose main monitor is 3440x1440.

**Status: not resolved until the in-game list has been seen.** What is established, what was disproved, and what remains to be
checked in the game window are separated below.

## How the game builds the list (this decides where the fix has to be)

The WoW 1.12 client asks Windows for display device number 0 (`EnumDisplayDevices(NULL, 0)`) and lists **that one monitor's**
modes (`EnumDisplaySettings`). It does not ask Direct3D 9 (DXVK) for this list. With several monitors device 0 is whichever
Windows numbers first, not the main one. VanillaMultiMonitorFix (the mod on the Mods page) hooks that one call and answers with
the monitor whose number is in `VMMFix_preferred_monitor.txt` (source: the mod's README; confirmed by loading the real DLL into a
32-bit process with `tools/qa/vmm_probe.ps1`: without it device 0 is `\\.\DISPLAY2`, the 1920x1080; with the file set to `1`
device 0 is `\\.\DISPLAY3`, the 3440x1440).

On the affected PC (`\\.\DISPLAY2` 1920x1080, `\\.\DISPLAY3` 3440x1440 main, `\\.\DISPLAY4` 1080x1920, `\\.\DISPLAY5` not attached):

| What the game asks | Monitor it gets | Widest resolution listed |
|---|---|---|
| no mod, or the setting names device 0 | DISPLAY2 | **1920x1080** (the symptom: nothing above it) |
| the mod with `VMMFix_preferred_monitor.txt` = 1 | DISPLAY3 | **3440x1440** (also 2560x1440, 2560x1080) |

So "up to 1920x1080" is exactly what the game shows when it queries device 0 without the mod answering for the main display.
The setting is a bare index. Windows renumbers displays when a monitor is plugged in or a driver updates, so an index that was
right goes stale. The file on this PC currently reads `1` and the mod rewrites it at each game start (its modification time
changes with every launch), so the mod was loaded in the latest session.

## What was disproved (so it is not "fixed" twice)

* **DXVK does not decide the list.** An earlier version of this investigation measured Direct3D 9's per-monitor lists: DXVK 3.2
  gives each adapter its own monitor's list (like Windows), DXVK 3.1.1 gave every adapter the main monitor's. That is real, but it
  is not the list the game shows, so a DXVK option (`d3d9.enumerateByDisplays = False`) was tried and **withdrawn**: it was not
  added to any file. Every DXVK from 2.3.1 to 3.2 reports identical per-adapter modes for the main monitor.
* EqUpdater did not change in this respect: the Config.wtf writer, the dxvk.conf template and the WoW.exe patches are identical
  to 2.1.4. The failed DXVK installs are a separate bug (a loaded DLL cannot be replaced; see the mod-error report).
* DPI scaling and compatibility layers are not involved (the running window is 3440x1440 at 96 DPI; there is no AppCompat entry).
* VanillaMultiMonitorFix is **not redundant** with DXVK: they work at different layers (Windows' display list versus Direct3D 9).
  Nothing EqUpdater can write into a DXVK configuration replaces the mod. The only way to stop needing it would be for the game
  to ask for the main display, which only a hook can change.

## What EqUpdater does now (before every launch, automatically, for every player)

`core/display_compat.py`, called from the launch pipeline once the launch method is known. The player installs nothing, edits no
file and runs no detection tool.

* **A persistent identity for the monitor.** The number in `VMMFix_preferred_monitor.txt` is how Windows counts displays today;
  it changes when a monitor is plugged in, a dock reconnects or a driver updates, and a number that is still *valid* then names a
  different monitor. EqUpdater keeps the monitor's own hardware id (the PnP id, e.g. `GSM5B7A`; `#2` for a second monitor of the
  same model), finds it in the current numbering before every launch and rewrites the file when the numbering moved (tested:
  the old index stays in range but points at the wrong monitor, and is corrected).
* **The main display by default.** No choice is stored unless the player makes one in **Settings > Game monitor** (Main display
  (automatic), any connected monitor, or Off). An existing hand-set number that names a secondary monitor is kept once, as that
  choice, and then followed through renumbering. A disconnected choice falls back to the main display for that launch, is not
  forgotten, and is used again when the monitor returns.
* **The hook is an internal component, not a mod.** VanillaMultiMonitorFix 0.2 (Mates1500, MIT; the unmodified release DLL and its
  licence are bundled in `equpdater/data/displaycompat`, and in `NOTICE`) is copied into the game folder and registered in
  `dlls.txt` only when it is needed: several monitors and the chosen one is not the one Windows numbers first. It no longer
  appears on the Mods page. An installation the player already made is recognised (same file, no second `dlls.txt` entry); a
  build that is not a known upstream release is never overwritten (its setting is still managed); an older upstream build is
  replaced by the bundled one. Writing happens only when content would change, so repeated launches do nothing.
* **Launch methods.** The hook is loaded by VanillaFixes (it reads `dlls.txt`), so it works for every launch that goes through
  VanillaFixes, which is the default and what every normal PLAY does. A launch that starts `WoW.exe` directly (the option to
  skip the loader) cannot load it: the log says so. Linux/Wine runners are not handled (the code is Windows only).
* **Single monitor:** nothing is read into a decision and nothing is written. **Several graphics cards:** `EnumDisplayDevices`
  numbers every card's outputs in one list, so the same rule applies (not run on two physical cards here).
* **DXVK is unaffected.** Nothing in `dxvk.conf` or `d3d9.dll` is changed by this.

Also kept: `dxvk.conf` is merged (never replaced) and an existing `Config.wtf` is kept line for line when a game folder is repaired.
The support ZIP has `display-modes.json` (devices in Windows' numbering, the analysis, the mod's setting, the d3d9 layer).

## Still to verify in the game window (not done)

* After the next launch through the new build: the Video settings list shows 3440x1440 (and 2560x1440 / 2560x1080). Expected from the evidence above,
  **not yet seen**.
* On a 32:9 monitor, with and without DXVK, with and without ClassicAPI, and on a fresh installation. The logic is covered by
  tests for 16:9, 21:9 and 32:9 desks; the game itself was not run on those.
* The one question the evidence leaves open: why the list was short at the time of the report. A stale index is the likely
  mechanism, but the file's earlier value is gone, so it is not proven.

## Tools

* `tools/qa/vmm_probe.ps1` (32-bit PowerShell): what the game's first display question returns, with the mod loaded.
* `tools/qa/d3d9_modes.ps1` (32-bit PowerShell): what Direct3D 9 reports per adapter, for comparing DXVK builds.
