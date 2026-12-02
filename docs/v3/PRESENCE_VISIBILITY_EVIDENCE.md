# Presence visibility on connect: evidence (2026-12-02)

What a **second account** was told about the first, recorded frame by frame (not by looking at a screen), against `accounts.equadis.dev`
with two verified accounts, using the real client sign-in code. `live_visibility.py` is a development script and is not shipped.

| # | Scenario | Before (old Worker) | After (Worker version `acf7e4c8`) |
|---|---|---|---|
| 1 | Invisible player connects (status is the first frame) | **Online for about 70 ms**, then offline | offline only |
| 2 | Invisible player drops and reconnects | **Online for about 50 ms** again | offline only |
| 3 | A client connects and never sends a status (held 12 s before, 100 s after: two 45 s alarm ticks) | **Online** at once, and it stayed Online | offline for the whole 100 s |
| 4 | A player who chose Invisible reconnects with a client that sends no status (60 s) | **Online** | offline for the whole 60 s |
| 5a | Do Not Disturb, in-game on a realm | shown correctly | shown correctly |
| 5b | Hand-over: a second connection replaces the first and has said nothing yet | a plain **Online** frame (the status was lost) | one frame, with the same Do Not Disturb, in-game state: friends see no change |
| 5c | The old connection closes, the new one repeats the status | no change | no change |
| 6 | Invisible hand-over (silent replacement, old closes, new says invisible) | **Online twice**, offline between | offline only |
| 7 | A visible player connects | shown | shown |
| 8 | Token refresh | accepted | accepted |
| | **Checks passed** | **5 of 11** | **11 of 11** |

How it works now: a new connection is hidden (offline) until its first status message, or takes the state of the connection it replaces.
There is deliberately **no timeout** that turns a silent connection Online, because the server cannot know whether that player chose
Invisible. A client that never says what it is simply stays hidden. The same rule is in the Python reference server and covered by tests
(`tests/test_v3_accounts_worker.py` `TestVisibilityOnConnect`, `tests/test_v3_invisible.py`).

Hand-over timing: with the old Worker the closing launcher dropped its connection first and friends saw Offline for about 0.8 s. The
background process now connects first (`EQU3_HANDOFF`), the service lets the newest connection replace the old one, and the launcher
lets go only when the background process reports its connection is up. A test records no Offline frame and no change of the chosen status.

Not measured: the same hand-over timing through the packaged windows against the live Worker with a real game (needs a real game).
