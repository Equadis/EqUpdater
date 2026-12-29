<p align="center">
  <img src="icon.png" alt="EqUpdater" width="96">
</p>

<h1 align="center">EqUpdater <sub>v3.0</sub></h1>

<p align="center">
  EqUpdater is a launcher for OctoWoW that keeps launching, updates and setup simple.
</p>

<p align="center">
  <img src="docs/preview.png" alt="EqUpdater v3.0 in the Bubbles skin" width="800">
</p>

---

## Download

### Windows

**[Download the installer (.exe)](https://github.com/Equadis/EqUpdater/releases/latest/download/EqUpdater-Windows-Installer.exe)**

### Linux

**[Download the AppImage](https://github.com/Equadis/EqUpdater/releases/latest/download/EqUpdater-Linux-x86_64.AppImage)**

The same two files are also at the top of this repository, so **Code > Download ZIP** includes them.

Older versions are on the [releases page](https://github.com/Equadis/EqUpdater/releases).

---

## Install

**Windows:** run the installer. No administrator rights needed.

**Linux:** make the AppImage executable and run it:

```sh
chmod +x EqUpdater-Linux-x86_64.AppImage
./EqUpdater-Linux-x86_64.AppImage
```

The game itself needs Wine, Proton or UMU on Linux.

On first launch, choose your game folder, or let EqUpdater find it.

**To update:** download the newest file and run it. Your settings are kept.

### Windows Defender warning

Windows Defender may wrongly flag the installer (for example as `Trojan:Win32/Wacatac.B!ml`). This is a known false positive for new, unsigned apps.

To get past it: **Windows Security → Virus & threat protection → Protection history**, open the entry and choose **Actions → Allow on device**, then download again. If Windows says "Windows protected your PC", choose **More info → Run anyway**.

---

## New with v3.0

- **Built from the ground up** with PySide6 / Qt / QML.
- **Much faster:** opens quicker and feels smoother.
- **Lower CPU use:** much lighter on your computer.
- **New tweaks:** including the 4GB Patch.
- **Auto Loot fix:** takes priority over addons.
- **Auto Dismount:** casting a spell or attacking while mounted gets you off your mount first. Also takes priority over addons.
- **Messages between friends:** chat inside the launcher.
- **After the game starts:** choose whether the launcher stays open, minimises or closes.
- **Better antivirus exclusion:** Defender exclusions are set up and checked properly.
- **Add your own:** a **+** adds a custom mod, addon or MPQ texture pack from a link.
- And more.

---

## Features

**Customisation**
- 6 skins, 4 fonts: Pick the launcher look you want.
- Custom skins: Make your own skins if you want.

**Display**
- Ultrawide support: Built-in widescreen support.
- Monitor selection: Choose the display the game should use.

**Built-in tools**
- Troubleshooter: Tools for common launcher and game problems.
- Find game: Locate your game folder from Settings.
- One-click uninstall: The red bin in Settings. Your settings and game files are kept.
- Live OctoBot metrics: Shows player count and server status in the launcher.

**Discord status (optional)**
- Share Discord Status: shows "Playing OctoWoW", the realm and your time played on your Discord profile.
- It is on for new installs; an existing install keeps its setting. Change it under **Settings > General > Share Discord Status**. The Discord desktop app must be running, with activity sharing enabled in Discord.
- A line under the switch says why it is or is not showing, and the support ZIP includes a Discord report to help with problems.
- No account or sign-in needed. [What is shared](docs/v3/DISCORD.md)

**Social (optional)**
- Friends list: See who is in game (with the realm), in the launcher, away, busy or offline, and for how long.
- Messages: Click a friend to chat. Times are your local time, 12 or 24-hour. A friend who is offline gets them later.
- Notifications: Unread counts and a soft sound. Mute any friend, or use Do Not Disturb.
- Privacy options: Choose your status, including staying private.
- Optional account: Not needed to use the launcher.
- Messages are not end-to-end encrypted: do not send passwords or anything private.

**Launching**
- Version launch selector: Start the exact game version you want from the launcher.
- No file fiddling: No more starting different versions from Explorer.

**Updates and control**
- Game client updates: notices new or changed official files and installs them from a ZIP or folder you already have. It downloads no game files.
- Opt-in updates: Nothing updates unless you say so.
- Addon and mod update detection: See when an update is available.
- Mod syncing and compatibility fixes: Helps keep your mods working.

---

## Carried over from earlier versions

- Settings carry over: Your game folder, tweaks, mods and addons are brought across from EqUpdater 2.x, so you do not start again. The old settings are copied, never moved.
- WoW: Forever: from 3.1.0, a switch under the title moves between the 1.12 client and Forever. Install and update Forever with OctoLauncher; EqUpdater starts it (Windows only for now) and manages addons from Git links.
- Your setup is kept: EqUpdater works with the game you already have. If you used OctoLauncher, point EqUpdater at the same game folder and your mods and addons show up.
- Nothing is replaced without asking: EqUpdater only updates what it manages and keeps backups of what it changes.
- Languages: English, Deutsch, Русский, 中文 (简体), Español and Português (BR).

---

## Screenshots

<p align="center">
  <img src="docs/tweaks-v3.png" alt="The Tweaks page" width="700">
</p>

<p align="center">
  <img src="docs/skins-collage.png" alt="The other five skins: Battle.net, Classic (2004), Minimal Dark, Minimal Light and Turtle WoW" width="800">
</p>

---

## Troubleshooting / Help

- Open the **Troubleshooter** (the spanner at the top right) to check the game, the launcher and your connection, and to export a support ZIP.
- Ask in the [OctoWoW Discord](https://discord.gg/QtdNpKnU72).
- Report a bug: [open an issue](https://github.com/Equadis/EqUpdater/issues).
- [Known issues](docs/v3/KNOWN_ISSUES.md) · [What changed in v3.0](docs/v3/CHANGELOG-3.0.md)

### Linux

**EqUpdater does not start**

- `undefined symbol` messages, or it stops at once: use 3.0.5 or later. Older AppImages carried their own GLib and C++ libraries, which clash with newer distributions.
- `Permission denied`: `chmod +x EqUpdater-Linux-x86_64.AppImage`.
- A message about FUSE: start it with `--appimage-extract-and-run`.
- An empty window, or a graphics driver error: start it with `EQU3_RENDERER=software` in front. This changes only EqUpdater's window, not the game.
- Anything else: start it from a terminal and include what it prints in your report.

**The game does not start**

- PLAY uses `wine` if it is installed, otherwise `umu-run`. To use something else, open **Settings > Game launcher**. For Proton through UMU, set *Launch command* to `umu-run {exe}` and add `PROTONPATH=GE-Proton` under *Environment variables*.
- Up to 3.0.5, Wine and Proton were also given EqUpdater's own library and Qt folders, and so were browsers and file managers opened from it. Fixed in 3.1.0. On 3.0.5, *Launch command* `env -u LD_LIBRARY_PATH -u QT_PLUGIN_PATH -u QML2_IMPORT_PATH wine {exe}` does the same for the game.
- Up to 3.0.5, EqUpdater did not find `WoW.exe`, `Data` or `dlls.txt` spelled with other capitals. Fixed in 3.1.0. Before that, rename them to exactly those names.

**Reporting a Linux problem:** press PLAY once, then export the support ZIP from the Troubleshooter. From 3.1.0 its `linux.json` lists the likely causes first, with your distribution, the libraries in use, the runner and the game folder's filesystem. Your user name, folder paths and passwords are removed.

---

## For developers

```sh
python -m pip install pillow certifi pyside6 pyinstaller psutil
python tools/check.py                 # test suite
python tools/build_v3.py --setup      # Windows: build and installer
python tools/build_appimage_v3.py     # Linux: AppImage
```

Releases are built by the **release** workflow on GitHub Actions. Skins are documented in [docs/v3/SKINNING.md](docs/v3/SKINNING.md).

---

## Credits

EqUpdater is a derivative work of **Octo Updater**.

> **Octo Updater** — Copyright (c) 2026 **rebasedkon**
> https://github.com/rebasedkon/octo-updater
>
> Support the author:
> [Ko-fi](https://ko-fi.com/rebased) ·
> [Buy Me a Coffee](https://buymeacoffee.com/rebased)
>
> Contact: inskon@proton.me ·
> [Discord (rebazed)](https://discord.com/users/287467238573867018)

Much of what EqUpdater does, including the client sync, the MPQ engine and the addon installer, is the original author's work. Full attribution is in [NOTICE](NOTICE); licence terms are in [LICENSE](LICENSE).

Bundled fonts keep their own licences; see [fonts/README.txt](fonts/README.txt). Octo Raid Visuals is made by [Rook](https://octowow.st/git/Rook/RaidVisuals-OctoWoW).
