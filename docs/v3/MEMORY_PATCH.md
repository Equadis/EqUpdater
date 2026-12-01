# 4GB Memory Patch (Large Address Aware)

**Finding:** EqUpdater already set `IMAGE_FILE_LARGE_ADDRESS_AWARE` (0x0020 at the COFF Characteristics, file offset 0x126 in WoW.exe) on every `patch_exe`, as the official launcher does. It had no setting and no status. The cached clean `base-WoW.exe` on the development machine already carries the flag, so upstream's file may ship with it; EqUpdater now tells the two cases apart instead of assuming.

**Now:** Tweaks, **4GB Memory Patch** (default on). Code: `core/laa.py`, `tweaks.build_tweaks`, `tweaks.enforce_memory_patch`.

* Validates a 32-bit PE image (MZ, PE signature, i386, PE32) before touching it; a damaged base or game file is refused and left as it is.
* The patch is built from the clean base each time, so repeats are identical and **off** never strips a flag the game shipped with.
* After the write the header is read back; "applied" is reported only from the real header.
* Before every launch the header is checked and reapplied if an update or repair replaced the file. A running game is never written (Windows file lock; process list on Linux).
* WoW.exe is outside the file check (`protected` in Game Diagnostics' scan), so a patched header cannot cause a download or repair loop.
* Game Diagnostics shows: Applied, Not applied, Already enabled by upstream, Unsupported, Failed.

**Wine, Proton, UMU:** the flag is read from the file by the loader, so the same bytes apply. Not verified on a Linux machine here.
**Not verified:** how the official launcher itself implements it (not inspected; its behaviour is only inferred from `build_tweaks` mirroring it) and the effect on an in-game memory ceiling (not measured, to avoid launching the game).
