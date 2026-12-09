# Share Discord Status

**Settings > General > Share Discord Status.** Off by default. It takes effect at once and is remembered. No EqUpdater account, Discord sign-in, token or secret is involved.

You need the Discord desktop app running, with activity sharing enabled (Discord: User Settings > Activity Privacy). EqUpdater never changes Discord's settings. Discord in a web browser cannot be reached.

## What is shared

| Shown | When |
|---|---|
| "Playing OctoWoW", the OctoWoW logo, elapsed time | the game is running |
| "Hardcore · C'Thun", "PvE · N'Zoth" or "PvP · Y'Shaarj" | only when the realm is known; never guessed |

Never: character, level, guild, location, IP address or account details. If you are signed in and choose **Invisible**, nothing is shown until you leave Invisible.

The realm comes from the same detection the friends list uses (the connected world server, including addresses named in `mods/OctoLogin.log`). The elapsed time is the age of the game process, so reopening EqUpdater or changing realm does not restart it.

## Background

While the launcher is open it holds the Discord connection. When it closes with the game running, the existing background presence process takes over (also without an account) and stops when the game closes. `discord.lock` ensures only one of them connects.

## How it works

Discord's local IPC (`core/discord_rpc.py`, standard library only): a named pipe on Windows, a Unix socket on Linux (native, Flatpak, Snap and Vesktop locations). Application ID `1578368333818892288`. The large picture uses the registered Rich Presence art asset key `octowow_rtp_logo` (`core/discord_presence.py`, `IMAGE`). To change the logo, update the registered asset in the Discord Developer Portal and change `IMAGE` only if the asset key changes.

Cost: when off, one settings check every 3 seconds. When on, a process check every 3 seconds (plus the connection table while the game runs), and a small local message. Reconnects back off from 5 to 60 seconds. No server of ours is involved.

## Tests

`tests/test_v3_discord.py` uses a stand-in Discord and a stand-in game. A real Discord has not been exercised by any automated test; offline test runs refuse to connect.
