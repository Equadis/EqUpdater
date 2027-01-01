# Cloud sync

Cloud sync keeps one copy of a player's setup in their OctoBot account, so the setup can be restored on another computer.
It is off by default. EqUpdater sends or reads the copy only when the player presses a button in **Settings > Cloud sync**.

## What is stored

The copy is one JSON manifest, `format` 1. `equpdater/core/cloudsync.py` builds it, checks it, and plans a restore.

| Section | Stored |
|---|---|
| `addons` | Folder name, whether EqUpdater manages it, repository URL, branch, pinned ref |
| `mods` | Id, whether EqUpdater manages it. For a custom mod, also its repository URL and file name |
| `mpqs` | File name, whether EqUpdater manages it, and its source: an entry of EqUpdater's list, or a link and a release file name |
| `prefs` | Skin, font, animated background, pause on loss of focus, message time format, Discord sharing, what happens after the game starts, clear WDB, ignore speech.mpq, custom load screen art |
| `tweaks` | Every tweak except Field of View |
| `game` | 1.12 only. Key bindings, chat settings and CAW DPS Meter's settings of one character and its account, with that character's realm and name. `core/cloudsync_game.py` |
| `app` | The EqUpdater version that made the copy |

An addon or MPQ that EqUpdater does not manage is stored by name only. The preview can then say why it is not restored.

`PREFS` and `TWEAKS` in `cloudsync.py` are allowlists. A new setting stays on its computer until somebody adds it there.

These are never stored: game files, the game folder and other paths, the launch command and environment, the game monitor and
resolution, Field of View, sign-in tokens, the OctoWoW account name, macros, and every other file in `WTF`, CAW's logs and threat data included. A login or a query
in a link is dropped, both when the copy is made and when it is read.

The `game` files are compressed in the manifest. A restore checks each one: bindings and chat settings against their line
formats, and CAW's files as Lua data only, so nothing in them can run. It writes only while the game is closed, copies each old
file to `backups/cloud-restore-game/<time>` first, and replaces what the computer has.

*Settings > Cloud sync > Game settings of* picks the character, from every account on the computer. It starts on the one
played last. An upload reads that character and a download writes into it, whatever the copy's character was called.

## What a restore does

1. EqUpdater downloads the manifest and shows a preview. Nothing has changed yet.
2. The player unticks what they do not want and presses **Restore**.
3. EqUpdater copies `config.json`, `settings.json` and `Config.wtf` to `backups/cloud-restore/<time>` in its data folder. If a copy fails, the restore stops.
4. Each item is installed through the same code as a press on its own row.

An addon counts as listed only when its repository, branch and ref are all the ones in EqUpdater's list. The branch and ref matter
because GitHub serves the commits of every fork under the address of the original repository. The preview shows them next to the
repository. An unlisted addon starts unticked, and one confirmation names every unlisted addon that the player ticked.

Apart from the `game` files, a restore adds what is missing and changes ticked settings. It does not remove, replace or adopt an addon, mod or MPQ that is
already on the computer. Mods from EqUpdater's list need one confirmation. It also names `EqLoadingScreens.dll` when the restore
turns on custom load screen art, because that setting installs it. Each custom mod shows its own warning, as it does when the player
adds it by hand.

A custom DLL is skipped when `mods` already has a file with its name. A custom ZIP is read before the player is asked. If any of its
files is already in the game folder, the mod is left out, no record of it is kept, and the preview names the files. Adding the same ZIP
by hand still replaces files.

Custom load screen art counts as restored when the art is set up, not when the setting is on.

The manifest is untrusted input. Folder names, links, branches, file names and values pass the same checks as typed ones. An
entry that fails is skipped, and the preview says so.

EqUpdater installs the latest version from each source. It keeps a pinned branch or ref of an addon. It does not pin the version of a mod or an MPQ.

## The service

`cloudflare/social/src/sync.js` handles `/v1/sync`. It accepts the launcher's bearer token of a verified account. It does not accept the website's session cookie, and it sends no CORS headers.

| Request | Answer |
|---|---|
| `GET` | `200 {revision, updated, manifest}`. Without a copy, `200 {revision: 0, manifest: null}` |
| `PUT {revision, manifest}` | `200 {revision, updated}`. `409` when `revision` is not the current one |
| `DELETE` | `204`, also when there is no copy |

A `404` means that the deployed service is older than this feature. EqUpdater then says that cloud sync is not available yet.

Limits:

* 240 KB for the manifest and 256 KB for the request.
* One copy for each account. A new upload replaces the old one.
* 30 writes and 120 reads an hour for each account.

EqUpdater asks before it replaces a copy that this computer did not make, or that it cannot read. It also asks before a backup drops
managed addons, mods or MPQs that the copy has, and says how many. That covers a new game folder and a `config.json` that could not be
read, because both look like an empty setup.

## Deletion

* **Delete cloud copy** in Settings deletes the row at once.
* Deleting the account deletes the row. The operator's `POST /v1/admin/account` does too.
* The daily private backup of the account service includes the copies. A deleted copy stays in those backup files for up to 30 days.

## Deploy

EqUpdater can ship before or after the service is deployed.

1. In `cloudflare/social`, run `npm ci` and `node --test tests/`.
2. In the repository root, run `python -m unittest tests.test_v3_accounts_worker` with `EQU3_TEST_WORKER=1`.
3. In `cloudflare/social`, run `npx wrangler deploy --env staging`. This is the environment that serves `accounts.equadis.dev`.
4. Check that `curl -i https://accounts.equadis.dev/v1/sync` answers `401`.
5. Sign in to EqUpdater, and press **Back up this computer** and then **Restore…**.

The service creates the `cloud_sync` table when the new version first starts. No secret or variable changes. Backups made before this
version still restore. A backup made after it cannot be restored by an older version of the service, because that version refuses the
new table's lines.
