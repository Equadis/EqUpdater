// One SQLite-backed Durable Object holds everything: accounts, friendships, and every live WebSocket.
//
// Why one object: presence fan-out ("tell this player's friends") is then an in-process loop over sockets, with
// no extra requests; the test environment is a few hundred players at most, far below one object's capacity
// (~1,000 requests per second). Why SQLite storage: accounts and friendships are rows, reads and writes are
// metered per row, and it is available on the Workers Free plan.
//
// Presence is NOT stored. It lives in each socket's serialized attachment, so it survives hibernation for free,
// costs no storage writes, and a socket that is gone is by definition offline. While every socket is idle the
// object hibernates: heartbeats ("ping") are answered by the runtime without waking it (setWebSocketAutoResponse).
// An alarm every ALARM_S seconds (only while sockets exist) drops sockets that have been silent past the TTL.
import { DurableObject } from "cloudflare:workers";
import { installAccounts } from "./accounts.js";
import { installBackup } from "./backup.js";
import { installSync } from "./sync.js";
import {
  Limiter, INBOX_BATCH, MAX_BODY, MAX_FRAME, MAX_FRIENDS, MAX_REQUESTS, MAX_STATE, MAX_TEXT, MAX_WAITING, MESSAGE_DAYS, NAME_RE,
  bucket, cleanState, estimate, json, randomToken, sha256hex, shown, skeleton, timingSafeEqual,
} from "./logic.js";

const DAY = 86400000;
const KEEP_DAYS = 35;
const REPAIRED = 1;                     // raise this when a one-time repair is added to repair()

export class SocialHub extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.limiter = new Limiter();
    this.buckets = new Map();           // account id -> message token bucket (memory only)
    this.dirty = 0;
    this.c = this.fresh();
    this.dayHttp = 0;                   // today's request total, kept apart from the counters because those are flushed and reset
    this.cfg = {
      ttl: Number(env.PRESENCE_TTL_S || 100) * 1000,
      alarm: Number(env.ALARM_S || 45) * 1000,
      cap: Number(env.DAILY_REQUEST_CAP || 40000),
      accounts: Number(env.MAX_ACCOUNTS || 500),
      conns: Number(env.MAX_CONNECTIONS || 400),
      regPerIp: Number(env.REGISTER_PER_IP_HOUR || 20),
      wsPerAccount: Number(env.WS_PER_ACCOUNT_10MIN || 40),
      friendAdds: Number(env.FRIEND_ADDS_HOUR || 120),
      messages: Number(env.MESSAGES_PER_MINUTE || 30),
    };
    ctx.blockConcurrencyWhile(async () => {
      this.migrate();
      this.dayHttp = (this.sql.exec("SELECT http FROM daily WHERE day = ?", this.today()).toArray()[0] || {}).http || 0;
    });
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  fresh() { return { day: this.today(), http: 0, errors: 0, ws_connects: 0, ws_in: 0, ws_out: 0, alarms: 0, rows_read: 0, rows_written: 0, peak_conn: 0, peak_game: 0 }; }
  today() { return Math.floor(Date.now() / DAY); }

  migrate() {
    for (const s of [
      `CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE,
         session_hash TEXT NOT NULL, recovery_hash TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL, last_day INTEGER NOT NULL)`,
      `CREATE INDEX IF NOT EXISTS accounts_session ON accounts(session_hash)`,
      `CREATE TABLE IF NOT EXISTS friends (owner TEXT NOT NULL, friend TEXT NOT NULL, favourite INTEGER NOT NULL DEFAULT 0,
         PRIMARY KEY (owner, friend))`,
      `CREATE INDEX IF NOT EXISTS friends_friend ON friends(friend)`,
      `CREATE TABLE IF NOT EXISTS requests (from_id TEXT NOT NULL, to_id TEXT NOT NULL, created INTEGER NOT NULL,
         PRIMARY KEY (from_id, to_id))`,
      `CREATE INDEX IF NOT EXISTS requests_to ON requests(to_id)`,
      // Messages wait here only until the friend's launcher has taken them. Never part of a backup.
      `CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, from_id TEXT NOT NULL, to_id TEXT NOT NULL,
         body TEXT NOT NULL, ts INTEGER NOT NULL)`,
      `CREATE INDEX IF NOT EXISTS messages_to ON messages(to_id, id)`,
      `CREATE TABLE IF NOT EXISTS daily (day INTEGER PRIMARY KEY, http INTEGER, errors INTEGER, ws_connects INTEGER,
         ws_in INTEGER, ws_out INTEGER, alarms INTEGER, rows_read INTEGER, rows_written INTEGER, peak_conn INTEGER, peak_game INTEGER)`,
    ]) this.sql.exec(s);
    this.sql.exec("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v INTEGER NOT NULL)");
    this.accountsMigrate();
    this.repair();
  }

  /** Fixes for rows written by earlier versions. They read whole tables and the object starts again after every pause in traffic
   *  (up to thousands of times a day), so they run once, and again only after a restore (which can put old rows back). */
  repair() {
    if ((this.sql.exec("SELECT v FROM meta WHERE k = 'repaired'").toArray()[0] || {}).v === REPAIRED) return;
    this.accountsRepair();
    // Protocol v4: a friendship is mutual. A one-way row from an earlier test version is not one: it becomes a pending
    // request from its owner, which the other side may accept.
    this.sql.exec(`INSERT OR IGNORE INTO requests (from_id, to_id, created) SELECT owner, friend, ? FROM friends f
                   WHERE NOT EXISTS (SELECT 1 FROM friends g WHERE g.owner = f.friend AND g.friend = f.owner)`, Date.now());
    this.sql.exec(`DELETE FROM friends WHERE NOT EXISTS (SELECT 1 FROM friends g WHERE g.owner = friends.friend AND g.friend = friends.owner)`);
    this.sql.exec("INSERT OR REPLACE INTO meta (k, v) VALUES ('repaired', ?)", REPAIRED);
  }

  /** Run SQL, count the rows it touched (the unit of storage billing), return the rows. */
  q(query, ...b) {
    const cur = this.sql.exec(query, ...b);
    const rows = cur.toArray();
    this.c.rows_read += cur.rowsRead || 0;
    this.c.rows_written += cur.rowsWritten || 0;
    return rows;
  }

  // ── metrics (private, aggregate, no per-person history) ─────────────────────────────────────
  roll() {
    if (this.c.day !== this.today()) { this.flush(); this.c = this.fresh(); this.dayHttp = 0; }
  }

  flush() {
    const c = this.c;
    if (!this.dirty) return;
    this.sql.exec(
      `INSERT INTO daily VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(day) DO UPDATE SET http=http+excluded.http,
         errors=errors+excluded.errors, ws_connects=ws_connects+excluded.ws_connects, ws_in=ws_in+excluded.ws_in,
         ws_out=ws_out+excluded.ws_out, alarms=alarms+excluded.alarms, rows_read=rows_read+excluded.rows_read,
         rows_written=rows_written+excluded.rows_written, peak_conn=MAX(peak_conn, excluded.peak_conn),
         peak_game=MAX(peak_game, excluded.peak_game)`,
      c.day, c.http, c.errors, c.ws_connects, c.ws_in, c.ws_out, c.alarms, c.rows_read, c.rows_written, c.peak_conn, c.peak_game);
    this.sql.exec("DELETE FROM daily WHERE day < ?", c.day - KEEP_DAYS);
    for (const k of ["http", "errors", "ws_connects", "ws_in", "ws_out", "alarms", "rows_read", "rows_written"]) c[k] = 0;
    this.dirty = 0;
  }

  count(k, n = 1) {
    this.roll();
    this.c[k] += n;
    this.dirty += n;
    if (k === "http") this.dayHttp += n;
    if (k === "http" && this.dirty >= 200) this.flush();
  }

  // ── HTTP ─────────────────────────────────────────────────────────────────────────────────────────
  async fetch(request) {
    this.roll();
    const url = new URL(request.url);
    const path = url.pathname, method = request.method;
    this.count("http");
    const res = await this.route(request, path, method).catch((e) => {
      this.count("errors");
      // The route's first two segments and the error, with anything like an address removed: never a name, token or body.
      console.log(JSON.stringify({ server: "error", route: path.split("/").slice(0, 3).join("/"), method, name: String(e && e.name), message: String((e && e.message) || "").replace(/\S+@\S+/g, "<address>").slice(0, 160) }));
      return json(500, { error: "server error" });
    });
    if (res.status >= 400) this.count("errors");
    return res;
  }

  async body(request) {
    const len = Number(request.headers.get("content-length") || 0);
    if (len > MAX_BODY) throw new Error("too large");
    const text = await request.text();
    if (text.length > MAX_BODY) throw new Error("too large");
    const obj = text ? JSON.parse(text) : {};
    if (obj === null || typeof obj !== "object" || Array.isArray(obj)) throw new Error("not an object");
    return obj;
  }

  paused() { return this.dayHttp >= this.cfg.cap; }

  async route(request, path, method) {
    const ip = request.headers.get("cf-connecting-ip") || "unknown";
    if (path === "/v1/admin/metrics" && method === "GET") return this.metrics(request);
    const internal = await this.routeBackup(request, path, method);          // /_int/backup, /_int/restore, /_int/remove (edge only)
    if (internal) return internal;
    if (this.paused()) {
      const wait = Math.ceil((DAY - (Date.now() % DAY)) / 1000);
      return json(503, { error: "The account service has reached its daily limit. It resumes at 00:00 UTC.", reason: "daily_requests" }, { "retry-after": String(wait), "x-paused": "1" });
    }
    if (method === "GET" && path === "/v1/info") return json(200, { protocol: 4, accounts: this.env.LEGACY_REGISTER !== "1" });
    if (path === "/v1/admin/outbox" && method === "GET") return this.adminOutbox(request);
    if (path === "/v1/admin/mail" && method === "GET") return this.adminMail(request);
    const handled = await this.routeAccounts(request, path, method, ip);
    if (handled) return handled;
    const synced = await this.routeSync(request, path, method);
    if (synced) return synced;
    let body = {};
    if (method === "POST" || method === "PUT") {
      try { body = await this.body(request); } catch { return json(400, { error: "bad request" }); }
    }
    if (method === "POST" && path === "/v1/register" && this.env.LEGACY_REGISTER === "1") return this.register(body, ip);
    const me = await this.account(request);
    if (!me) return json(401, { error: "sign in again" });
    if (!me.verified && path === "/v1/ws") return json(428, { error: "Verify your email address first." });   // no presence until then
    if (!me.verified && (path.startsWith("/v1/friends") || path.startsWith("/v1/requests"))) {
      return json(403, { error: "Verify your email address first. We sent you a link." });          // no friends or requests either
    }
    if (method === "GET" && path === "/v1/ws" && request.headers.get("upgrade") === "websocket") return this.websocket(me, this.publicOrigin(request));
    if (method === "GET" && path === "/v1/me") return json(200, { username: me.name });
    if (method === "POST" && path === "/v1/logout") return this.logout(me);
    if (method === "POST" && path === "/v1/friends") return this.addFriend(me, body.username);
    if (path.startsWith("/v1/requests/")) {                               // /v1/requests/<name>[/accept|/decline]
      const rest = decodeURIComponent(path.slice("/v1/requests/".length));
      const slash = rest.indexOf("/");
      const name = slash < 0 ? rest : rest.slice(0, slash);
      const action = slash < 0 ? "" : rest.slice(slash + 1);
      if (method === "POST" && (action === "accept" || action === "decline")) return this.answerRequest(me, name, action === "accept");
      if (method === "DELETE" && !action) return this.withdrawRequest(me, name);
    }
    if (path.startsWith("/v1/friends/")) {
      const target = decodeURIComponent(path.slice("/v1/friends/".length));
      if (method === "DELETE") return this.removeFriend(me, target);
      if (method === "PUT") return this.favourite(me, target, !!body.favourite);
    }
    return json(404, { error: "not found" });
  }

  async register(body, ip) {
    const name = body.username;
    if (typeof name !== "string" || !NAME_RE.test(name)) return json(400, { error: "A username is 3 to 20 letters, numbers, dashes or underscores." });
    if (!this.limiter.hit("reg:" + ip, this.cfg.regPerIp, 3600000)) return json(429, { error: "Too many attempts from here. Try again later." });
    if (this.q("SELECT COUNT(*) AS n FROM accounts")[0].n >= this.cfg.accounts) return json(503, { error: "The test environment is full." });
    const key = name.toLowerCase();                                       // names are unique ignoring case
    if (this.q("SELECT 1 FROM accounts WHERE key = ?", key).length) return json(409, { error: "That username is taken." });
    const token = randomToken(32);                                        // the one secret: kept by the launcher, stored here only as a hash
    this.q("INSERT INTO accounts (id, name, key, session_hash, recovery_hash, created, last_day, pid, skel) VALUES (?,?,?,?,'',?,?,?,?)", crypto.randomUUID(), name, key,
      await sha256hex(token), Date.now(), this.today(), randomToken(9), skeleton(name));
    return json(200, { username: name, token });
  }

  async logout(me) {
    this.kick(me.id, "signed out", 1000);                                 // ends the connection; the account and its session stay yours
    return json(204);
  }

  kick(accountId, reason, code) {
    for (const ws of this.ctx.getWebSockets(accountId)) {
      const att = ws.deserializeAttachment() || {};
      ws.serializeAttachment({ ...att, gone: true });
      this.send(ws, { t: "bye", reason });
      try { ws.close(code, reason); } catch { /* already closing */ }
    }
    this.broadcast(accountId);
  }

  // ── friends and friend requests ──────────────────────────────────────────────────────────────────
  account_(name) { return this.q("SELECT id, name FROM accounts WHERE key = ?", String(name || "").toLowerCase())[0]; }

  /** Send a friend request (or accept the one that is waiting from the other side). */
  addFriend(me, name) {
    if (typeof name !== "string" || !NAME_RE.test(name)) return json(400, { error: "That is not a valid username." });
    if (!this.limiter.hit("add:" + me.id, this.cfg.friendAdds, 3600000)) return json(429, { error: "Too many friend requests. Try again later." });
    const row = this.account_(name);
    if (!row || !this.q("SELECT verified FROM accounts WHERE id = ?", row.id)[0].verified) return json(404, { error: "No user has that name." });   // an unverified account cannot be asked
    if (row.id === me.id) return json(400, { error: "You cannot add yourself." });
    if (this.q("SELECT 1 FROM friends WHERE owner = ? AND friend = ?", me.id, row.id).length) return json(409, { error: "You are already friends." });
    if (this.q("SELECT 1 FROM requests WHERE from_id = ? AND to_id = ?", me.id, row.id).length) return json(409, { error: "You already sent a friend request to this user." });
    if (this.q("SELECT COUNT(*) AS n FROM friends WHERE owner = ?", me.id)[0].n >= MAX_FRIENDS) return json(400, { error: "The friends list is full." });
    if (this.q("SELECT COUNT(*) AS n FROM requests WHERE from_id = ?", me.id)[0].n >= MAX_REQUESTS) return json(400, { error: "Too many pending friend requests. Withdraw one first." });
    let state = "requested";
    if (this.q("SELECT 1 FROM requests WHERE from_id = ? AND to_id = ?", row.id, me.id).length) {
      this.befriend(me.id, row.id);                                       // both asked: that is an acceptance
      state = "friends";
    } else {
      this.q("INSERT INTO requests (from_id, to_id, created) VALUES (?,?,?)", me.id, row.id, Date.now());
    }
    this.pushSocial(me.id, row.id);
    return json(200, { username: row.name, state });
  }

  befriend(a, b) {
    this.q("DELETE FROM requests WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)", a, b, b, a);
    this.q("INSERT OR IGNORE INTO friends(owner, friend) VALUES (?,?)", a, b);
    this.q("INSERT OR IGNORE INTO friends(owner, friend) VALUES (?,?)", b, a);
  }

  answerRequest(me, name, accept) {
    const row = this.account_(name);
    if (!row || !this.q("SELECT 1 FROM requests WHERE from_id = ? AND to_id = ?", row.id, me.id).length) return json(404);
    if (accept) this.befriend(me.id, row.id);
    else this.q("DELETE FROM requests WHERE from_id = ? AND to_id = ?", row.id, me.id);
    this.pushSocial(me.id, row.id);
    return json(204);
  }

  withdrawRequest(me, name) {
    const row = this.account_(name);
    const n = row ? this.q("DELETE FROM requests WHERE from_id = ? AND to_id = ? RETURNING 1", me.id, row.id).length : 0;
    if (n) this.pushSocial(me.id, row.id);
    return json(n ? 204 : 404);
  }

  favourite(me, name, value) {
    const row = this.account_(name);
    const n = row ? this.q("UPDATE friends SET favourite = ? WHERE owner = ? AND friend = ? RETURNING 1", value ? 1 : 0, me.id, row.id).length : 0;
    if (n) this.pushFriends(me.id);
    return json(n ? 204 : 404);
  }

  /** Ending a friendship ends it for both. */
  removeFriend(me, name) {
    const row = this.account_(name);
    const n = row ? this.q("DELETE FROM friends WHERE owner = ? AND friend = ? RETURNING 1", me.id, row.id).length : 0;
    if (row) this.q("DELETE FROM friends WHERE owner = ? AND friend = ?", row.id, me.id);
    if (row) this.q("DELETE FROM messages WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)", me.id, row.id, row.id, me.id);
    if (n) this.pushSocial(me.id, row.id);
    return json(n ? 204 : 404);
  }

  requestsView(me) {
    const names = (sql) => this.q(sql, me).map((r) => r.name);
    return {
      incoming: names("SELECT a.name AS name FROM requests r JOIN accounts a ON a.id = r.from_id WHERE r.to_id = ? ORDER BY r.created"),
      outgoing: names("SELECT a.name AS name FROM requests r JOIN accounts a ON a.id = r.to_id WHERE r.from_id = ? ORDER BY r.created"),
    };
  }

  pushRequests(me) {
    const socks = this.live(me);
    if (!socks.length) return;
    const msg = JSON.stringify({ t: "requests", ...this.requestsView(me) });
    for (const w of socks) this.send(w, msg);
  }

  /** After a request or a friendship changed: tell each side, at once, its own lists. */
  pushSocial(...accounts) {
    for (const a of new Set(accounts)) { this.pushFriends(a); this.pushRequests(a); }
  }

  // ── messages: held only until the friend's launcher has taken them ───────────────────────────────
  message(ws, att, msg) {
    const cid = String(msg.cid || "").slice(0, 32);
    const refuse = (error) => this.send(ws, { t: "unsent", cid, error });
    const body = typeof msg.body === "string" ? msg.body.trim() : "";
    if (!body || [...body].length > MAX_TEXT) return refuse("A message is 1 to 500 characters.");
    if (!this.limiter.hit("msg:" + att.a, this.cfg.messages, 60000)) return refuse("You are sending messages too fast. Wait a moment.");
    const row = this.account_(msg.to);
    if (!row || !this.q("SELECT 1 FROM friends WHERE owner = ? AND friend = ?", att.a, row.id).length) return refuse("You can only message friends.");
    const now = Date.now();
    this.q("DELETE FROM messages WHERE to_id = ? AND ts < ?", row.id, now - MESSAGE_DAYS * DAY);
    if (this.q("SELECT COUNT(*) AS n FROM messages WHERE from_id = ? AND to_id = ?", att.a, row.id)[0].n >= MAX_WAITING) return refuse("This friend has too many messages waiting.");
    const id = this.q("INSERT INTO messages (from_id, to_id, body, ts) VALUES (?,?,?,?) RETURNING id", att.a, row.id, body, now)[0].id;
    this.send(ws, { t: "sent", cid, id, ts: now });
    for (const w of this.live(row.id)) this.send(w, { t: "msg", id, from: att.n, body, ts: now });
  }

  /** What is waiting, a batch at a time: the next one follows the acknowledgement. */
  inbox(ws, accountId) {
    const messages = this.q(`SELECT m.id AS id, a.name AS "from", m.body AS body, m.ts AS ts FROM messages m JOIN accounts a ON a.id = m.from_id
                             WHERE m.to_id = ? AND m.ts >= ? ORDER BY m.id LIMIT ?`, accountId, Date.now() - MESSAGE_DAYS * DAY, INBOX_BATCH);
    this.send(ws, { t: "inbox", messages });
  }

  ack(ws, accountId, msg) {
    const ids = (Array.isArray(msg.ids) ? msg.ids : []).slice(0, INBOX_BATCH).filter((i) => Number.isInteger(i));
    for (const i of ids) this.q("DELETE FROM messages WHERE id = ? AND to_id = ?", i, accountId);
    if (ids.length === INBOX_BATCH && this.q("SELECT 1 FROM messages WHERE to_id = ? LIMIT 1", accountId).length) this.inbox(ws, accountId);
  }

  // ── presence ─────────────────────────────────────────────────────────────────────────────────────
  live(accountId) {
    return this.ctx.getWebSockets(accountId).filter((w) => !(w.deserializeAttachment() || {}).gone);
  }

  presenceOf(accountId) {
    const w = this.live(accountId)[0];
    const view = shown(w ? w.deserializeAttachment() : null);
    if (view.state === "offline") {
      // When friends last saw this player visible. Written only when the player goes from visible to offline or to Invisible (the same
      // moment friends see them disappear), never while Invisible, so it says nothing about hidden activity. 0 = never seen.
      const seen = this.q("SELECT last_seen FROM accounts WHERE id = ?", accountId)[0];
      if (seen && seen.last_seen > 0) view.lastSeen = seen.last_seen;
    }
    return view;
  }

  markSeen(accountId) { this.q("UPDATE accounts SET last_seen = ? WHERE id = ?", Date.now(), accountId); }

  send(ws, obj) {
    try { ws.send(typeof obj === "string" ? obj : JSON.stringify(obj)); this.c.ws_out += 1; this.dirty += 1; return true; } catch { return false; }
  }

  friendsView(owner) {
    return this.q(`SELECT a.id, a.name, a.avatar, a.avatar_ver, a.pid, f.favourite FROM friends f JOIN accounts a ON a.id = f.friend WHERE f.owner = ? ORDER BY a.name`, owner)
      .map((r) => ({ username: r.name, favourite: !!r.favourite, avatar: this.avatarRef(r), ...this.presenceOf(r.id) }));
  }

  pushFriends(owner) {
    const socks = this.live(owner);
    if (!socks.length) return;
    const msg = JSON.stringify({ t: "friends", friends: this.friendsView(owner) });
    for (const w of socks) this.send(w, msg);
  }

  /** Tell exactly the accounts that have this one as a friend, and only if they are connected. */
  broadcast(accountId) {
    const row = this.q("SELECT name, avatar, avatar_ver, pid FROM accounts WHERE id = ?", accountId)[0];
    if (!row) return;
    const msg = JSON.stringify({ t: "presence", u: row.name, avatar: this.avatarRef(row), ...this.presenceOf(accountId) });
    for (const r of this.q("SELECT owner FROM friends WHERE friend = ?", accountId)) {
      for (const w of this.live(r.owner)) this.send(w, msg);
    }
  }

  selfPicture(id, origin) {
    const a = this.q("SELECT avatar, avatar_ver, pid FROM accounts WHERE id = ?", id)[0];
    if (!a) return {};
    const ref = this.avatarRef(a);
    return { avatar: ref, picture: this.pictureUrl(ref, origin) };
  }

  async websocket(me, origin) {
    // Only live connections of *other* accounts count. A socket that has been replaced or has closed can stay listed for a
    // while, and this account's own connection is about to be replaced: counting either turned players away from a free service.
    const others = this.ctx.getWebSockets().filter((w) => { const x = w.deserializeAttachment() || {}; return !x.gone && x.a !== me.id; }).length;
    if (others >= this.cfg.conns) {
      console.log(JSON.stringify({ limit: "connections", max: this.cfg.conns }));
      return json(503, { error: "The friends service is full right now. Try again in a few minutes.", reason: "connections_full" }, { "retry-after": "120" });
    }
    if (!this.limiter.hit("ws:" + me.id, this.cfg.wsPerAccount, 600000)) return json(429, { error: "Too many reconnections. Slow down." }, { "retry-after": "30" });
    this.count("ws_connects");
    const prev = this.live(me.id).map((w) => w.deserializeAttachment() || {}).find((a) => !a.gone);
    for (const old of this.live(me.id)) {                                  // one connection per account: the newest wins
      const att = old.deserializeAttachment() || {};
      old.serializeAttachment({ ...att, gone: true });
      this.send(old, { t: "bye", reason: "replaced" });
      try { old.close(4000, "replaced"); } catch { /* closing */ }
    }
    const pair = new WebSocketPair();
    const [client, server] = Object.values(pair);
    this.ctx.acceptWebSocket(server, [me.id]);
    // Never shown as Online just for existing: until its first status message a connection takes the state of the one it replaces (the
    // same account, so nothing new is revealed and a hand-over does not blink) or, with none, reads as offline. It stays that way until
    // the client says what it is: there is deliberately NO timeout that turns a silent connection Online, because the server cannot know
    // whether that player chose Invisible (pend 1: hidden; pend 2: inherited).
    const start = prev ? { st: prev.st, ac: prev.ac, rm: prev.rm, pend: 2 } : { st: "invisible", ac: "launcher", rm: "", pend: 1 };
    server.serializeAttachment({ a: me.id, n: me.name, s: me.sid, ...start, t: Date.now() });
    this.c.peak_conn = Math.max(this.c.peak_conn, this.ctx.getWebSockets().length);
    this.dirty += 1;
    this.send(server, { t: "friends", friends: this.friendsView(me.id) });    // restored on every (re)connect
    this.send(server, { t: "requests", ...this.requestsView(me.id) });
    this.send(server, { t: "me", avatar: "", picture: "", ...this.selfPicture(me.id, origin) });
    this.inbox(server, me.id);
    this.broadcast(me.id);
    await this.ensureAlarm();
    return new Response(null, { status: 101, webSocket: client });
  }

  async webSocketMessage(ws, message) {
    const att = ws.deserializeAttachment() || {};
    if (att.gone) return;
    if (typeof message !== "string" || message.length > MAX_FRAME) { ws.close(1009, "message too large"); return; }
    this.roll();
    this.c.ws_in += 1;
    this.dirty += 1;
    let b = this.buckets.get(att.a);
    if (!b) { b = bucket(); this.buckets.set(att.a, b); }
    if (!b()) { this.send(ws, { t: "bye", reason: "too many messages" }); ws.close(1008, "too many messages"); return; }
    let msg;
    try { msg = JSON.parse(message); } catch { return; }
    if (!msg || typeof msg !== "object") return;
    if (message.length > MAX_STATE && msg.t !== "msg") { ws.close(1009, "message too large"); return; }
    if (msg.t === "msg") {
      this.message(ws, att, msg);
    } else if (msg.t === "ack") {
      this.ack(ws, att.a, msg);
    } else if (msg.t === "state") {
      const s = cleanState(msg);
      if (!att.pend && s.st === att.st && s.ac === att.ac && s.rm === att.rm) return;
      if (s.st === "invisible" && att.st !== "invisible") this.markSeen(att.a);          // friends see them vanish now
      ws.serializeAttachment({ ...att, ...s, pend: 0, t: Date.now() });
      const socks = this.ctx.getWebSockets();
      this.c.peak_game = Math.max(this.c.peak_game, socks.filter((w) => { const x = w.deserializeAttachment() || {}; return x.ac === "in_game" && x.st !== "invisible" && !x.gone; }).length);
      this.broadcast(att.a);
    } else if (msg.t === "sync") {
      this.pushFriends(att.a);
    }
  }

  async webSocketClose(ws) { this.dropped(ws); }
  async webSocketError(ws) { this.dropped(ws); }

  dropped(ws) {
    const att = ws.deserializeAttachment() || {};
    try { ws.close(1000, "bye"); } catch { /* already closed */ }
    if (att.gone || !att.a) return;                                         // replaced or kicked: the account is handled
    ws.serializeAttachment({ ...att, gone: true });
    if (!this.live(att.a).length) {
      if (att.st !== "invisible") this.markSeen(att.a);                    // they were visible until now
      this.broadcast(att.a);                                               // really offline now
    }
  }

  // ── expiry ───────────────────────────────────────────────────────────────────────────────────────
  async ensureAlarm() {
    if ((await this.ctx.storage.getAlarm()) === null) await this.ctx.storage.setAlarm(Date.now() + this.cfg.alarm);
  }

  async alarm() {
    this.roll();
    this.count("alarms");
    const now = Date.now();
    let remaining = 0;
    for (const ws of this.ctx.getWebSockets()) {
      const att = ws.deserializeAttachment() || {};
      if (att.gone) continue;
      const auto = this.ctx.getWebSocketAutoResponseTimestamp(ws);
      const last = Math.max(att.t || 0, auto ? auto.getTime() : 0);
      if (now - last > this.cfg.ttl) {
        this.send(ws, { t: "bye", reason: "no heartbeat" });
        this.dropped(ws);
      } else remaining += 1;
    }
    this.flush();
    if (remaining > 0) await this.ctx.storage.setAlarm(now + this.cfg.alarm);   // no sockets: no alarm, the object can sleep
  }

  // ── private metrics ──────────────────────────────────────────────────────────────────────────────
  async metrics(request) {
    const h = request.headers.get("authorization") || "";
    const token = h.startsWith("Bearer ") ? h.slice(7) : "";
    const want = this.env.ADMIN_KEY_HASH;
    if (!want || !token || !timingSafeEqual(await sha256hex(token), want)) return json(401, { error: "no" });
    this.flush();
    const socks = this.ctx.getWebSockets().map((w) => w.deserializeAttachment() || {}).filter((a) => !a.gone);
    const day = this.today();
    const today = this.q("SELECT * FROM daily WHERE day = ?", day)[0] || {};
    const pending = this.c;
    const merged = { ...today };
    for (const k of ["http", "errors", "ws_connects", "ws_in", "ws_out", "alarms", "rows_read", "rows_written"]) merged[k] = (today[k] || 0) + (pending[k] || 0);
    merged.peak_conn = Math.max(today.peak_conn || 0, pending.peak_conn);
    return json(200, {
      accounts: this.q("SELECT COUNT(*) AS n FROM accounts")[0].n,
      daily_active: this.q("SELECT COUNT(*) AS n FROM accounts WHERE last_day = ?", day)[0].n,
      connected: socks.length,
      in_game: socks.filter((a) => a.ac === "in_game" && a.st !== "invisible").length,
      today: merged,
      estimated_usage_today: estimate(merged, merged.peak_conn),
      cap: { daily_requests: this.cfg.cap, used: this.dayHttp, paused: this.paused() },
      limits: { accounts: this.cfg.accounts, connections: this.cfg.conns, register_per_ip_hour: this.cfg.regPerIp },
      unverified: this.q("SELECT COUNT(*) AS n FROM accounts WHERE verified = 0")[0].n,
      mail_30_days: this.mailSent30Days(),
      days: this.q("SELECT day, http, ws_connects, ws_in, peak_conn FROM daily ORDER BY day DESC LIMIT 14"),
    });
  }
}

installAccounts(SocialHub);
installBackup(SocialHub);
installSync(SocialHub);
