<p align="center">
  <img src="icon.png" alt="" width="96">
</p>

<h1 align="center">EqUpdater <sub>v3.1</sub></h1>

<p align="center">
  A launcher for OctoWoW. It starts the game, keeps your addons and mods up to date,<br>
  and brings your setup with you to another computer.
</p>

<p align="center">
  <a href="https://github.com/Equadis/EqUpdater/releases/latest/download/EqUpdater-Windows-Installer.exe"><b>Download for Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/Equadis/EqUpdater/releases/latest/download/EqUpdater-Linux-x86_64.AppImage"><b>Download for Linux</b></a>
</p>

<p align="center">
  <img src="docs/preview.png" alt="EqUpdater 3.1: news and patch notes, the friends list, and PLAY with the 1.12 and Forever switch under it" width="850">
</p>

**In this file:** [Cloud sync](#cloud-sync) · [Two game clients](#two-game-clients-112-and-forever) · [Addons and mods](#addons-mods-and-texture-packs) · [Updates](#updates) · [Tweaks](#tweaks) · [Voice chat](#voice-chat) · [Friends](#friends-and-messages) · [Look](#skins-fonts-and-languages) · [Install](#install) · [Help](#help)

---

## Cloud sync

Set up one computer, then get the same setup on the next one. Cloud sync keeps a copy of your setup in your OctoBot account.

1. On the first computer, sign in (or create an account and confirm your email address), open **Settings > Cloud sync**, turn it on and press **Upload to cloud**.
2. On the other computer, press **Download to this PC**. A preview lists every item before anything changes.
3. Untick what you do not want, then press **Download**.

<p align="center">
  <img src="docs/cloud-sync.png" alt="The preview of a download: addons, mods and an MPQ from the cloud copy, each with a tick box and its source" width="700">
</p>

| Saved | Never uploaded |
|---|---|
| Which addons, mods and MPQ texture packs you use, and where they come from | Game files, folders and paths |
| Your tweaks, except Field of View, which depends on the monitor | Passwords, sign-ins and your account name |
| Skin, font and other preferences | Macros, and what your other addons save (`WTF`) |

- **Game settings:** key bindings, chat settings and CAW DPS Meter's settings of one character. Pick it under **Game settings of**: upload reads it, download writes into it.
- **Off until you turn it on.** EqUpdater sends or reads the copy only when you press a button.
- **Nothing is removed or replaced** by a download. It adds what is missing and changes what you ticked. Ticked game settings replace the ones on that computer. Your settings are backed up first.
- **Addons from outside EqUpdater's list** start unticked and show their source.
- **Delete from cloud** removes the copy at once. The service's own backups keep it for up to 30 days.
- Cloud sync covers the 1.12 client only. [Details](docs/v3/CLOUD_SYNC.md)

<p align="center">
  <img src="docs/cloud-sync-settings.png" alt="Settings, with Upload to cloud, Download to this PC and Delete from cloud" width="600">
</p>

---

## Two game clients: 1.12 and Forever

OctoWoW has two clients, and EqUpdater looks after both. The **1.12 | Forever** switch under PLAY restarts EqUpdater for the other one. Each client keeps its own game folder, addons and tweaks. Your account, friends, skin and preferences are shared.

| | 1.12 | WoW: Forever |
|---|---|---|
| PLAY | Windows, and Linux through Wine, UMU or Proton | Windows only for now |
| Addons | OctoWoW's list, and any Git repository | 22 listed addons, and any Git repository |
| Tweaks | yes | yes, a set of its own |
| Mods and MPQ texture packs | yes | no: they are made for the 1.12 client |
| Cloud sync | yes | no |
| Installing and updating the game | from a folder or ZIP you have | with OctoLauncher |
| News, friends, messages | yes | yes |

The Forever list includes Questie, Deadly Boss Mods, BigWigs, RestedXP Guides and Bartender4, installed from each addon's own GitHub releases. Addons made for 1.12 do not work in Forever.

<table>
  <tr>
    <td><img src="docs/forever-addons.png" alt="The Addons page of WoW: Forever"></td>
    <td><img src="docs/forever-tweaks.png" alt="The Tweaks page of WoW: Forever, with frame rate limits and ground clutter"></td>
  </tr>
</table>

---

## Addons, mods and texture packs

Install, update and remove them with one click. A star marks the ones EqUpdater recommends, and **Settings > Quick install** adds all of those at once.

- **Add your own:** type `owner/name`, such as `shagu/pfUI`, and EqUpdater finds it on GitHub, GitLab, Gitea, Codeberg or OctoWoW Git (mods: GitHub, Codeberg and OctoWoW Git). Full addresses work too.
- **EqLogin** (new): saves your accounts on the game's login screen and switches between them. Passwords are encrypted for your computer only.
- **The usual 1.12 mods:** VanillaFixes, SuperWoW, Nampower, DXVK, UnitXP_SP3, ClassicAPI and more.
- **MPQ texture packs:** Octo Raid Visuals, or any pack from a link.
- **Yours stay yours:** EqUpdater updates only what it manages, does not overwrite files you changed without asking, and keeps a backup when it replaces them.

<table>
  <tr>
    <td><img src="docs/addons.png" alt="The Addons page, with two updates waiting"></td>
    <td><img src="docs/mods.png" alt="The Mods page"></td>
  </tr>
</table>

---

## Updates

- **Addons and mods:** the blue button beside PLAY shows how many updates are waiting. One click installs them all. Nothing updates by itself.
- **The game (1.12):** when it is out of date, PLAY becomes **UPDATE**. Take the new files from OctoLauncher's copy of the game, or choose a newer folder or ZIP. Every file is checked first, and you can still play without updating. EqUpdater downloads no game files.
- **EqUpdater:** it tells you when a new version is out.

<p align="center">
  <img src="docs/game-update.png" alt="The Game client update window, listing the files that are out of date" width="700">
</p>

---

## Tweaks

**1.12**

- **Auto Loot** and **Auto Dismount.** Both win over addons that do the same. Casting or attacking gets you off your mount.
- **4GB Memory Patch**, for fewer crashes when memory runs out.
- **Field of view, camera distance, nameplate range, world distance, ground clutter and sound channels.**
- **Custom load screen art** that changes with the season. On a wide monitor, the game's own loading screens get coloured sides instead of black ones.

**Forever:** frame rate limits, ground clutter, glow, death effect, camera distance and background sound.

<p align="center">
  <img src="docs/tweaks-v3.png" alt="The Tweaks page" width="700">
</p>

---

## Voice chat

**EqVoice** is proximity voice chat: talk to the players near you in the open world, everyone in your battleground (both factions), and your group inside a dungeon. It has a microphone button beside PLAY, on Windows with either client. Click the button and choose Install. It shows a green tick once EqVoice is in place, and a blue download arrow when a newer version is out.

- **1.12:** it installs with the mods it needs. In the game, type `/vc`.
- **Forever:** leave EqUpdater open (or minimized) and EqVoice starts with the game. Its settings are in EqVoice's own window. In dungeons and battlegrounds you hear players at full volume; elsewhere by distance. Nearby EqVoice users receive your exact position.

---

## Friends and messages

Optional. You can use EqUpdater without an account.

- **Friends list:** who is in the game and on which realm, in the launcher, away, busy or offline.
- **Messages:** click a friend to chat. Someone who is offline gets the message later. Unread counts, a soft sound, mute and Do Not Disturb.
- **Privacy:** choose your status, or stay invisible. The people button at the top hides the whole list.
- Messages are not end-to-end encrypted. Do not send passwords or anything private.

**Discord status:** shows "Playing OctoWoW", your realm and your time played on your Discord profile, without a sign-in. It is on for new installs. Change it under **Settings > General > Share Discord Status**. [What is shared](docs/v3/DISCORD.md)

<p align="center">
  <img src="docs/chat.png" alt="A chat with a friend, beside the friends list" width="700">
</p>

---

## Skins, fonts and languages

- **Six skins:** Bubbles, Battle.net, Classic (2004), Minimal Dark, Minimal Light and Turtle WoW. You can also [make your own](docs/v3/SKINNING.md).
- **Fonts:** the skin's own, Arial, Friz Quadrata, Object Sans, OpenDyslexic, or a font file of yours.
- **Languages:** English, Deutsch, Русский, 中文 (简体), Español and Português (BR).

<p align="center">
  <img src="docs/skins-collage.png" alt="The six skins: Bubbles, Battle.net, Classic (2004), Minimal Dark, Minimal Light and Turtle WoW" width="800">
</p>

---

## And also

- **News:** OctoWoW's announcements and patch notes in the launcher.
- **Server status:** the player count and the state of each realm, from OctoBot.
- **Launch choices:** pick which program PLAY starts, and whether the launcher then stays open, minimises or closes.
- **Monitor choice:** pick the monitor whose resolutions the game offers, ultrawide ones included.
- **Troubleshooting:** check the game files, find login problems, record a launch, and export a support ZIP.
- **Antivirus:** ask Windows to leave the game folder alone, from Settings.

---

## Install

EqUpdater does not download the game. Use a copy you have, or the archive from OctoWoW.

**Windows:** run [the installer](https://github.com/Equadis/EqUpdater/releases/latest/download/EqUpdater-Windows-Installer.exe). It needs no administrator rights.

**Linux:** get [the AppImage](https://github.com/Equadis/EqUpdater/releases/latest/download/EqUpdater-Linux-x86_64.AppImage), make it executable and run it. The game itself needs Wine, UMU or Proton.

```sh
chmod +x EqUpdater-Linux-x86_64.AppImage
./EqUpdater-Linux-x86_64.AppImage
```

On first launch, choose your game folder or let EqUpdater find it. If you used OctoLauncher, choose the same folder: your mods and addons show up.

**To update EqUpdater,** download the newest file and run it. Your settings are kept, also from EqUpdater 2.x.

**To remove it** on Windows, choose **Settings > Uninstall EqUpdater**. On Linux, delete the AppImage. Your settings and game files are kept.

The same two files are at the top of this repository, so **Code > Download ZIP** includes them. Older versions are on the [releases page](https://github.com/Equadis/EqUpdater/releases).

### Windows Defender warning

Windows Defender may wrongly flag the installer (for example as `Trojan:Win32/Wacatac.B!ml`). This is a known false positive for new, unsigned apps.

To get past it: **Windows Security > Virus & threat protection > Protection history**, open the entry and choose **Actions > Allow on device**, then download again. If Windows says "Windows protected your PC", choose **More info > Run anyway**.

---

## Help

- Open **Troubleshooting** (the spanner at the top right) to check the game, the launcher and your connection, and to export a support ZIP.
- Ask in the [OctoWoW Discord](https://discord.gg/QtdNpKnU72).
- Report a bug: [open an issue](https://github.com/Equadis/EqUpdater/issues).
- [Known issues](docs/v3/KNOWN_ISSUES.md) · [What changed in each version](docs/v3/CHANGELOG-3.0.md)

### Linux

**EqUpdater does not start**

- `undefined symbol` messages, or it stops at once: use 3.0.5 or later.
- `Permission denied`: `chmod +x EqUpdater-Linux-x86_64.AppImage`.
- A message about FUSE: start it with `--appimage-extract-and-run`.
- An empty window, or a graphics driver error: start it with `EQU3_RENDERER=software` in front. This changes only EqUpdater's window, not the game.
- Anything else: start it from a terminal and include what it prints in your report.

**The game does not start**

- Update to 3.1.0 first. Older versions passed their own libraries on to Wine and Proton, and did not find `WoW.exe`, `Data` or `dlls.txt` spelled with other capitals.
- PLAY uses `wine` if it is installed, otherwise `umu-run`. To use something else, open **Settings > Game launcher**. For Proton through UMU, set *Launch command* to `umu-run {exe}` and add `PROTONPATH=GE-Proton` under *Environment variables*.

**Reporting a Linux problem:** press PLAY once, then export the support ZIP from Troubleshooting. Its `linux.json` lists the likely causes first. Your user name, folder paths and passwords are removed.

---

## For developers

```sh
python -m pip install pillow certifi pyside6 pyinstaller psutil
python tools/check.py                 # test suite
python tools/build_v3.py --setup      # Windows: build and installer
python tools/build_appimage_v3.py     # Linux: AppImage
python tools/qa/readme_shots.py       # the pictures in this file
```

Releases are built by the **release** workflow on GitHub Actions.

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
