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

## What EqUpdater does now (before every launch, automatically)

`core/display_compat.py`, called from the launch pipeline right before the game starts, for every player and every launch (no
reinstall needed):

* **Single monitor:** nothing is read into a decision, nothing is written.
* **Several monitors, main one numbered first, or equal:** nothing.
* **Several monitors, VanillaMultiMonitorFix installed and loaded** (file present and listed in `dlls.txt`):
  * its setting is missing, empty, not a number, out of range or names a display that is not attached: it is set to the main
    display's number and the log says so (the only thing EqUpdater writes);
  * a valid setting is **never** changed. If it names a smaller monitor than the main one the log says so (that can be the
    player's choice: they may play on that monitor).
* **Several monitors, main one not numbered first, mod absent or not loaded:** the log says the game lists the first monitor's
  resolutions and that the mod would give the main display's list. Nothing is installed without being asked.
* Several graphics cards use the same device numbering. The file is written only when its content would change, so repeated
  launches do nothing and never add a second line.

Also kept from this work, because it was a real data-loss risk found on the way: `dxvk.conf` is merged (never replaced by the
template) and an existing `Config.wtf` is kept line for line when a game folder is repaired (resolution, window mode, refresh
rate, UI scale and the rest stay). The support ZIP gains `display-modes.json` (devices in Windows' numbering, the analysis above,
the mod's setting, the d3d9 layer, the display lines of `Config.wtf`).

## Still to verify in the game window (not done)

* After the next launch: the Video settings list shows 3440x1440 (and 2560x1440 / 2560x1080). Expected from the evidence above,
  **not yet seen**.
* On a 32:9 monitor, with and without DXVK, with and without ClassicAPI, and on a fresh installation. The logic is covered by
  tests for 16:9, 21:9 and 32:9 desks; the game itself was not run on those.
* The one question the evidence leaves open: why the list was short at the time of the report. A stale index is the likely
  mechanism, but the file's earlier value is gone, so it is not proven.

## Tools

* `tools/qa/vmm_probe.ps1` (32-bit PowerShell): what the game's first display question returns, with the mod loaded.
* `tools/qa/d3d9_modes.ps1` (32-bit PowerShell): what Direct3D 9 reports per adapter, for comparing DXVK builds.
