# Two game clients

EqUpdater looks after two clients of OctoWoW: **1.12** (`WoW.exe`) and **Forever** (WoW: Forever, `Wow.exe`). The switch under the
title chooses one. EqUpdater saves the choice and restarts. Everything it then shows and does is about that client.

## How it is built

One program, one set of services. `equpdater/core/clients.py` holds one frozen `ClientProfile` per client. A profile says two things:

- **What the client can do.** `has("mods")` in Python, `gameClient.has("mods")` in QML. Pages and services ask for a feature, never
  for a client's name. A feature that is not in `FEATURES` is an error, so a typing mistake cannot hide a page.
- **Which module knows its files.** `ops` is `core/client_classic.py` or `core/forever.py`. Both answer the same questions: where
  installs are, whether a folder is one, what PLAY starts, whether the game runs.

`clients.activate()` runs first at start and fixes the client until the program ends. No service ever has to handle a change of
client halfway through a job. The switch is refused while something is being installed or updated.

To add a client, write its ops module, add a profile to `clients.ALL`, and run `tests/test_v3_clients.py`.

| | 1.12 | Forever |
|---|---|---|
| News, account, friends, chat, Discord | yes | yes |
| Find or choose the game folder | yes | yes |
| PLAY | `WoW.exe`, VanillaFixes, a launcher | OctoLauncher's connector, Windows only |
| Addons | EqUpdater's list, and any Git repository | a list of its own (`core/forever_addons.py`), and any Git repository |
| Tweaks | the program and `Config.wtf` | `Config.wtf` only (`core/forever_tweaks.py`) |
| Mods and MPQs | yes | the tabs say why there are none |
| Load screen art, game monitor, clear WDB | yes | no |
| Game client update, archive import, quick install | yes | no |
| Login Doctor, file check, game diagnostics | yes | no: the logs folder and session log only |
| Cloud sync | yes | no: its copy describes a 1.12 setup, and Forever must never replace it |

## Where everything is kept

`<app data>` is EqUpdater's folder (`branding.app_data_dir()`). With `EQU3_DATA_DIR` set, that folder takes the place of `<app data>/v3`,
and 1.12's `config.json` is in it too.

| What | Where | Whose |
|---|---|---|
| Skin, font, friends list, chat, Discord, chosen client | `<app data>/v3/settings.json` | shared |
| Account, friends, news, realm list, fonts, skins, crash logs | `<app data>/v3/` | shared |
| Folder, addons, mods, tweaks and launch choice of 1.12 | `<app data>/config.json`, and the keys in `SettingsStore.PER_CLIENT` in `settings.json` | 1.12 |
| Backups, support records and download staging of 1.12 | `<app data>/` | 1.12 |
| Folder, addons, backups, staging and launch log of Forever | `<app data>/v3/clients/forever/` | Forever |

The 1.12 paths are the ones EqUpdater always used. Nothing is moved, copied or rewritten, so an existing player starts exactly where
they were. An older EqUpdater can still read the files; it ignores the new keys.

`config.CONFIG_FILE`, `config.BACKUP_DIR` and `config.STATE_DIR` are the only way to a client's records, and `activate` points all
three. Read them as `config.NAME` when they are needed. A copy imported with `from config import NAME` does not follow the client.

**Language** and **After starting game** are launcher preferences, but 3.1 keeps them in 1.12's file. A choice made in Forever is
saved in `settings.json` (`ui_locale`, `after_game_start`) and lies on top of 1.12's value. The next choice made in 1.12 clears it.
See `core/shared_prefs.py`. A language chosen in Forever changes EqUpdater only. It does not change the language of either game.

**Folders never overlap.** A client refuses a folder that is, contains, or is inside the other's. Links are followed first. 1.12 also
refuses any folder that carries Forever's marker, even when nobody has chosen that install yet.

**Switching while a game runs** leaves the game alone. Friends then see the player as online, not in-game, because EqUpdater watches
the chosen client only.

## Forever

OctoLauncher installs, updates and repairs this client. EqUpdater downloads and patches nothing of it.

```
<root>/.octo-forever               marks the folder
<root>/_piece/svptr-install.exe    the connector
<root>/_forever_/Wow.exe     the game (the folder name can differ)
<root>/_forever_/Interface/AddOns, WTF
```

A player may choose the root or the game folder. EqUpdater finds an install through OctoLauncher's `forever-beta.json` and in a few
usual places.

**PLAY never starts `Wow.exe`.** It runs `svptr-install.exe launch <game folder>` from `_piece`. The connector checks the client and
starts it. When it refuses, EqUpdater shows the connector's own reason and tries nothing else. Its output is kept in
`clients/forever/last-launch.log`.

**No mods.** The DLL mods and MPQ patches are made for the 1.12 program and cannot load here. 1.12's addons cannot either: Forever is
a modern client (1.60.1, `## Interface: 16001`).

**Tweaks** write `WTF/Config.wtf` and nothing else (`core/forever_tweaks.py`). Only a setting the player changes is written. Its
old value is kept in Forever's `config.json`, so Reset puts it back, and a copy of the file goes to the backups before the first
write. Nothing is written while the game runs, because the game rewrites the file when it closes.

**The addon list** (*Available* on the Addons page) is `core/forever_addons.py`: folder, title, GitHub repository, the package's file
name pattern, and a line of description. `core/addon_releases.py` does the work:

- Each addon is the package of its latest GitHub release. One package is one row and one record, however many folders it has. The
  record is in Forever's `config.json` under the main folder, with the release and a fingerprint of every folder.
- An update is a release published later than the installed one. One published earlier, or with lower version numbers (an old branch),
  is never offered as an update.
- The archive is refused whole if it has a link, a path that leads out of it, or a name Windows treats specially. Only folders with a
  `.toc` are taken. A package whose main addon does not name Interface 16xxx is not installed.
- New folders are unpacked in the game folder's `.equpdater-staging` and then swapped in together. A failure puts the old ones back.
- A folder that EqUpdater did not install, or that was changed since, is replaced only after a yes. A copy goes to the backups first.
- Looking at the list asks nobody. Each *installed* addon is checked at most once an hour. GitHub's counted API (60 requests an hour)
  is asked only when the newest tag has changed or its last answer is six hours old. When the limit is reached, the row says so and
  nothing changes.

`python tools/qa/forever_addons.py` installs every entry from its real release into a throwaway folder. Run it after changing the
list and before a release.

**Any other addon** comes from a Git link (the plus button on the Addons page). The link of a listed addon installs its package. A folder counts as an addon with `Name.toc` or a flavour file
such as `Name_Mainline.toc` or `Name-Classic.toc`. As in 1.12, the repository becomes one addon folder. A repository that holds
several addon folders, or one that a packager must build first, does not work.

**Linux** shows the client and its addons, and says that PLAY works on Windows only.

## Not checked against a real client

No Forever install was at hand. The layout, the connector's command and its messages were read from OctoLauncher's program files.
The tests use a pretend install and a pretend connector. Check these on a real one before a release:

- PLAY starts the game, and a refusal shows the connector's reason.
- The running game is a process called `Wow.exe` from the game folder. In-game status and "already running" depend on it.
- An addon installed by EqUpdater loads, and which flavour file the client takes. EqUpdater does not warn about the `## Interface`
  number of an addon added by hand.
- An install in a folder that needs administrator rights.
- Each tweak still holds after the game has started and closed once. The client may keep its own value, above all for the camera.
