# OctoBot accounts for EqUpdater: design, costs and the wipe procedure

Status (2026-11-29): **built and deployed to a restricted staging Worker** (`octobot-accounts-staging`, same Cloudflare account as OctoBot, Workers Paid already in place: nothing purchased). Not public: the staging copy runs with a captured test mailbox (admin-key read only) because no email provider key exists yet, and OctoBot's website links to it only when `account-icon.js` is configured. Section 5 lists what still needs a decision. Tests: `tests/test_v3_accounts_worker.py` (35, workerd), `tests/test_v3_accounts_live.py` (deployed).

## 1. What is already in place (this branch)

* Friend requests (protocol v4): mutual friendships, pending requests pushed at once over the WebSocket, withdrawal, decline, removal for both sides, favourites kept personal. Python twin and Cloudflare Worker, same scenarios, both passing.
* Sidebar: Favorites, Online, Offline, Friend Requests; accept/decline/withdraw icons with tooltips.
* "Online" instead of "Launcher open"; "In-game" with the realm only when it can be told.
* A background presence process after the launcher closes while WoW.exe runs.

## 2. Architecture to build

One account service on Cloudflare, shared by octobot and EqUpdater. It replaces the temporary username sign-in; the WebSocket social hub stays as it is and only its authentication changes.

| Piece | Choice | Why |
|---|---|---|
| Account store | the existing SQLite Durable Object model (new `accounts_v2`, `sessions`, `email_tokens`, `avatars` tables) | no new paid product; one place for friendships and accounts |
| Identity | permanent random account id; username is a changeable, unique-ignoring-case label | friendships, favourites and avatars follow the id |
| Passwords | scrypt or Argon2id (WASM) at current OWASP cost; PBKDF2-SHA256 only if nothing stronger fits | see the CPU limit below |
| Sessions | random 256-bit tokens, stored hashed, with expiry, revocation list and device names | "Manage active sessions" |
| EqUpdater sign-in | system browser to octobot, authorization-code flow with PKCE, loopback redirect `127.0.0.1:<random port>`; the launcher stores only a revocable session token in the OS credential manager | no password in the launcher; no re-login on each start |
| Email | transactional provider, API key held as a Worker secret | verification, password reset, new-address confirmation |
| Avatars | square 256x256 WebP/PNG, re-encoded server-side, metadata stripped, original discarded; 25 presets are static files, not uploads | small, safe |
| Privacy | e-mail never leaves the account service; public APIs return username and avatar id only | |
| Unverified accounts | cannot send or receive requests or publish presence (enforced in the hub) | |

Rate limits (per IP and per account) on registration, login, resend-verification, password reset and avatar upload, with progressive lock-out after repeated failures.

## 3. Costs (checked today; confirm on the vendor pages before buying)

* **Cloudflare Workers Free** allows 10 ms CPU per request and 100,000 requests a day. A password hash at a safe cost needs far more than 10 ms, so **password hashing needs Workers Paid: from $5 a month** for the account. This is the one hard cost. (There is no free way to hash safely inside a Worker.)
* **Email.** Resend's free plan allows 100 emails a day and 3,000 a month (sending pauses at the limit, no overage bill); its paid plans start at $20 a month. Cloudflare's own email sending was not confirmed in this review. At test scale the free tier is enough.
* **R2 / storage.** Avatars at 256x256 are about 10-30 KB each. They fit in the existing Durable Object SQLite storage, so no R2 bucket is needed.
* Expected total at test scale: **$5 a month** (Workers Paid) plus $0 for email.

## 4. Migration and wipe of the temporary test accounts (not executed)

The test accounts have no e-mail and no password, so they cannot be converted; they must be retired.

1. Announce the wipe date to testers (they must register a real account).
2. Deploy the new account tables beside the old ones; keep the old hub read-only for a day.
3. Export a count of old accounts and friendships for the record (no personal data).
4. After explicit approval only: `DELETE FROM accounts, friends, requests` in the **test** Durable Object, and remove the stored test sessions from launchers (they fall back to the sign-in page on the first 401).
5. Switch the launcher default to the account flow.

No step above is run until you say so.

## 5. Decisions needed before building

1. **Workers Paid ($5/month)** for password hashing: approve or choose another approach.
2. **Email provider and sender domain.** Sending needs a domain you control with SPF/DKIM records, and an authorised test mailbox for the real-delivery test.
3. **Where the account pages live.** octobot is a static site (GitHub Pages); the account icon, management pages and the avatar cropper are static pages calling the account Worker, on a sub-domain of the same site.
4. **Avatar art.** The 20 race icons can be reused from the Dressing Room assets only after their distribution rights are confirmed; the two flag icons come from Wowhead's spell pages and need the same check.
