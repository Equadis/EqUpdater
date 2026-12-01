# Ultrawide resolutions missing from the in-game list: investigation (2026-11-30)

**Symptom.** The game's video settings list resolutions only up to 1920x1080 on a PC whose main monitor is 3440x1440.

**Short answer.** Not EqUpdater's Config.wtf writer, not its dxvk.conf template, not the WoW.exe patches (all identical to
2.1.4, which worked), and not a DXVK enumeration bug. The difference is **which monitor's list DXVK hands the game**: the
update from DXVK 3.1.1 to 3.2 changed it, and on a multi-monitor desk the game can end up shown the smaller monitor's list.
EqUpdater now (a) detects that desk and sets one DXVK option that gives the game the main monitor's complete list, (b) never
rewrites `dxvk.conf` or `Config.wtf` over the player's own settings, and (c) puts the facts in the support ZIP.
What could not be shown without the game window is marked **not verified** below.

## What was measured (real, on the affected PC)

The desk: 3440x1440 (main) + 1920x1080 + 1080x1920, RTX 3080. WoW.exe is 32-bit, so the 32-bit `d3d9.dll` files were loaded
by the 32-bit PowerShell and asked for the display modes of every Direct3D 9 adapter (`tools/qa/d3d9_modes.ps1`):

| Direct3D 9 layer | adapter 0 (3440x1440) | adapter 1 (1920x1080) | adapter 2 (1080x1920) |
|---|---|---|---|
| Windows' own (SysWOW64) | 215 modes, 26 resolutions, widest **3440** | 88 modes, widest 1920 | 40 modes, widest 1080 |
| DXVK 3.2 (x32), installed 2026-11-30 23:01 | same as native | **88 modes, widest 1920** | 40 modes, widest 1080 |
| DXVK 3.1.1 (x32), installed before | 215 modes, widest **3440** | **215 modes, widest 3440** | **215 modes, widest 3440** |

* Every DXVK from 2.3.1 to 3.2 (64-bit builds, same query) reports the identical 215-mode / 26-resolution list for adapter 0, so
  no DXVK version removes ultrawide modes from the main monitor.
* DXVK 3.1.1 gave **every** adapter the main monitor's list (all three monitors listed 3440x1440). DXVK 3.2 gives each adapter its
  own monitor's list, like Windows. Whichever adapter the game asks about, 3.1.1 always showed ultrawide; 3.2 shows ultrawide only
  if the game asks about the ultrawide monitor. The previous `d3d9.dll` (7,856,142 bytes, "v3.1.1") was still in EqUpdater's
  replace-stash, and the DXVK logs in the game folder show v3.2 running at 23:02: the list changed with that update.
* With `d3d9.enumerateByDisplays = False` DXVK 3.2 reports **one adapter, 215 modes, 3440x1440, 2560x1440 and 2560x1080
  included**. That is the option EqUpdater now sets on such desks.
* The running game's window is 3440x1440 on the main monitor at 96 DPI: DPI scaling and compatibility layers are not in play
  (`HKCU/HKLM ...\AppCompatFlags\Layers` has no entry for WoW.exe or VanillaFixes.exe).
* Windows exposes 29, 30, 60, 75, 100, 120, 144, 165 and 180 Hz at 3440x1440: 215 modes in all. The list order is the current
  mode first, then ascending; 1920x1080 ends at index 172, 2560x1440 starts at 191, 2560x1080 at 207. A game that stops reading
  its list part-way would show exactly "up to 1920x1080". This is **not verified** (it needs the game's own list code) and is
  not the explanation EqUpdater acts on.

## What EqUpdater did and does not do (against 2.1.4, the last version known to work)

| Suspect | Finding |
|---|---|
| `Config.wtf` overwritten | `write_config_wtf` is byte-for-byte the 2.1.4 function. The current file holds only what the game itself saved (no EqUpdater keys), so EqUpdater did not write it. But the function **did** overwrite the whole file when a game folder was repaired or reconciled (resolution, window mode and refresh reset to defaults): fixed, see below. |
| `dxvk.conf` | The template is identical to 2.1.4 (`d3d9.dpiAware = False`, no resolution option). It was written over the player's own file on every DXVK install and on the version-migration refresh: fixed, see below. |
| `WoW.exe` patches | The patch table (FoV, camera, far clip, frill, nameplates, background sound, language) is identical; none touches resolutions. |
| Failed or incomplete DXVK install | The failed attempts left the previous `d3d9.dll` in place; the installed file is a complete v3.2 (checked: DXVK logs, size, loads). It is **not** the cause of the missing resolutions, and the "Blocked by antivirus" errors are a separate bug (see the mod-errors report): a loaded DLL cannot be replaced. |
| Mods | `ClassicAPI`, `VanillaMultiMonitorFix` and the rest are loaded alike with either DXVK. Which of them (if any) makes the game ask about a non-main monitor was **not verified** without the game window. |
| DPI / compatibility | Not involved (above). |

## Changes

* `core/displays.py`: reads the monitors and each one's modes (read only). `single_adapter_helps` is true only when there are
  several monitors and the main one offers the widest resolution. One monitor, equal monitors, or a wider secondary: nothing
  is changed. 16:9, 21:9 and 32:9 alike; no resolution is named, listed or forced anywhere.
* `core/mods.py` `merge_dxvk_conf` / `_write_dxvk_conf`: the player's `dxvk.conf` is **merged**, never replaced. Their lines and
  values win; options of the template they never set are added; on a desk that needs it, `d3d9.enumerateByDisplays = False`
  is added once, with a comment saying how to remove it, and never if the file already sets that option. An unchanged file is
  not rewritten.
* `core/tweaks.py` `write_config_wtf` / `merge_config_wtf`: an existing `Config.wtf` is kept line for line (resolution, windowed,
  maximised or full screen, refresh rate, UI scale, graphics choices, last character). Only the Tweaks values (far clip,
  camera distance, field of view, nameplate range, sound) are set. A fresh install still gets the complete default file.
* `diagnostics.py`: the support ZIP gains `display-modes.json` (monitors and their modes, which Direct3D 9 layer is in the game
  folder, the display lines of `Config.wtf` and `dxvk.conf`, the mod list). Only those lines are read.
* `tools/qa/d3d9_modes.ps1` repeats the measurement above on any PC.

## Validation

Automated (`tests/test_v3_ultrawide.py`, 18 tests): the single-adapter rule for 16:9, 21:9 and 32:9 alone and combined; the
`dxvk.conf` merge (values kept, nothing duplicated, idempotent, the player's own adapter choice respected); `Config.wtf` kept for
1920x1080, 2560x1080, 3440x1440, 5120x1440 and 2560x1440 in maximised, windowed and full-screen modes; a fresh install; the
report with and without DXVK and ClassicAPI; and, with `EQU3_TEST_REAL_DISPLAY=1`, a real 32-bit Direct3D 9 query.

**Not verified** (needs the game window on hardware): the in-game video-settings list itself after the change, with and without
DXVK, with and without ClassicAPI, on a 21:9 and a 32:9 monitor and on a fresh installation. To check: install or update DXVK
from EqUpdater (this writes the option), start the game, open Video: 3440x1440 should be listed. To undo: delete the
`d3d9.enumerateByDisplays` line from `dxvk.conf`. Without EqUpdater: add `d3d9.enumerateByDisplays = False` to `dxvk.conf`.

## Preventing a repeat

A DXVK update can change what the game is offered without any EqUpdater setting changing. `display-modes.json` now records the
monitors, the d3d9 layer and the relevant options in every support ZIP, and the 32-bit measurement script compares layers in
a minute. Any future DXVK update that changes per-monitor lists is caught by the same script.
