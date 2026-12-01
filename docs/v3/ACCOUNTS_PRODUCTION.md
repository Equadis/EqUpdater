# OctoBot accounts: storage assessment and production plan (2026-12-01)

## Where things are today

| Piece | State |
|---|---|
| Account service | Worker `octobot-accounts-staging` (Cloudflare account of OctoBot and OctoMetrics), address `octobot-accounts-staging.eqvoice.workers.dev`. It is the only account deployment: there is no separate production Worker. |
| Storage | One SQLite-backed Durable Object (`SocialHub`, instance name `hub`) holds accounts, sessions, tokens, friends, requests, avatars and presence. No D1. |
| Mail | Resend, sender `OctoBot <noreply@mail.equadis.dev>`. `RESEND_API_KEY` is a Worker secret. A test send from this sender was accepted by Resend (so the key and the sending domain work). |
| Who uses it | EqUpdater only when `EQU3_ACCOUNTS_URL` is set (`octobot_account.ACCOUNTS_URL` is empty in the build). The OctoBot website links to it only when its `account-icon.js` is configured. |

## Is the Durable Object storage suitable for production?

**Yes for launch, with three conditions.** Do not move to D1 now.

Why it fits:
* Accounts, friendships, requests and presence need transactions across several tables (accepting a request writes two friend rows and deletes a request). One SQLite object gives that with no extra code. D1 would split presence from accounts and add a second consistency story.
* Password hashing (the CPU-heavy part) runs in the stateless edge Worker, not in the object, so a sign-in does not stall everyone's presence.
* A SQLite-backed object holds up to 10 GB; the data here is small (a few KB per account plus a 256x256 PNG at most).
* Cost stays on the Workers Paid plan already held. Requests, duration and rows are the meters; the daily request cap (`DAILY_REQUEST_CAP`) is a built-in ceiling.

Limits to respect:
1. **One object is one thread and one location.** All traffic serialises through it. That is fine for hundreds of concurrent players and thousands of accounts; it is the first thing to split (accounts in one object, presence in another, or accounts in D1) if concurrent connections reach the low thousands or requests approach about 500 per second. `MAX_CONNECTIONS` (400) and `MAX_ACCOUNTS` (50 today) are the guards; raise them deliberately.
2. **Backups are not automatic for the operator.** SQLite-backed objects support point-in-time recovery (30 days) through the storage API, but nothing in this service exposes it. Before opening registration add an admin-only export (accounts without password hashes' plaintext, friends, avatars) run on a schedule to R2, and a documented restore.
3. **Secrets and environment changes reach the object when it restarts.** A secret added in the dashboard was not seen by the running object for a few minutes after it was added (the first registrations still answered "email not set up"). After changing any secret or variable, redeploy and check `emailSent` on a test registration before telling anyone it works.

Not suitable as it stands: nothing that blocks launch, but the three items above are open work.

## Stable endpoint shared by EqUpdater and OctoBot

Keep one account system, one object, one address.

1. **Do not create a second Worker and copy data.** A new script name has its own empty object namespace; the existing accounts, friends and avatars would not follow. Promote the existing Worker.
2. Add a custom domain to the same Worker, for example `accounts.equadis.dev` (the `equadis.dev` zone is active in the same Cloudflare account):
   ```toml
   [[env.staging.routes]]
   pattern = "accounts.equadis.dev"
   custom_domain = true
   ```
   and set `PUBLIC_ORIGIN = "https://accounts.equadis.dev"` so links in mail point there, not at workers.dev. Keep the workers.dev address working during the switch (existing sessions and links stay valid).
3. Point both clients at that address: `octobot_account.ACCOUNTS_URL` in EqUpdater (and remove the need for `EQU3_ACCOUNTS_URL`), and the website's `account-icon.js`. The EqUpdater loopback redirect and PKCE settings do not change.
4. Optionally rename the script to `octobot-accounts` later by deploying a new script and moving the custom domain; that needs an object migration and is not worth doing before there is a reason.

## Before registration is opened

* `MAX_ACCOUNTS`, `REGISTER_PER_IP_HOUR`, `MAIL_DAILY_CAP`: set for the expected sign-ups. Resend's free tier is 100 mails a day and 3,000 a month; the service stops at `MAIL_DAILY_CAP` (80) so the account is never throttled by the vendor. Forecast: each sign-up is one mail, a resend or reset is one more.
* DMARC for `mail.equadis.dev` (today only `_dmarc.equadis.dev` exists, policy `none`): move to `quarantine` once delivery is confirmed.
* Observability: `wrangler tail octobot-accounts-staging` shows one JSON line per failed send (reason, status, Resend's error name; no key, no address). Add an alert on repeated `mail: failed`.
* Backups and a restore rehearsal (above).
* Privacy text for email storage (an address is kept per account) and deletion (`DELETE /v1/account` removes the account, sessions, friends and avatar).
* Remove test-only settings: `MAIL_MODE=capture` and `TEST_OUTBOX` do not exist in the deployed variables any more; keep it that way.
* Delete leftover test accounts through the account's own delete (password needed) or an admin tool.

## Verified and not verified

Verified live on staging: the Worker sees the secret; Resend accepts sends from `mail.equadis.dev`; EqUpdater's own sign-in code completes sign-in, profile, refresh with rotation and revoke; registration and recovery answers.

Verified later the same day: delivery into a real inbox and the verification link (EquMailTest1), EqUpdater's real sign-in, restart, expiry and refresh, sign-out and sign-in again. See "Live results" below.

## Done on 2026-12-01 (live)

* **Stable address**: `https://accounts.equadis.dev` is a custom domain on the existing Worker. Same Durable Object, same accounts: EqUpdater's real sign-in code signed in as the same account through it, with its profile link now on the new origin. `PUBLIC_ORIGIN` makes mail links and picture URLs use it. The workers.dev address still works.
* **Backups**: a daily cron (03:17 UTC) writes `backups/accounts-YYYY-MM-DD.json` to the private R2 bucket `octobot-accounts-backups` and keeps 30 days. It holds accounts (with password hashes and e-mail addresses), friends and favourites, requests and uploaded pictures; not sessions. `POST /v1/admin/backup` runs one on demand. Restore: deploy once with `ALLOW_RESTORE=1`, `POST /v1/admin/restore {"key": "backups/accounts-....json"}`, then deploy again without it; restoring signs everybody out. Both are tested against a local Worker. The scheduled run itself has not been observed yet: check R2 after 03:17 UTC.
* **Operator tools**: `POST /v1/admin/account {"name"}` removes one account the way its owner could. All admin routes answer 404 without the admin key.
* The admin key was rotated on 2026-12-01 at the owner's request. The plaintext is only in the git-ignored `cloudflare/social/social-test.secrets.txt`; the Worker holds its SHA-256 (`ADMIN_KEY_HASH`). Do not rotate it again without a reason.
* A secret or key changed in the dashboard or API reached the running object only after a delay (minutes): `/v1/admin/mail` answered 404 right after the rotation and 200 later. After any secret change, retry before concluding it failed.

## Live results (2026-12-01, against https://accounts.equadis.dev)

Passed: `GET /v1/admin/mail` (mode resend, key present, cap 80); wrong admin key gets 404; `POST /v1/admin/backup` wrote `backups/accounts-2026-12-01.json` (format 1, 4 accounts, 0 friends, 0 requests, 1 picture, no sessions table, no probe accounts) and the object was downloaded and parsed; one verified account through the real client code and a WebSocket: connect restores friends/requests/me, Away / Do Not Disturb / Invisible / Online / In-game plus realm are accepted, ping answered, a second connection replaces the first (one session per account), reconnect restores state, a bad token is refused (401), refresh gives a working token, a preset picture, a 256x256 PNG upload (served back as a PNG), a non-PNG refused, the picture cleared, and after sign-out the old token is rejected (14 of 14).

Two verified accounts (EquMailTest1 and a plus-address account, since removed), 23 of 23: friend request, incoming request seen, decline, ask again, accept, both lists updated, Online, In-game with realm and a realm change reaching the friend, Away, Do Not Disturb, Invisible (friend sees offline and no realm), back to Online, favourite set and kept after reconnecting, the friend seeing Offline when the connection ends, reconnect restoring the friendship, a picture change reaching the friend, remove. Correction: the earlier one-account check sent status messages with the wrong field names, so only the connection staying open was proven there; the two-account run uses the real names (`status`, `activity`, `realm`).

Backup retention and the scheduled run: the cron fires at 03:17 UTC; the first scheduled object cannot exist before 2026-12-02. Retention is exercised by the local tests (`runBackup` with a fixed clock deletes files older than 30 days). Restore was tested only against a local Worker (never against the live object), by design.

## Readiness for opening registration beyond 50 accounts

| Area | State | Limit or risk | Needed before opening |
|---|---|---|---|
| Registration | `MAX_ACCOUNTS=50`, 10 registrations per IP per hour, one mail per sign-up | A trial cap | Raise deliberately in steps (200, 1000); watch `/v1/admin/metrics` and the mail count |
| HTTP volume | `DAILY_REQUEST_CAP=40000` per day, then the service pauses | The binding limit: at roughly 100 requests per active player per day it caps about 400 players a day | Measure real requests per player first (metrics), then set the cap from it; a cap hit pauses everyone |
| WebSockets | `MAX_CONNECTIONS=400`, hibernating sockets, ping answered without waking the object, one socket per account | One object serialises all traffic; first split point is low thousands of connections or ~500 requests/s | Keep 400 until measured; plan the split (presence object) only if needed |
| Cost | Workers Paid plan already held; Durable Object requests, duration and SQLite rows are metered (incoming WebSocket messages count at 20 to 1) | Estimates, not measured. Check current Cloudflare pricing before relying on them | Read the dashboard usage after a week at 50 accounts and extrapolate |
| Mail | Resend free tier: 100 a day, 3,000 a month; service cap 80 a day | 3,000 a month is about 100 sign-ups a day at best; resends and resets use the same budget; a bounce or complaint is only visible in Resend | Paid Resend tier or a second provider before a launch; DMARC from `none` to `quarantine`; watch bounces in the Resend dashboard (no API access here) |
| Backup and restore | Daily R2 backup, 30 days, on-demand backup, restore tested locally | Backups hold password hashes and addresses: private bucket only; the first scheduled run is unobserved | Check R2 after 03:17 UTC; rehearse a restore into a scratch Worker before launch |
| Abuse | Per-IP and per-account limits (login, register, resend, reset, friend adds, WebSocket reconnects, avatar changes), scrypt hashing at the edge, 30-day rotating tokens, revoke on sign-out and password change | No CAPTCHA; Cloudflare WAF rules for `/v1/auth/*` are an option | Add Cloudflare rate-limiting rules for the auth paths; alert on repeated `mail: failed` and 429 spikes |
| Session security | PKCE with loopback redirect, rotating refresh, HttpOnly cookie plus CSRF header for the website | Tokens are stored by the OS credential store in EqUpdater | A security pass on the cookie settings of the custom domain (same-site, domain scope) before the website links to it |
| Endpoint | `accounts.equadis.dev` is live, same object | Two addresses work (workers.dev and the custom domain) | Keep both until the migration below is finished |

## Plan: make accounts.equadis.dev the default

Nothing below has been done; EqUpdater's built-in address is still empty on purpose, and no build points at staging by default.

1. Soak: leave the 50-account cap, collect a week of metrics, confirm the scheduled backups and the Resend dashboard (bounces, complaints).
2. Second verified account: run the friends, favourites and presence checks with two accounts (the one remaining live gap).
3. Raise limits in steps (cap, `MAX_ACCOUNTS`, `MAIL_DAILY_CAP`), changing one at a time and redeploying; retest `emailSent` after each secret or variable change.
4. Point the clients: set `octobot_account.ACCOUNTS_URL` and the website's `account-icon.js` to `https://accounts.equadis.dev` in one reviewed change, in a pre-release build first; keep `EQU3_ACCOUNTS_URL` as an override.
5. Rename the deployment (`octobot-accounts-staging` to a production name) only when there is a reason; it needs a new script, an object migration and a restore from backup, and is not required for any of the above.
6. Public release: after steps 1 to 4, with a rollback that is "set the address back to empty" (accounts are optional in EqUpdater; nothing else depends on them).
