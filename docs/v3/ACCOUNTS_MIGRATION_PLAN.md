# Making accounts.equadis.dev the default account address

Status 2026-12-02: `accounts.equadis.dev` is live on the existing Worker and Durable Object (same data). EqUpdater's built-in address
(`octobot_account.ACCOUNTS_URL`) is still empty; accounts need `EQU3_ACCOUNTS_URL`. The staging cap is 50 accounts. Nothing below is done
unless ticked. Capacity and cost reasoning: `ACCOUNTS_PRODUCTION.md`.

## Gate 1: before any client points at it by default
- [ ] A scheduled backup exists in R2 (`backups/accounts-<date>.json`, written by the 03:17 UTC cron, not by hand) and parses. First possible: 2026-12-02.
- [ ] A restore rehearsal into a scratch Worker (never the live object): deploy a copy with `ALLOW_RESTORE=1`, restore yesterday's file, sign in as a test account.
- [ ] One week of `/v1/admin/metrics` at the current cap: requests per active player per day, peak connections, alarms. Set `DAILY_REQUEST_CAP` from that number, not from a guess.
- [ ] Resend dashboard: bounces and complaints at zero for the test mails; DMARC for `mail.equadis.dev` moved from `none` to `quarantine`; decide the paid tier or a second provider before the sign-up volume exceeds about 2,500 mails a month.
- [ ] Cloudflare rate-limiting rules on `/v1/auth/*` and `/oauth/login`; an alert on repeated `mail: failed` lines (`wrangler tail`).
- [ ] Privacy text for stored email addresses and for deletion (`DELETE /v1/account`).

## Gate 2: raise the limits in steps (one change, redeploy, retest `emailSent`, wait a day)
1. `MAX_ACCOUNTS` 50 to 200. 2. `DAILY_REQUEST_CAP` to the measured need with 2x margin. 3. `MAIL_DAILY_CAP` to the plan's quota minus 20 %. 4. `MAX_CONNECTIONS` only if the peak reached half of it.
A secret or variable change reaches the running object after a delay (minutes): retest before concluding it failed.

## Gate 3: point the clients (one reviewed PR, pre-release build first)
- [ ] `equpdater/core/octobot_account.py` `ACCOUNTS_URL = "https://accounts.equadis.dev"`; `EQU3_ACCOUNTS_URL` stays as an override; update `tests/test_v3_social_backend.py`'s list of files that name the service.
- [ ] OctoBot site `account-icon.js` to the same address (the same account backend for site and launcher: the cookie session for the site, PKCE for EqUpdater).
- [ ] Run the live two-account script and the packaged-daemon check against the address from the built installer.

## Rollback
Set `ACCOUNTS_URL` back to empty in a point release (accounts are optional, nothing else depends on them); the Worker and data are untouched. If data is damaged: restore from the newest R2 backup (everyone is signed out by a restore, nobody loses an account).

## Not now
No rename of the Worker (`octobot-accounts-staging`): it needs a new script, an object migration and a restore, and nothing requires it. No D1.
