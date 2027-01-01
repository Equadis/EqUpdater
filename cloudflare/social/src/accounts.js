// The account service: the methods that turn the social hub into the central OctoBot account service.
// Installed onto SocialHub (hub.js) so friendships, accounts and presence stay in one transactional object.
//
// Trust boundary: the edge Worker (index.js) is the only caller. It hashes passwords (the CPU-heavy part) and verifies
// them; the object never sees a plaintext password. Requests reach the object with `x-int` (a secret only the edge has)
// and, after a password check, `x-pw-ok: <account id>`. A client cannot send either: the edge removes them.
import { LIMIT_TEXT, buttonMail, mailLimit, mailStatus, sendMail } from "./mail.js";
import { ACCOUNT_TABLES, NAME_RE, PRESETS, RESERVED_NAMES, json, randomToken, sha256hex, skeleton, timingSafeEqual, validEmail } from "./logic.js";
import { cleanAvatar } from "./png.js";
import * as pages from "./pages.js";

const HOUR = 3600000, DAY = 86400000;
const TTL = { verify: 24 * HOUR, reset: HOUR, email: 24 * HOUR, code: 60000 };
const SESSION_DAYS = 60;                                           // a session unused this long is gone
const ACCESS_SECONDS = 3600 * 24 * 30;                             // the launcher is told its token lasts this long, and refreshes before
const LOCK_AFTER = 8, LOCK_MS = 15 * 60000;
export const COOKIE = "octobot_session";
const CLIENTS = { equpdater: /^http:\/\/127\.0\.0\.1:\d{2,5}\/callback$/ };

const genericAuth = "The username or password is wrong, or there were too many attempts. Try again in a few minutes.";

export function installAccounts(Hub) {
  const P = Hub.prototype;

  P.accountsMigrate = function () {
    const have = new Set(this.sql.exec("PRAGMA table_info(accounts)").toArray().map((r) => r.name));
    const add = (col, ddl) => { if (!have.has(col)) this.sql.exec(`ALTER TABLE accounts ADD COLUMN ${col} ${ddl}`); };
    add("email", "TEXT");
    add("email_key", "TEXT");
    add("pw", "TEXT NOT NULL DEFAULT ''");
    add("verified", "INTEGER NOT NULL DEFAULT 1");                  // a test account from before e-mail existed counts as verified until it is wiped
    add("avatar", "TEXT NOT NULL DEFAULT ''");
    add("avatar_ver", "INTEGER NOT NULL DEFAULT 0");
    add("pid", "TEXT");
    add("last_seen", "INTEGER NOT NULL DEFAULT 0");                    // when friends last saw this player visible (ms); never moved while Invisible
    add("skel", "TEXT");
    add("fails", "INTEGER NOT NULL DEFAULT 0");
    add("locked_until", "INTEGER NOT NULL DEFAULT 0");
    add("name_changed", "INTEGER NOT NULL DEFAULT 0");
    for (const s of [
      `CREATE UNIQUE INDEX IF NOT EXISTS accounts_email ON accounts(email_key) WHERE email_key IS NOT NULL`,
      `CREATE INDEX IF NOT EXISTS accounts_skel ON accounts(skel)`,
      `CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, account TEXT NOT NULL, hash TEXT NOT NULL UNIQUE, refresh_hash TEXT,
         device TEXT NOT NULL, created INTEGER NOT NULL, last_seen INTEGER NOT NULL, kind TEXT NOT NULL)`,
      `CREATE INDEX IF NOT EXISTS sessions_account ON sessions(account)`,
      `CREATE TABLE IF NOT EXISTS tokens (hash TEXT PRIMARY KEY, account TEXT NOT NULL, kind TEXT NOT NULL, data TEXT, expires INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0)`,
      `CREATE TABLE IF NOT EXISTS codes (hash TEXT PRIMARY KEY, account TEXT NOT NULL, challenge TEXT NOT NULL, redirect TEXT NOT NULL, expires INTEGER NOT NULL)`,
      `CREATE TABLE IF NOT EXISTS avatars (account TEXT PRIMARY KEY, bytes BLOB NOT NULL)`,
      `CREATE TABLE IF NOT EXISTS cloud_sync (account TEXT PRIMARY KEY, revision INTEGER NOT NULL, updated INTEGER NOT NULL, body TEXT NOT NULL)`,
      `CREATE TABLE IF NOT EXISTS mail_daily (day INTEGER PRIMARY KEY, n INTEGER NOT NULL)`,
      `CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, to_addr TEXT, subject TEXT, body TEXT, created INTEGER)`,
    ]) this.sql.exec(s);
  };

  /** Accounts from before these two columns existed. */
  P.accountsRepair = function () {
    for (const r of this.sql.exec("SELECT id, name FROM accounts WHERE skel IS NULL OR pid IS NULL").toArray()) {
      this.sql.exec("UPDATE accounts SET skel = ?, pid = COALESCE(pid, ?) WHERE id = ?", skeleton(r.name), randomToken(9), r.id);
    }
  };

  // ── who is asking ─────────────────────────────────────────────────────────────────────────────
  P.intOk = function (request) {
    const key = this.env.INTERNAL_KEY;
    return !!key && timingSafeEqual(request.headers.get("x-int") || "", key);
  };

  P.tokenOf = function (request) {
    const h = request.headers.get("authorization") || "";
    if (h.startsWith("Bearer ")) return { token: h.slice(7), cookie: false };
    const m = /(?:^|;\s*)octobot_session=([A-Za-z0-9_-]{20,64})/.exec(request.headers.get("cookie") || "");
    return m ? { token: m[1], cookie: true } : { token: "", cookie: false };
  };

  /** The signed-in account for a request (session token as a Bearer header or as the cookie), or null. */
  P.account = async function (request) {
    const { token, cookie } = this.tokenOf(request);
    if (!token) return null;
    const hash = await sha256hex(token);
    const now = Date.now();
    const s = this.q(`SELECT s.id AS sid, s.last_seen, a.id, a.name, a.verified FROM sessions s JOIN accounts a ON a.id = s.account WHERE s.hash = ?`, hash)[0];
    if (s) {
      if (now - s.last_seen > SESSION_DAYS * DAY) { this.q("DELETE FROM sessions WHERE id = ?", s.sid); return null; }
      if (now - s.last_seen > HOUR) this.q("UPDATE sessions SET last_seen = ? WHERE id = ?", now, s.sid);   // at most one write an hour
      return { id: s.id, name: s.name, verified: !!s.verified, sid: s.sid, cookie };
    }
    const r = this.q("SELECT id, name, verified FROM accounts WHERE session_hash = ?", hash)[0];   // a test account from before sign-in existed
    return r ? { id: r.id, name: r.name, verified: !!r.verified, sid: "legacy", cookie } : null;
  };

  P.csrfOk = function (request, me) {
    return !me.cookie || request.method === "GET" || request.headers.get("x-requested-with") === "octobot";
  };

  P.publicOrigin = function (request) { return (this.env.PUBLIC_ORIGIN || new URL(request.url).origin).replace(/\/$/, ""); };

  // ── sessions and tokens ──────────────────────────────────────────────────────────────────────────
  P.newSession = async function (accountId, device, kind, withRefresh) {
    const token = randomToken(32), refresh = withRefresh ? randomToken(32) : null;
    const now = Date.now();
    this.q("INSERT INTO sessions (id, account, hash, refresh_hash, device, created, last_seen, kind) VALUES (?,?,?,?,?,?,?,?)",
      randomToken(8), accountId, await sha256hex(token), refresh ? await sha256hex(refresh) : null, String(device).slice(0, 40), now, now, kind);
    const mine = this.q("SELECT id FROM sessions WHERE account = ? ORDER BY last_seen DESC", accountId);
    for (const old of mine.slice(25)) this.q("DELETE FROM sessions WHERE id = ?", old.id);    // at most 25 live sessions an account
    return { token, refresh };
  };

  P.makeToken = async function (accountId, kind, data = "") {
    const raw = randomToken(32);
    this.q("DELETE FROM tokens WHERE account = ? AND kind = ?", accountId, kind);              // a newer link replaces the older one
    this.q("INSERT INTO tokens (hash, account, kind, data, expires) VALUES (?,?,?,?,?)", await sha256hex(raw), accountId, kind, data, Date.now() + (Number(this.env.TEST_TOKEN_TTL_MS) || TTL[kind]));
    return raw;
  };

  /** Consume a single-use token: {row} when good, {state: "used"|"expired"|"unknown"} otherwise. */
  P.useToken = async function (raw, kind) {
    const row = this.q("SELECT * FROM tokens WHERE hash = ? AND kind = ?", await sha256hex(String(raw || "")), kind)[0];
    if (!row) return { state: "unknown" };
    if (row.used) return { state: "used" };
    if (row.expires < Date.now()) return { state: "expired" };
    this.q("UPDATE tokens SET used = 1 WHERE hash = ?", row.hash);
    return { row };
  };

  P.revokeSessions = function (accountId, exceptId = "") {
    for (const s of this.q("SELECT id FROM sessions WHERE account = ? AND id != ?", accountId, exceptId)) this.q("DELETE FROM sessions WHERE id = ?", s.id);
    if (!exceptId) this.q("UPDATE accounts SET session_hash = '' WHERE id = ?", accountId);
    this.kickSession(accountId, exceptId);
  };

  P.kickSession = function (accountId, exceptId = "") {
    for (const ws of this.ctx.getWebSockets(accountId)) {
      const att = ws.deserializeAttachment() || {};
      if (exceptId && att.s === exceptId) continue;
      ws.serializeAttachment({ ...att, gone: true });
      this.send(ws, { t: "bye", reason: "signed out" });
      try { ws.close(1000, "signed out"); } catch { /* closing */ }
    }
    this.broadcast(accountId);
  };

  P.mailLink = function (request, path, token) { return `${this.publicOrigin(request)}${path}?token=${encodeURIComponent(token)}`; };

  P.sendVerification = async function (request, acct, signup = false) {
    const raw = await this.makeToken(acct.id, "verify");
    return sendMail(this.env, this, buttonMail({
      to: acct.email, subject: "Verify your OctoBot account", heading: "Verify your email address",
      intro: `Hi ${acct.name}, welcome to OctoBot. Confirm this address to activate your account and use friends in EqUpdater.`,
      button: "Verify email address", url: this.mailLink(request, "/verify", raw),
      outro: "This link works once and expires in 24 hours. If you did not create an account, ignore this message and nothing will happen.",
    }), { signup });
  };

  P.gate = function (ip, key, limit, windowMs) { return this.limiter.hit(key + ":" + ip, limit, windowMs); };

  // ── the internal door the edge Worker uses ────────────────────────────────────────────────────────
  /** {id, pw, locked} for a sign-in name or e-mail, or for the session in `session`: what the edge needs to check a password. */
  P.intCred = async function (body) {
    let row;
    if (body.session) {
      const s = this.q("SELECT account FROM sessions WHERE hash = ?", await sha256hex(String(body.session)))[0];
      row = s && this.q("SELECT id, pw, locked_until FROM accounts WHERE id = ?", s.account)[0];
    } else {
      const ident = String(body.ident || "").trim().toLowerCase();
      row = this.q("SELECT id, pw, locked_until FROM accounts WHERE (key = ? OR email_key = ?) AND pw != ''", ident, ident)[0];
    }
    return json(200, row ? { id: row.id, pw: row.pw, locked: row.locked_until > Date.now() } : {});
  };

  P.recordFailure = function (accountId) {
    if (!accountId) return;
    const r = this.q("UPDATE accounts SET fails = fails + 1 WHERE id = ? RETURNING fails", accountId)[0];
    if (r && r.fails >= LOCK_AFTER) this.q("UPDATE accounts SET locked_until = ?, fails = 0 WHERE id = ?", Date.now() + LOCK_MS, accountId);
  };

  // ── registration, verification, sign-in ───────────────────────────────────────────────────────────
  P.authRegister = async function (request, body, ip) {
    const name = body.username, email = typeof body.email === "string" ? body.email.trim() : "";
    if (typeof name !== "string" || !NAME_RE.test(name)) return json(400, { error: "A username is 3 to 20 letters, numbers, dashes or underscores." });
    if (RESERVED_NAMES.has(name.toLowerCase())) return json(409, { error: "That username is not available." });
    if (!validEmail(email)) return json(400, { error: "Enter a valid email address." });
    if (typeof body.pwHash !== "string") return json(400, { error: "Enter a password." });
    if (!this.gate(ip, "reg", this.cfg.regPerIp, HOUR)) return json(429, { error: "Too many attempts from here. Try again later." });
    // When the mail budget for sign-ups is spent, every address gets this same answer, so it still says nothing about who is known.
    const full = mailLimit(this.env, this, true);
    const later = " Register again with the same address later, or use Forgot password: that activates the account too.";
    const ok = full
      ? { ok: true, emailSent: false, reason: full, message: "No verification email can be sent right now. " + LIMIT_TEXT[full] + later }
      : { ok: true, emailSent: true, message: "Check your email for the verification link." };
    // An address that already has an account never gets a second one, and the answer never says whether it was known. If that
    // account was never verified (the first email did not arrive, or expired), this is how its owner recovers: a fresh link goes
    // to the address on file. The password is NOT changed (anyone can type an address); "Forgot password" sets one.
    const known = this.q("SELECT id, name, email, verified FROM accounts WHERE email_key = ?", email.toLowerCase())[0];
    if (known) {
      if (!known.verified && this.gate(known.id, "regresend", 3, HOUR)) await this.sendVerification(request, known);
      return json(200, ok);
    }
    if (this.q("SELECT COUNT(*) AS n FROM accounts")[0].n >= this.cfg.accounts) return json(503, { error: `Registration is full: the limit of ${this.cfg.accounts} accounts has been reached. Existing accounts work as usual.`, reason: "accounts_full" });
    const key = name.toLowerCase(), skel = skeleton(name);
    if (this.q("SELECT 1 FROM accounts WHERE key = ?", key).length) return json(409, { error: "That username is taken." });
    if (this.q("SELECT 1 FROM accounts WHERE skel = ?", skel).length) return json(409, { error: "That username is too similar to an existing one." });
    const id = crypto.randomUUID();
    this.q(`INSERT INTO accounts (id, name, key, session_hash, recovery_hash, created, last_day, email, email_key, pw, verified, pid, skel)
            VALUES (?,?,?,'','',?,?,?,?,?,0,?,?)`, id, name, key, Date.now(), this.today(), email, email.toLowerCase(), body.pwHash, randomToken(9), skel);
    const sent = await this.sendVerification(request, { id, name, email }, true);
    if (sent.ok || full) return json(200, ok);
    // The account exists (so nothing is lost and the address is not blocked), but the page must not say "check your email".
    return json(200, { ok: true, emailSent: false, reason: sent.reason || "", message: "Your account was created, but the verification email could not be sent: " + (sent.error || "unknown reason") + " Sign in and use Resend on the account page, or register again with the same address later." });
  };

  P.authVerify = async function (request) {
    const raw = new URL(request.url).searchParams.get("token");
    const v = await this.useToken(raw, "verify");
    if (v.row) { this.q("UPDATE accounts SET verified = 1 WHERE id = ?", v.row.account); return pages.notice(200, "Email verified. Your account is now active.", "ok"); }
    const w = await this.useToken(raw, "email");                      // the same link style confirms a new address
    if (w.row) {
      const email = w.row.data;
      if (this.q("SELECT 1 FROM accounts WHERE email_key = ? AND id != ?", email.toLowerCase(), w.row.account).length) return pages.notice(409, "That email address is already in use.", "bad");
      this.q("UPDATE accounts SET email = ?, email_key = ?, verified = 1 WHERE id = ?", email, email.toLowerCase(), w.row.account);
      return pages.notice(200, "Email address confirmed. Your account now uses it.", "ok");
    }
    const state = v.state === "used" || w.state === "used" ? "used" : v.state === "expired" || w.state === "expired" ? "expired" : "unknown";
    return pages.notice(400, state === "used" ? "This link has already been used." : state === "expired" ? "This link has expired. Request a new one from your account page." : "This link is not valid.", "bad");
  };

  P.authLogin = async function (request, body, ip) {
    if (!this.gate(ip, "login", 30, 600000)) return json(429, { error: "Too many attempts from here. Try again in a few minutes." }, { "retry-after": "60" });
    const id = request.headers.get("x-pw-ok") || "";
    if (!id) {
      const row = this.q("SELECT id FROM accounts WHERE key = ? OR email_key = ?", String(body.ident || "").toLowerCase(), String(body.ident || "").toLowerCase())[0];
      if (row) this.recordFailure(row.id);
      return json(401, { error: genericAuth });
    }
    const a = this.q("SELECT id, name, verified, locked_until FROM accounts WHERE id = ?", id)[0];
    if (!a || a.locked_until > Date.now()) return json(401, { error: genericAuth });
    this.q("UPDATE accounts SET fails = 0 WHERE id = ?", id);
    const { token } = await this.newSession(id, "Web browser", "web", false);
    return json(200, { username: a.name, verified: !!a.verified }, { "set-cookie": this.cookie(token, request) });
  };

  P.cookie = function (token, request, clear = false) {
    const secure = new URL(request.url).protocol === "https:" ? "; Secure" : "";
    return `${COOKIE}=${clear ? "" : token}; HttpOnly; SameSite=Strict; Path=/${secure}; Max-Age=${clear ? 0 : SESSION_DAYS * 86400}`;
  };

  P.authLogout = async function (request, me) {
    this.q("DELETE FROM sessions WHERE id = ?", me.sid);
    this.kickSession(me.id, "");
    return json(204, undefined, { "set-cookie": this.cookie("", request, true) });
  };

  P.authResend = async function (request, me, ip) {
    if (!this.gate(me.id, "resend", 3, HOUR) || !this.gate(me.id, "resendday", 10, DAY)) return json(429, { error: "Too many emails. Try again later." });
    const a = this.q("SELECT id, name, email, verified FROM accounts WHERE id = ?", me.id)[0];
    if (!a || a.verified || !a.email) return json(200, { ok: true });
    const sent = await this.sendVerification(request, a);
    return sent.ok ? json(200, { ok: true }) : json(503, { error: sent.error });
  };

  P.authForgot = async function (request, body, ip) {
    const generic = json(200, { ok: true, message: "If that address has an account, a reset link is on its way." });
    const email = String(body.email || "").trim().toLowerCase();
    if (!validEmail(email)) return generic;
    if (!this.gate(ip, "forgot", 10, HOUR) || !this.gate(email, "forgotaddr", 3, HOUR)) return generic;
    const full = mailLimit(this.env, this);                          // said to everybody, before the address is looked up
    if (full) return json(503, { error: LIMIT_TEXT[full], message: LIMIT_TEXT[full], reason: full });
    const a = this.q("SELECT id, name, email FROM accounts WHERE email_key = ?", email)[0];
    if (a) {
      const raw = await this.makeToken(a.id, "reset");
      await sendMail(this.env, this, buttonMail({
        to: a.email, subject: "Reset your OctoBot password", heading: "Reset your password",
        intro: `Hi ${a.name}, use the button to choose a new password. Everywhere you are signed in will be signed out.`,
        button: "Reset password", url: this.mailLink(request, "/account/reset", raw),
        outro: "This link works once and expires in one hour. If you did not ask for it, you can ignore this message: your password has not changed.",
      }));
    }
    return generic;
  };

  P.authReset = async function (body) {
    if (typeof body.pwHash !== "string") return json(400, { error: "Enter a password." });
    const v = await this.useToken(body.token, "reset");
    if (!v.row) return json(400, { error: v.state === "used" ? "This link has already been used." : v.state === "expired" ? "This link has expired. Ask for a new one." : "This link is not valid." });
    this.q("UPDATE accounts SET pw = ?, fails = 0, locked_until = 0, verified = 1 WHERE id = ?", body.pwHash, v.row.account);   // reaching this address proves it
    this.revokeSessions(v.row.account);
    return json(200, { ok: true });
  };

  // ── the account itself ───────────────────────────────────────────────────────────────────────────
  P.avatarRef = function (r) {
    if (!r.avatar) return "";
    return r.avatar === "upload" ? `u:${r.pid}.${r.avatar_ver}` : r.avatar;
  };

  P.accountView = function (me) {
    const a = this.q("SELECT name, email, verified, avatar, avatar_ver, pid, created FROM accounts WHERE id = ?", me.id)[0];
    return json(200, { username: a.name, email: a.email || "", verified: !!a.verified, avatar: this.avatarRef(a), created: a.created, sessions: this.q("SELECT COUNT(*) AS n FROM sessions WHERE account = ?", me.id)[0].n });
  };

  P.setUsername = function (me, name) {
    if (typeof name !== "string" || !NAME_RE.test(name) || RESERVED_NAMES.has(name.toLowerCase())) return json(400, { error: "A username is 3 to 20 letters, numbers, dashes or underscores." });
    if (!this.gate(me.id, "rename", 3, DAY)) return json(429, { error: "You can change your username three times a day." });
    const key = name.toLowerCase(), skel = skeleton(name);
    if (this.q("SELECT 1 FROM accounts WHERE key = ? AND id != ?", key, me.id).length) return json(409, { error: "That username is taken." });
    if (this.q("SELECT 1 FROM accounts WHERE skel = ? AND id != ?", skel, me.id).length && skeleton(me.name) !== skel) return json(409, { error: "That username is too similar to an existing one." });
    this.q("UPDATE accounts SET name = ?, key = ?, skel = ? WHERE id = ?", name, key, skel, me.id);
    for (const ws of this.ctx.getWebSockets(me.id)) { const att = ws.deserializeAttachment() || {}; ws.serializeAttachment({ ...att, n: name }); }
    const others = this.q("SELECT owner FROM friends WHERE friend = ? UNION SELECT from_id FROM requests WHERE to_id = ? UNION SELECT to_id FROM requests WHERE from_id = ?", me.id, me.id, me.id).map((r) => r.owner || r.from_id || r.to_id);
    this.pushSocial(me.id, ...others);                                  // friends see the new name at once; ids, friendships and favourites are untouched
    return json(200, { username: name });
  };

  P.setPassword = async function (request, me, body) {
    if (request.headers.get("x-pw-ok") !== me.id) return json(403, { error: "The current password is wrong." });
    if (typeof body.pwHash !== "string") return json(400, { error: "Enter a new password." });
    this.q("UPDATE accounts SET pw = ? WHERE id = ?", body.pwHash, me.id);
    this.revokeSessions(me.id, me.sid);                                 // every other device must sign in again
    return json(200, { ok: true });
  };

  P.setEmail = async function (request, me, body, ip) {
    if (request.headers.get("x-pw-ok") !== me.id) return json(403, { error: "The current password is wrong." });
    const email = String(body.email || "").trim();
    if (!validEmail(email)) return json(400, { error: "Enter a valid email address." });
    if (!this.gate(me.id, "emailchg", 3, DAY)) return json(429, { error: "Too many changes today. Try again tomorrow." });
    if (this.q("SELECT 1 FROM accounts WHERE email_key = ? AND id != ?", email.toLowerCase(), me.id).length) return json(409, { error: "That email address is already in use." });
    const raw = await this.makeToken(me.id, "email", email);
    const sent = await sendMail(this.env, this, buttonMail({
      to: email, subject: "Confirm your new OctoBot email address", heading: "Confirm your new email address",
      intro: `Hi ${me.name}, confirm this address to use it for your OctoBot account. Until you do, your account keeps its current address.`,
      button: "Confirm email address", url: this.mailLink(request, "/verify", raw),
      outro: "This link works once and expires in 24 hours. If you did not ask for this, ignore this message.",
    }));
    return sent.ok ? json(200, { ok: true, message: "Check the new address for a confirmation link." }) : json(503, { error: sent.error });
  };

  P.setAvatar = async function (request, me) {
    if (!this.gate(me.id, "avatar", 60, DAY)) return json(429, { error: "Too many picture changes today." });
    const type = request.headers.get("content-type") || "";
    if (type.startsWith("application/json")) {
      const body = JSON.parse(await request.text() || "{}");
      if (body.preset === "") { this.q("UPDATE accounts SET avatar = '', avatar_ver = avatar_ver + 1 WHERE id = ?", me.id); this.q("DELETE FROM avatars WHERE account = ?", me.id); }
      else if (typeof body.preset === "string" && PRESETS.includes(body.preset)) this.q("UPDATE accounts SET avatar = ?, avatar_ver = avatar_ver + 1 WHERE id = ?", "preset:" + body.preset, me.id);
      else return json(400, { error: "Pick one of the pictures offered." });
    } else if (type === "image/png") {
      if (!this.gate(me.id, "avatarup", 10, DAY)) return json(429, { error: "Too many uploads today." });
      const buf = new Uint8Array(await request.arrayBuffer());
      const clean = await cleanAvatar(buf);                              // only a verified 256x256 PNG is kept; the upload itself is discarded
      if (clean.error) return json(400, { error: clean.error });
      this.q("INSERT INTO avatars (account, bytes) VALUES (?, ?) ON CONFLICT(account) DO UPDATE SET bytes = excluded.bytes", me.id, clean.bytes.buffer.slice(clean.bytes.byteOffset, clean.bytes.byteOffset + clean.bytes.length));
      this.q("UPDATE accounts SET avatar = 'upload', avatar_ver = avatar_ver + 1 WHERE id = ?", me.id);
    } else return json(415, { error: "Send a PNG picture or choose a preset." });
    const friends = this.q("SELECT owner FROM friends WHERE friend = ?", me.id).map((r) => r.owner);
    this.pushSocial(me.id, ...friends);                                  // the new picture reaches every friend's sidebar at once
    this.pushSelf(me.id, this.publicOrigin(request));                    // ... and the account's own launcher
    const a = this.q("SELECT avatar, avatar_ver, pid FROM accounts WHERE id = ?", me.id)[0];
    return json(200, { avatar: this.avatarRef(a) });
  };

  P.avatarImage = function (path) {
    const m = /^\/v1\/avatar\/([A-Za-z0-9_-]{6,16})\/(\d{1,9})$/.exec(path);
    const row = m && this.q("SELECT v.bytes FROM avatars v JOIN accounts a ON a.id = v.account WHERE a.pid = ? AND a.avatar = 'upload' AND a.avatar_ver = ?", m[1], Number(m[2]))[0];
    if (!row) return json(404, { error: "no picture" });
    return new Response(row.bytes, { headers: { "content-type": "image/png", "cache-control": "public, max-age=31536000, immutable", "x-content-type-options": "nosniff", "content-security-policy": "default-src 'none'" } });
  };

  P.listSessions = function (me) {
    return json(200, { sessions: this.q("SELECT id, device, created, last_seen FROM sessions WHERE account = ? ORDER BY last_seen DESC", me.id).map((s) => ({ ...s, current: s.id === me.sid })) });
  };

  P.revokeOne = function (me, id) {
    const n = this.q("DELETE FROM sessions WHERE id = ? AND account = ? RETURNING 1", id, me.id).length;
    if (n) this.kickSession(me.id, me.sid);                              // closes the live connection of any other device
    return json(n ? 204 : 404);
  };

  P.deleteAccount = async function (request, me) {
    if (request.headers.get("x-pw-ok") !== me.id) return json(403, { error: "The password is wrong." });
    const friends = this.q("SELECT owner FROM friends WHERE friend = ? UNION SELECT from_id FROM requests WHERE to_id = ? UNION SELECT to_id FROM requests WHERE from_id = ?", me.id, me.id, me.id).map((r) => r.owner || r.from_id || r.to_id);
    this.kickSession(me.id);
    for (const t of ACCOUNT_TABLES) this.q(`DELETE FROM ${t} WHERE account = ?`, me.id);
    this.q("DELETE FROM friends WHERE owner = ? OR friend = ?", me.id, me.id);
    this.q("DELETE FROM requests WHERE from_id = ? OR to_id = ?", me.id, me.id);
    this.q("DELETE FROM messages WHERE from_id = ? OR to_id = ?", me.id, me.id);
    this.q("DELETE FROM accounts WHERE id = ?", me.id);
    this.pushSocial(...friends);
    return json(204, undefined, { "set-cookie": this.cookie("", request, true) });
  };

  // ── sign-in for EqUpdater: authorization code + PKCE ───────────────────────────────────────────────
  P.oauthCheck = function (p) {
    const re = CLIENTS[p.client_id];
    if (!re || !re.test(String(p.redirect_uri || ""))) return "This sign-in request is not valid.";
    if (p.code_challenge_method !== "S256" || !/^[A-Za-z0-9_-]{43}$/.test(String(p.code_challenge || ""))) return "This sign-in request is not valid.";
    return "";
  };

  P.oauthIssue = async function (accountId, p) {
    const code = randomToken(32);
    this.q("INSERT INTO codes (hash, account, challenge, redirect, expires) VALUES (?,?,?,?,?)", await sha256hex(code), accountId, p.code_challenge, p.redirect_uri, Date.now() + TTL.code);
    const u = new URL(p.redirect_uri);
    u.searchParams.set("code", code);
    if (p.state) u.searchParams.set("state", String(p.state).slice(0, 200));
    return json(200, { redirect: u.toString() });
  };

  /** Password sign-in from the authorize page (the edge already checked the password) or "continue as" with the web session. */
  P.oauthLogin = async function (request, body, ip, me) {
    const bad = this.oauthCheck(body);
    if (bad) return json(400, { error: bad });
    if (me && body.approve) return this.oauthIssue(me.id, body);
    if (!this.gate(ip, "login", 30, 600000)) return json(429, { error: "Too many attempts from here. Try again in a few minutes." });
    const id = request.headers.get("x-pw-ok") || "";
    if (!id) {
      const row = this.q("SELECT id FROM accounts WHERE key = ? OR email_key = ?", String(body.ident || "").toLowerCase(), String(body.ident || "").toLowerCase())[0];
      if (row) this.recordFailure(row.id);
      return json(401, { error: genericAuth });
    }
    const a = this.q("SELECT locked_until FROM accounts WHERE id = ?", id)[0];
    if (!a || a.locked_until > Date.now()) return json(401, { error: genericAuth });
    this.q("UPDATE accounts SET fails = 0 WHERE id = ?", id);
    return this.oauthIssue(id, body);
  };

  P.oauthToken = async function (form) {
    const bad = (error) => json(400, { error });
    if (form.grant_type === "authorization_code") {
      const row = this.q("SELECT * FROM codes WHERE hash = ?", await sha256hex(String(form.code || "")))[0];
      if (row) this.q("DELETE FROM codes WHERE hash = ?", row.hash);                 // one use only, whatever happens next
      if (!row || row.expires < Date.now() || row.redirect !== form.redirect_uri) return bad("invalid_grant");
      const verifier = String(form.code_verifier || "");
      if (verifier.length < 43 || verifier.length > 128) return bad("invalid_grant");
      const challenge = (await sha256b64(verifier));
      if (!timingSafeEqual(challenge, row.challenge)) return bad("invalid_grant");
      const { token, refresh } = await this.newSession(row.account, "EqUpdater", "app", true);
      return json(200, { access_token: token, refresh_token: refresh, token_type: "Bearer", expires_in: ACCESS_SECONDS });
    }
    if (form.grant_type === "refresh_token") {
      const rh = await sha256hex(String(form.refresh_token || ""));
      const s = this.q("SELECT id, account, last_seen FROM sessions WHERE refresh_hash = ?", rh)[0];
      if (!s || Date.now() - s.last_seen > SESSION_DAYS * DAY) return bad("invalid_grant");
      const token = randomToken(32), refresh = randomToken(32);               // both rotate; the old pair stops working
      this.q("UPDATE sessions SET hash = ?, refresh_hash = ?, last_seen = ? WHERE id = ?", await sha256hex(token), await sha256hex(refresh), Date.now(), s.id);
      return json(200, { access_token: token, refresh_token: refresh, token_type: "Bearer", expires_in: ACCESS_SECONDS });
    }
    return bad("unsupported_grant_type");
  };

  P.oauthRevoke = async function (form) {
    const h = await sha256hex(String(form.token || ""));
    const s = this.q("SELECT id, account FROM sessions WHERE hash = ? OR refresh_hash = ?", h, h)[0];
    if (s) { this.q("DELETE FROM sessions WHERE id = ?", s.id); this.kickSession(s.account); }
    return json(200, {});
  };

  /** The address of a picture reference, on this service's own origin. */
  P.pictureUrl = function (ref, origin) {
    if (ref.startsWith("preset:")) return `${origin}/avatars/${ref.slice(7)}.png`;
    if (ref.startsWith("u:")) { const [pid, ver] = ref.slice(2).split("."); return `${origin}/v1/avatar/${pid}/${ver}`; }
    return "";
  };

  P.userinfo = function (request, me) {
    const a = this.q("SELECT name, pid, verified, avatar, avatar_ver FROM accounts WHERE id = ?", me.id)[0];
    const ref = this.avatarRef(a);
    return json(200, { sub: a.pid, preferred_username: a.name, email_verified: !!a.verified, avatar: ref, picture: this.pictureUrl(ref, this.publicOrigin(request)) });
  };

  /** Tell the account's own connections what its picture is now (the launcher's account button follows it at once). */
  P.pushSelf = function (accountId, origin) {
    const a = this.q("SELECT avatar, avatar_ver, pid FROM accounts WHERE id = ?", accountId)[0];
    if (!a) return;
    const ref = this.avatarRef(a), msg = JSON.stringify({ t: "me", avatar: ref, picture: this.pictureUrl(ref, origin) });
    for (const w of this.live(accountId)) this.send(w, msg);
  };

  // ── routing ────────────────────────────────────────────────────────────────────────────────────────
  /** Account routes. Returns a Response, or null when the path is not an account path. */
  P.routeAccounts = async function (request, path, method, ip) {
    if (path === "/verify" && method === "GET") return this.authVerify(request);
    if (path.startsWith("/v1/avatar/") && method === "GET") return this.avatarImage(path);
    const isAcct = path.startsWith("/v1/auth/") || path.startsWith("/v1/account") || path.startsWith("/oauth/") || path === "/_int/cred";
    if (!isAcct) return null;
    if (!this.intOk(request)) return json(403, { error: "no" });
    const rawBody = ["PUT", "POST"].includes(method) && path !== "/v1/account/avatar";
    let body = {};
    if (rawBody) {
      const type = request.headers.get("content-type") || "";
      const text = await request.text();
      if (type.startsWith("application/x-www-form-urlencoded")) body = Object.fromEntries(new URLSearchParams(text));
      else { try { body = text ? JSON.parse(text) : {}; } catch { return json(400, { error: "bad request" }); } }
      if (!body || typeof body !== "object" || Array.isArray(body)) return json(400, { error: "bad request" });
    }
    if (path === "/_int/cred") return this.intCred(body);
    if (path === "/v1/auth/register" && method === "POST") return this.authRegister(request, body, ip);
    if (path === "/v1/auth/login" && method === "POST") return this.authLogin(request, body, ip);
    if (path === "/v1/auth/forgot" && method === "POST") return this.authForgot(request, body, ip);
    if (path === "/v1/auth/reset" && method === "POST") return this.authReset(body);
    if (path === "/oauth/token" && method === "POST") return this.oauthToken(body);
    if (path === "/oauth/revoke" && method === "POST") return this.oauthRevoke(body);
    const me = await this.account(request);
    if (path === "/oauth/login" && method === "POST") return this.oauthLogin(request, body, ip, me);
    if (!me) return json(401, { error: "sign in again" });
    if (!this.csrfOk(request, me)) return json(403, { error: "no" });
    if (path === "/oauth/userinfo" && method === "GET") return this.userinfo(request, me);
    if (path === "/v1/auth/logout" && method === "POST") return this.authLogout(request, me);
    if (path === "/v1/auth/resend" && method === "POST") return this.authResend(request, me, ip);
    if (path === "/v1/account" && method === "GET") return this.accountView(me);
    if (path === "/v1/account" && method === "DELETE") return this.deleteAccount(request, me);
    if (path === "/v1/account/username" && method === "PUT") return this.setUsername(me, body.username);
    if (path === "/v1/account/password" && method === "PUT") return this.setPassword(request, me, body);
    if (path === "/v1/account/email" && method === "PUT") return this.setEmail(request, me, body, ip);
    if (path === "/v1/account/avatar" && method === "PUT") return this.setAvatar(request, me);
    if (path === "/v1/account/sessions" && method === "GET") return this.listSessions(me);
    if (path.startsWith("/v1/account/sessions/") && method === "DELETE") return this.revokeOne(me, decodeURIComponent(path.slice("/v1/account/sessions/".length)));
    return json(404, { error: "not found" });
  };

  /** The mail setup (mode, whether a key is present, sender, today's count): for the operator, behind the admin key. */
  P.adminMail = async function (request) {
    const h = request.headers.get("authorization") || "";
    const token = h.startsWith("Bearer ") ? h.slice(7) : "";
    const want = this.env.ADMIN_KEY_HASH;
    if (!want || !token || !timingSafeEqual(await sha256hex(token), want)) return json(404, { error: "not found" });
    const sent = (this.q("SELECT n FROM mail_daily WHERE day = ?", this.today())[0] || {}).n || 0;
    return json(200, mailStatus(this.env, sent, this.mailSent30Days()));
  };

  P.mailSent30Days = function () { return (this.q("SELECT SUM(n) AS total FROM mail_daily WHERE day > ?", this.today() - 30)[0] || {}).total || 0; };

  P.adminOutbox = async function (request) {
    const h = request.headers.get("authorization") || "";
    const token = h.startsWith("Bearer ") ? h.slice(7) : "";
    const want = this.env.ADMIN_KEY_HASH;
    if (this.env.TEST_OUTBOX !== "1" || !want || !token || !timingSafeEqual(await sha256hex(token), want)) return json(404, { error: "not found" });
    return json(200, { mail: this.q("SELECT id, to_addr AS \"to\", subject, body FROM outbox ORDER BY id DESC LIMIT 50") });
  };
}

async function sha256b64(text) {
  const buf = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
  let s = "";
  for (const b of buf) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
