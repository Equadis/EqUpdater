# The social test backend (protocol v3) and the temporary username sign-in

**A development and testing system, not production authentication.** It lets friends, presence and the sidebar be tried between several launchers and machines before OctoWoW offers real sign-in (`SOCIAL.md`, `OCTOWOW_INTEGRATION_PROPOSAL.md`). Costs and limits: `SOCIAL_COSTS.md`.

## What a player sees
The whole sign-in is `[Username] [Sign in]`: no password, no email, no beta or tester key, no recovery, registration or verification code, no OctoWoW account. *Switch account* is in the account menu. Click your status dot for Online, Away, Do Not Disturb, Invisible.

## What is behind it
* **Real accounts.** Registering a name creates an account with a random id and a random 256-bit **session token**, made and kept silently by the launcher. Only the SHA-256 hash is stored server-side. A name belongs to its account for good: **nobody else can take it, online or not**, and names are unique ignoring case (`Thrall`, `THRALL`, `thrall` are one name). Signing out only ends the connection: the account and its session stay on that computer, so signing back in is just the name.
* **No recovery, no transfer.** Another computer cannot take a registered name, and an owner who loses the local credentials loses the name. That is acceptable for a test system: every username, friendship and test record will be wiped before official authentication replaces this (`SOCIAL.md`).
* **Secrets on the client** live only in the operating system's credential manager (`core/credstore`: Windows Credential Manager, Linux keyring/`secret-tool`): the session token per username. Not in settings, not in the source, not in the package (a test scans for it, and an early build's plaintext `dev_tokens` setting is deleted on start-up).
* **Abuse protection** (server-side, unchanged by the simpler sign-in): names are validated on the server (3 to 20 letters, digits, `-`, `_`), every sign-in attempt per address is rate-limited (20 an hour, which also bounds guessing which names exist), accounts (500) and connections (400) are capped, and the service rate-limits connection attempts per account, connection attempts per account (40 per 10 minutes) and friend requests (120 an hour); per-address floods are turned away at the edge before anything is billed (Workers Rate Limiting). A daily request cap pauses the service at 40,000 requests a day.
* **Isolation**: `core/devsocial.py` is the only module that knows about all this and `qtui/main.py` the only file that imports it; it plugs into `account.AuthProvider` / `presence.PresenceProvider`, the interfaces official OctoWoW authentication will use, and is chosen only when a backend address is configured and `account.PROVIDER_CONFIG` is not (a test asserts both).

## Presence is event-driven (WebSocket)
One WebSocket per signed-in launcher. **No request is made every five seconds**: a test counts HTTP requests while presence changes and finds none.
* A status change is sent when it happens; the server tells **only the changer's friends** that are connected. Measured: 21-42 ms from change to friend's screen against the deployed Worker from this computer (see `SOCIAL_COSTS.md`, QA report).
* **Heartbeat**: the client sends the text `ping` after 45 s of quiet; the Worker answers `pong` through `setWebSocketAutoResponse`, which does **not wake** the Durable Object. A connection silent for 100 s (120 s locally) is dropped and the player reads as offline; a clean sign-out or a closed socket is offline at once.
* **Reconnection**: exponential back-off 1, 2, 4 ... 60 s (up to 5 minutes while the service answers but refuses; 10 minutes after another computer took the connection) with ±25 % jitter, honouring `Retry-After`; it resets after a connection that lasted 10 s. On every (re)connect the server pushes the friends list with everyone's presence, and the client re-sends its own state, so nothing is lost. A revoked session stops the link and signs out; a second launcher on the same account replaces the first, which gives way and does not fight back.
* **States**: Online, Away, Do Not Disturb, Invisible, Offline; automatic Away after 15 minutes without input is unchanged and never overrides Do Not Disturb or Invisible.
* **Invisible never leaks**: the client sends no activity or realm while invisible, the server drops them if sent, and others are told "offline" with empty activity and realm (tested on the wire).

## Architecture (hosted)
`cloudflare/social`: Worker `equpdater-social` (own Worker, own Durable Object, nothing shared with OctoBot) + **one SQLite-backed Durable Object**. It holds accounts and friendships in SQLite (rows are metered; available on the Workers Free plan) and every live WebSocket (Hibernation API). **Presence is not stored**: it is in each socket's attachment, so it survives hibernation, costs no storage writes, and a missing socket is offline. An alarm every 45 s, only while sockets exist, expires silent ones; with no sockets nothing is scheduled and the object sleeps. Metrics are aggregate daily counters (flushed in batches), plus the last-seen *day* per account for daily-active counts: no per-person history. One object is deliberate: fan-out is an in-process loop with no extra requests, and a test environment is far below one object's capacity (about 1,000 requests a second).

## Protocol v3
JSON; `Authorization: Bearer <session token>` except `info` and `register`.

| Call | Result |
|---|---|
| `GET /v1/info` | `{protocol:3}` |
| `POST /v1/register {username}` | 200 `{username, token}` · 400 · 409 taken · 429 · 503 full |
| `POST /v1/logout` | 204 (ends the connection; the session stays valid) |
| `GET /v1/me` | `{username}` |
| `POST /v1/friends {username}` · `PUT /v1/friends/<name> {favourite}` · `DELETE /v1/friends/<name>` | 200/204 · 400 · 404 no such user · 409 already |
| `GET /v1/ws` (Upgrade) | the presence stream |
| `GET /v1/admin/metrics` (admin key) | private counters |

WebSocket, text JSON. Server to client: `{"t":"friends","friends":[{username,favourite,state,activity,realm}]}` on connect and after edits; `{"t":"presence","u","state","activity","realm"}` to the changer's friends; `{"t":"bye","reason"}` (`replaced`, `signed out`, `no heartbeat`). Client to server: `{"t":"state","status":"online|away|dnd|invisible","activity":"launcher|in_game","realm":""}`, `{"t":"sync"}`, and the text `ping`. Limits: 512-byte messages, a 20-message bucket refilled at 2 a second (flooding closes the connection).

## Messages
Server to client: `{"t":"inbox","messages":[{id,from,body,ts}]}` on every connect (also when empty: it tells the launcher this service carries messages) · `{"t":"msg",id,from,body,ts}` · `{"t":"sent",cid,id,ts}` · `{"t":"unsent",cid,error}`. Client to server: `{"t":"msg",to,body,cid}` · `{"t":"ack","ids":[...]}`. A message is 1 to 500 characters, friends only, 30 a minute, at most 100 waiting per sender and friend; its frame may be up to 4096 (all others stay at 512). The service stores a message **only until the recipient's launcher acknowledges it** (30 days at most), deletes it with the friendship or either account, and never backs it up. It is not end-to-end encrypted. History is kept on each computer in `chats.json`, in plain text. The background presence process takes no messages, so they wait for the launcher window.

## Two implementations, one test suite
* `tools/socialserver/server.py`: the standard-library Python twin (sqlite3 + http.server + a hand-written RFC 6455 server). It is for automated tests and offline work.
* `cloudflare/social`: the Worker. The **same scenarios** (`tests/social_scenarios.py`: accounts, ownership, impersonation, friends, every presence state, Invisible, automatic Away, launcher-open versus in-game, realm switching, game and launcher closing, silent expiry, abrupt disconnection and reconnection, floods, metrics) run against the Python twin (`tests/test_v3_social_backend.py`), the Worker under workerd (`tests/test_v3_social_worker.py`, `EQU3_TEST_WORKER=1`) and, as a smoke test, the deployed Worker (`tests/test_v3_social_live.py`, `EQU3_TEST_LIVE_URL`/`_KEY`). Unit tests cover the link's back-off and the WebSocket client.

## Running it
```
python tools/socialserver/server.py --port 8787      # local twin
set EQU3_SOCIAL_URL=http://127.0.0.1:8787                              # https anywhere; http only to this computer or a private network
python -m equpdater.qtui
```
`python tools/qa/social_instances.py --names Alice Bobby` starts a local server and isolated launchers (own data folder and credentials via `EQU3_PROFILE`), signed in automatically (`EQU3_DEV_LOGIN`); `--set Alice=in_game:nzoth` simulates a game (`EQU3_SIM_ACTIVITY`). These three variables are ignored by a packaged build.

The hosted instance: see `cloudflare/social/README.md` (deploy, secrets, rotation, metrics). **Development builds use it by default** through `devsocial.DEFAULT_URL`; a packaged build contains the address and no secret. After the change to the username-only sign-in the hosted Worker must be redeployed (`npx wrangler deploy` in `cloudflare/social`) before the launcher can register against it; the existing accounts and friendships are kept (the schema is unchaged and nothing is wiped).

## Realm detection: what was investigated and found
Investigated read-only against a real, running OctoWoW client on the developer's machine (no memory access, no injection; the game was not started or changed):
* **`WTF/Config.wtf` is not a reliable "current realm".** In the observed session the client started at 12:45, the world-server connection began at 20:13, and `Config.wtf` was last written at **20:58, 45 minutes after the connection began and unrelated to it**, holding the last realm chosen (`realmName`). Its value and its file time therefore say nothing dependable about the realm connected *now*, and it would also still name the last played realm after the player left. **It is not used.**
* **Game open versus connected to a realm can be told, read-only**, from the operating system's TCP table: at the login screen only the connection to the login server (`realmlist` host, port 3724) exists; connected to a realm there is also an established connection to a *different* host (the world server; here a non-login address on port 8092). `core/gamewatch.py` reports "In-game" only for that, and "Online" for a game that is open but not connected.
* **Which realm** is decided only by a *known world-server address*: published by OctoWoW/OctoBot (`realms.json` may carry `"world": "host:port"`; the client already reads it) or recorded on the tester's computer with `tools/qa/realm_probe.py --learn <realm>` while connected to that realm. With an unknown address, or two realms that would both fit, the realm is **left empty and never guessed**: the player shows as "In-game". On the observed machine the detector returned *in game, realm unknown*, which is the honest answer until an address is known.
* **Not verified**: the world-server address of each realm (only one connection was observed, and which realm it was has not been confirmed by the player), behaviour at character selection (a world connection exists there too, so it counts as connected), under Wine/Linux (the Linux code reads `/proc` and has never run), and when a realm uses several world-server addresses or changes them.

## Limits
* The session token is a bearer secret: whoever holds it has the account. There is no email and no recovery, so losing the local credentials loses the name (an admin cannot restore it). Anyone can register any free name: this is a test system with caps and rate limits, not an identity.
* Friendship is one-way and unconfirmed: adding a name shows you their presence (a consent step would be needed for production). Presence of players you did not add is never sent to you.
* One Durable Object is the whole backend: a restart of the object loses nothing stored, but at hundreds of simultaneous players it would need sharding (not built).
* The deployed instance is on `workers.dev`, so there is no WAF/zone-level protection; the protections are the ones listed above.
* Cross-machine behaviour has **not** been verified: the deployed Worker has only been exercised from one computer (see the QA report).

## Replacing it with official authentication
Fill `account.PROVIDER_CONFIG`; implement a `PresenceProvider` for OctoWoW's service (`OCTOWOW_INTEGRATION_PROPOSAL.md` section 5: the same messages are proposed, including `invisible`, and WebSocket/push instead of polling); then delete `core/devsocial.py`, `core/wsclient.py` if unused, `tools/socialserver/`, `cloudflare/social/` and the branch in `qtui/main.py`. Nothing else imports them.
