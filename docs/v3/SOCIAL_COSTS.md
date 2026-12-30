# What the hosted services cost

With the measures below, the account service and the server-status numbers fit the $5 a month Workers Paid plan at 100 and 1,000 daily
users, and cost about $7 at 10,000. These are estimates. `python tools/socialserver/cost_model.py` prints them, with every assumption
in one place.

## What is hosted

| Service | Where | Who pays per use |
|---|---|---|
| Accounts, friends, presence, messages, cloud sync | Cloudflare Worker `octobot-accounts-staging` with one Durable Object (`cloudflare/social`, address `accounts.equadis.dev`) | This project |
| Daily backup of the accounts | Cloudflare R2, written by the same Worker | This project |
| Account mail | Resend, free plan | This project. The Worker stops at 95 a day and 2,900 a month |
| Player count and realm status | OctoBot's Worker `octobot-population` (another repository), else GitHub Pages | OctoBot's Cloudflare account. Every open launcher asks it, signed in or not |
| Releases, update check, realm list, preset pictures | GitHub, and Cloudflare static files | Nobody: free |
| News and changelog | The OctoWoW forum | Not this project |

EqUpdater uses nothing on Railway or any other host. OctoBot's own README describes a moderation bot on Railway. EqUpdater never calls it.

## Prices

Read from Cloudflare's pages on 2026-12-30. Check them before relying on a figure.

| Workers Paid, a month | Included in the $5 | Then |
|---|---:|---:|
| Worker requests | 10 million | $0.30 a million |
| Worker CPU time | 30 million ms | $0.02 a million ms |
| Durable Object requests (20 incoming WebSocket messages count as one, each alarm as one) | 1 million | $0.15 a million |
| Durable Object duration | 400,000 GB-s | $12.50 a million GB-s |
| SQLite rows read / written | 25 billion / 50 million | $0.001 / $1.00 a million |
| R2 storage | 10 GB | $0.0185 a GB |

Sources: [Durable Objects](https://developers.cloudflare.com/durable-objects/platform/pricing/),
[Workers](https://developers.cloudflare.com/workers/platform/pricing/), [R2](https://developers.cloudflare.com/r2/pricing/),
[Resend](https://resend.com/pricing).

Two rules decide most of the design:

* An idle object whose sockets can hibernate is not billed for duration, even before it leaves memory. The runtime answers the heartbeats
  without waking it. One object awake all month would use 324,000 GB-s, which is inside the plan.
* The included amounts are shared by every Worker in the Cloudflare account, OctoBot's too. The table below assumes that this project
  has them to itself.

## Estimate

`3.0` is the released launcher and server. `now` is this version, deployed, with every player updated.

| Daily users | Version | Worker requests a month | Object requests a month | Rows read a month | Cost a month |
|---:|---|---:|---:|---:|---:|
| 100 | 3.0 | 245 thousand | 165 thousand | 522 million | $5.00 |
| 100 | now | 118 thousand | 128 thousand | 2 million | $5.00 |
| 1,000 | 3.0 | 2.4 million | 1.1 million | 1,076 million | $5.02 |
| 1,000 | now | 1.2 million | 0.8 million | 15 million | $5.00 |
| 10,000 | 3.0 | 24.5 million | 10.8 million | 155 million | $10.97 |
| 10,000 | now | 11.8 million | 7.1 million | 147 million | $6.61 |

One player's day in the model: the launcher is open 3 hours, 30 minutes of it in front. They have 8 friends, half with an uploaded
picture. They start the launcher twice, change status or realm 18 times, and send and receive 10 messages. There are two registered
accounts for one daily user. These are guesses. The rows of each operation and the CPU time of a password hash (277 ms on a desktop
computer) were measured on 2026-12-30 with the real code in Cloudflare's local runtime and in Node.

Not in the table:

* **10,000 daily users are more than the service admits.** `MAX_ACCOUNTS` and `MAX_CONNECTIONS` are 1,000. Raise them first.
  `DAILY_REQUEST_CAP` is 100,000: 3.0 would need about 217,000 a day, this version about 94,000.
* **Mail.** Past 3,000 a month the next Resend plan is $20. Until then the service refuses sign-up mail and does not bill for it.
* If OctoBot's `/api/snapshot` is not deployed, launchers read free GitHub Pages files. That removes about 60 Worker requests a player a
  day from `3.0` and 30 from `now`, and $4.35 and $0.55 a month at 10,000 users.

## What keeps it low

| Measure | Where | Takes effect |
|---|---|---|
| Presence is pushed over a WebSocket that hibernates. Nothing polls it | `hub.js`, `core/devsocial.py` | In 3.0 |
| Repairs of old rows run once. Each start of the object read 33 rows for every registered account: 33,000 at 1,000 accounts, now 3 | `hub.js` `repair()` | After a server deploy |
| Requests that need a password hash: 10 a minute an address | `index.js` `HASHES`, `PASSWORD_LIMIT` in `wrangler.toml` | After a server deploy |
| After the daily request limit, the Worker answers "paused" without asking the object | `index.js` | After a server deploy |
| A status change reads the player's friends, not every connection | `hub.js` | After a server deploy |
| Server status every 3 minutes in front and 10 minutes behind, not at all when minimised | `core/server.py` | With a launcher release |
| Uploaded profile pictures are kept on disk | `qtui/picture_cache.py` | With a launcher release |
| A service that refuses is asked every 5 minutes at most. A connection that another computer took is left alone for 10 minutes | `core/devsocial.py` | With a launcher release |

A 3.0 launcher works with the new server, and a new launcher works with the old one: no message or answer changed its meaning.

## What bounds an attack

* Per address and Cloudflare location, before the object is asked: 120 requests, 20 connection attempts and 10 password requests a minute.
  Cloudflare calls these limits approximate.
* A request that is refused is still a billed Worker request ($0.30 a million). `DAILY_REQUEST_CAP` stops the object's work, not that charge.
* One address that guessed passwords without a pause could spend about 1,400 million ms of CPU time a month, about $28. The limit makes
  that about $2.

Only the owner of the Cloudflare account can add these:

* A billing notification, and a Durable Objects [spend limit](https://developers.cloudflare.com/durable-objects/platform/spend-management/).
* One [WAF rate limiting rule](https://developers.cloudflare.com/waf/rate-limiting-rules/) for `accounts.equadis.dev`. The free zone plan includes one.

## Watching it

`GET /v1/admin/metrics` with the admin key (`cloudflare/social/README.md`) returns today's requests, connections, messages, alarms and
rows, and 14 days of totals. The counters live in memory between flushes, so requests in a quiet hour can be missing from them. The
Cloudflare dashboard has the billed figures.
