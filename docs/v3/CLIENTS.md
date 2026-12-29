# Two game clients

EqUpdater looks after two clients of OctoWoW: **1.12** (`WoW.exe`) and **Forever** (WoW: Forever, `WowB.exe`). The switch under the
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
| Addons | EqUpdater's list, and any Git repository | any Git repository |
| Mods, MPQs, Tweaks, load screen art, game monitor, clear WDB | yes | no |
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
<root>/_classic_beta_/WowB.exe     the game (the folder name can differ)
<root>/_classic_beta_/Interface/AddOns, WTF
```

A player may choose the root or the game folder. EqUpdater finds an install through OctoLauncher's `forever-beta.json` and in a few
usual places.

**PLAY never starts `WowB.exe`.** It runs `svptr-install.exe launch <game folder>` from `_piece`. The connector checks the client and
starts it. When it refuses, EqUpdater shows the connector's own reason and tries nothing else. Its output is kept in
`clients/forever/last-launch.log`.

**Addons** come from a Git link (the plus button on the Addons page). A folder counts as an addon with `Name.toc` or a flavour file
such as `Name_Mainline.toc` or `Name-Classic.toc`. As in 1.12, the repository becomes one addon folder. A repository that holds
several addon folders, or one that a packager must build first, does not work.

**Linux** shows the client and its addons, and says that PLAY works on Windows only.

## Not checked against a real client

No Forever install was at hand. The layout, the connector's command and its messages were read from OctoLauncher's program files.
The tests use a pretend install and a pretend connector. Check these on a real one before a release:

- PLAY starts the game, and a refusal shows the connector's reason.
- The running game is a process called `WowB.exe` from the game folder. In-game status and "already running" depend on it.
- An addon installed by EqUpdater loads, and which flavour file the client takes. EqUpdater does not warn about an addon's
  `## Interface` number here, because the right number is not known.
- An install in a folder that needs administrator rights.
