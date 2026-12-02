# Close launcher after starting game

Setting: Settings, General, **After starting game** (one dropdown: Keep launcher open (default) / Minimise launcher / Close launcher; Beta 1 had two checkboxes, migrated: both on means Close). Minimise and Close both wait for the steps below.

## What happens

1. PLAY starts the game exactly as before (same launch method, same checks).
2. A worker thread waits for the **game itself**: `WoW.exe` in the game folder running, seen on two polls at least 2 s apart (`core/closeafter.py`, via `gamewatch.game_running`). A launch command that returned is not enough; VanillaFixes exiting with 0 is waited past.
3. Only then the window closes. A launcher that exited with an error, a game that is not running after 60 s, or a start that never settled leaves the window open and says so in the status line and log.
4. On close, `qtui/main.py` hands presence to the background process (`core/presence_daemon.py`) if a player is signed in and the game is running.

## Background process (already existed; now reachable from PLAY)

| | |
|---|---|
| Process | the same program in a headless mode (`python -m equpdater.core.presence_daemon`, packaged: `EqUpdater3.exe --presence-daemon`). No Qt is imported. No service, no autostart. |
| One at a time | file lock `presence.lock` (released by the OS if the process dies). The launcher window holds `instance.lock`. |
| Reports | the one WebSocket, heartbeats, friends, In-game and the realm (only when a known world server says so), the player's chosen Online / Away / Do Not Disturb / Invisible. |
| Stops when | WoW.exe is gone (connection ends, friends see Offline), the launcher is reopened (it takes the connection over), the player signed out, or the session was rejected. |
| Never | touches the game process or its memory; it only reads the process list and connection table. |

| Launcher | Game | Presence |
|---|---|---|
| open | no | Online (or the chosen status) |
| open | yes | In-game, realm |
| closed | yes | In-game, realm (background process) |
| closed | no | Offline |
| reopened | yes / no | In-game, realm / Online |

Invisible overrides all rows. Measured: about 30 MB resident (Python plus the social stack, no Qt) and about 10 ms of CPU per 3 s game look-up (about 0.3 % of one core).

## Not done

* No tray icon. A tray needs Qt in the background process, which would roughly triple its memory. To end the process: close the game, or reopen and close EqUpdater.
* The background process reads the same social backend setting as the launcher (`EQU3_SOCIAL_URL`); builds with no account service configured report nothing.
