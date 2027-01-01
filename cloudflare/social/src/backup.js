// Backups of the account data, and the operator's account tools.
//
// What is saved: accounts (name, e-mail, password HASH, picture reference), friends and favourites, pending requests, uploaded
// pictures, cloud copies of a setup. What is not: sessions, sign-in codes, mail links and counters (restoring signs everybody out, which is the safe
// direction; nobody loses an account). The file holds password hashes and e-mail addresses, so it goes only to a PRIVATE R2 bucket
// (no public address, no custom domain) and is never returned by an open route.
//
//   daily cron (index.js scheduled)  ->  object /_int/backup  ->  R2  backups/accounts-<date>T<time>Z-scheduled.json, KEEP_DAYS kept
//   POST /v1/admin/backup            ->  the same, on demand (admin key), as ...-manual.json: it never replaces another backup
//   GET  /v1/admin/backup            ->  what is stored: names, sizes and times, no contents (admin key)
//   POST /v1/admin/restore {key}     ->  only while the variable ALLOW_RESTORE=1 is deployed; puts the saved rows back (admin key)
//   POST /v1/admin/account {name}    ->  removes one account the way its owner could (admin key)
import { ACCOUNT_TABLES, json, sha256hex, timingSafeEqual } from "./logic.js";

export const KEEP_DAYS = 30;
const TABLES = ["accounts", "friends", "requests", "avatars", "cloud_sync"];
const NAME = /^[a-z_]{1,32}$/;
const PAGE_ROWS = { accounts: 1000, friends: 5000, requests: 5000, avatars: 20, cloud_sync: 10 };   // a page stays a few MB (a picture is at most 150 KB, a cloud copy 240 KB)
const PART_BYTES = 8 * 1024 * 1024;
const BATCH_BYTES = 2 * 1024 * 1024;
const linePrefix = (table) => `{"t":"${table}","r":`;

const b64 = (buf) => { let s = ""; for (const b of new Uint8Array(buf)) s += String.fromCharCode(b); return btoa(s); };
const unb64 = (t) => Uint8Array.from(atob(t), (c) => c.charCodeAt(0)).buffer;

export function installBackup(Hub) {
  const P = Hub.prototype;

  /** One page of one table, as ready-made lines. The account data is never held whole: pictures alone can pass the
   *  memory a Worker has. */
  P.backupPage = function (table, after) {
    if (!TABLES.includes(table)) return json(400, { error: "no such table" });
    const rows = this.sql.exec(`SELECT rowid AS _rowid, * FROM ${table} WHERE rowid > ? ORDER BY rowid LIMIT ?`, after, PAGE_ROWS[table]).toArray();
    let lines = "", last = after;
    for (const row of rows) {
      const r = {};
      for (const [k, v] of Object.entries(row)) if (k !== "_rowid") r[k] = v instanceof ArrayBuffer ? { b64: b64(v) } : v;
      lines += linePrefix(table) + JSON.stringify(r) + "}\n";
      last = row._rowid;
    }
    return json(200, { lines, n: rows.length, next: rows.length === PAGE_ROWS[table] ? last : null });
  };

  /** Put saved rows back (rows with the same key are replaced; nothing that is not in the file is deleted). */
  P.restoreData = function (data) {
    if (!data || data.format !== 1 || typeof data.tables !== "object") throw new Error("not a backup file");
    this.sql.exec("DELETE FROM meta WHERE k = 'repaired'");             // an old backup can hold rows that need it
    const counts = {};
    for (const t of TABLES) {
      const have = new Set(this.sql.exec(`PRAGMA table_info(${t})`).toArray().map((r) => r.name));
      let n = 0;
      for (const row of data.tables[t] || []) {
        const cols = Object.keys(row).filter((c) => NAME.test(c) && have.has(c));
        if (!cols.length) continue;
        const vals = cols.map((c) => (row[c] && typeof row[c] === "object" && "b64" in row[c] ? unb64(row[c].b64) : row[c]));
        this.sql.exec(`INSERT OR REPLACE INTO ${t} (${cols.join(",")}) VALUES (${cols.map(() => "?").join(",")})`, ...vals);
        n++;
      }
      counts[t] = n;
    }
    return counts;
  };

  /** Remove one account completely (the owner's own delete, without the password check: the edge has checked the admin key). */
  P.removeAccountByName = function (name) {
    const a = this.q("SELECT id, name, email FROM accounts WHERE key = ?", String(name || "").toLowerCase())[0];
    if (!a) return json(404, { error: "no such account" });
    const friends = this.q("SELECT owner FROM friends WHERE friend = ? UNION SELECT from_id FROM requests WHERE to_id = ? UNION SELECT to_id FROM requests WHERE from_id = ?", a.id, a.id, a.id).map((r) => r.owner || r.from_id || r.to_id);
    this.kickSession(a.id);
    for (const t of ACCOUNT_TABLES) this.q(`DELETE FROM ${t} WHERE account = ?`, a.id);
    this.q("DELETE FROM friends WHERE owner = ? OR friend = ?", a.id, a.id);
    this.q("DELETE FROM requests WHERE from_id = ? OR to_id = ?", a.id, a.id);
    this.q("DELETE FROM messages WHERE from_id = ? OR to_id = ?", a.id, a.id);
    this.q("DELETE FROM accounts WHERE id = ?", a.id);
    this.pushSocial(...friends);
    return json(200, { removed: a.name });
  };

  /** The object's side of the above; only the edge Worker (the x-int secret) can reach it. */
  P.routeBackup = async function (request, path, method) {
    if (!path.startsWith("/_int/backup") && !path.startsWith("/_int/restore") && !path.startsWith("/_int/remove")) return null;
    if (!this.intOk(request)) return json(403, { error: "no" });
    if (path === "/_int/backup" && method === "GET") {
      const q = new URL(request.url).searchParams;
      return this.backupPage(q.get("table"), Number(q.get("after") || 0));
    }
    if (path === "/_int/restore" && method === "POST") {
      if (this.env.ALLOW_RESTORE !== "1") return json(403, { error: "restore is not enabled" });
      try { return json(200, { restored: this.restoreData(JSON.parse(await request.text())) }); } catch (e) { return json(400, { error: String(e.message || e) }); }
    }
    if (path === "/_int/remove" && method === "POST") {
      let body = {};
      try { body = JSON.parse(await request.text() || "{}"); } catch { return json(400, { error: "bad request" }); }
      return this.removeAccountByName(body.name);
    }
    return json(404, { error: "not found" });
  };
}

// ── the edge side (index.js) ───────────────────────────────────────────────────────────────────────
const intCall = (env, stub, path, method, body) => stub.fetch(new Request("https://hub" + path, { method, headers: { "x-int": env.INTERNAL_KEY, "content-type": "application/json" }, body }));

async function adminOk(request, env) {
  const h = request.headers.get("authorization") || "";
  const token = h.startsWith("Bearer ") ? h.slice(7) : "";
  return !!env.ADMIN_KEY_HASH && !!token && timingSafeEqual(await sha256hex(token), env.ADMIN_KEY_HASH);
}

/** Write one backup to R2 and drop the ones older than KEEP_DAYS. Returns {key, counts, bytes, removed}.
 *
 *  The file is one JSON object per line: a header, one line a row, and an end line with the counts. It is read from the object
 *  a page at a time and uploaded in parts, so memory use stays flat however large it grows. */
export async function runBackup(env, now = new Date(), kind = "scheduled") {
  if (!env.BACKUPS) throw new Error("no backup bucket is bound");
  const stub = env.HUB.get(env.HUB.idFromName("hub"));
  const stamp = now.toISOString().replace(/[:.]/g, "");           // 2026-12-04T031700123Z
  const key = `backups/accounts-${stamp}-${kind}.ndjson`;
  const upload = await env.BACKUPS.createMultipartUpload(key, { httpMetadata: { contentType: "application/x-ndjson" } });
  const encoder = new TextEncoder(), parts = [], counts = {};
  const part = new Uint8Array(PART_BYTES);                       // R2: every part but the last has the same size
  let used = 0, bytes = 0;
  const send = async () => { parts.push(await upload.uploadPart(parts.length + 1, part.slice(0, used))); used = 0; };
  const write = async (text) => {
    let data = encoder.encode(text);
    bytes += data.length;
    while (data.length) {
      const take = Math.min(data.length, PART_BYTES - used);
      part.set(data.subarray(0, take), used);
      used += take;
      data = data.subarray(take);
      if (used === PART_BYTES) await send();
    }
  };
  try {
    await write(JSON.stringify({ format: 2, taken: now.toISOString() }) + "\n");
    for (const table of TABLES) {
      counts[table] = 0;
      let after = 0;
      do {
        const res = await intCall(env, stub, `/_int/backup?table=${table}&after=${after}`, "GET");
        if (!res.ok) throw new Error("the object refused the backup (" + res.status + ")");
        const page = await res.json();
        await write(page.lines);
        counts[table] += page.n;
        after = page.next;
      } while (after !== null);
    }
    await write(JSON.stringify({ end: true, counts }) + "\n");
    if (used) await send();
    await upload.complete(parts);
  } catch (e) {
    await upload.abort().catch(() => {});
    throw e;
  }
  const cutoff = now.getTime() - KEEP_DAYS * 86400000;
  const old = [];
  for (const o of await listBackups(env)) if (new Date(o.uploaded).getTime() < cutoff) old.push(o.key);
  if (old.length) await env.BACKUPS.delete(old.slice(0, 1000));
  console.log(JSON.stringify({ backup: "ok", key, bytes, counts, removed: old.length }));
  return { key, counts, bytes, removed: old.length };
}

/** The lines of a stored backup, one at a time. */
async function* backupLines(env, key) {
  const obj = await env.BACKUPS.get(key);
  if (!obj) throw new Error("no such backup");
  let rest = "";
  for await (const chunk of obj.body.pipeThrough(new TextDecoderStream())) {
    const lines = (rest + chunk).split("\n");
    rest = lines.pop();
    yield* lines;
  }
  if (rest) yield rest;
}

/** Restore a line-by-line backup. It is read once to see that it is whole (nothing is written from a damaged file), then
 *  again, sent to the object in batches. Rows are replaced by key, so a restore that stopped part-way can simply be run again. */
async function restoreLines(env, stub, key) {
  const seen = Object.fromEntries(TABLES.map((t) => [t, 0]));
  let header = "", end = "";
  for await (const line of backupLines(env, key)) {
    if (!header) { header = line; continue; }
    const table = TABLES.find((t) => line.startsWith(linePrefix(t)));
    if (table && !end) seen[table]++;
    else if (!end && line.startsWith('{"end":true')) end = line;
    else return json(400, { error: "the backup file is damaged" });
  }
  let whole = false;
  try { whole = JSON.parse(header).format === 2 && TABLES.every((t) => (JSON.parse(end).counts[t] || 0) === seen[t]); } catch { /* not whole */ }
  if (!whole) return json(400, { error: "the backup file is incomplete" });
  const restored = Object.fromEntries(TABLES.map((t) => [t, 0]));
  let table = "", rows = [], size = 0;
  const flush = async () => {
    if (!rows.length) return null;
    const res = await intCall(env, stub, "/_int/restore", "POST", `{"format":1,"tables":{"${table}":[${rows.join(",")}]}}`);
    if (!res.ok) return res;
    restored[table] += (await res.json()).restored[table];
    rows = [];
    size = 0;
    return null;
  };
  let first = true;
  for await (const line of backupLines(env, key)) {
    if (first) { first = false; continue; }
    const t = TABLES.find((x) => line.startsWith(linePrefix(x)));
    if (!t) continue;
    if (t !== table || size > BATCH_BYTES) {
      const failed = await flush();
      if (failed) return failed;
      table = t;
    }
    rows.push(line.slice(linePrefix(t).length, -1));
    size += line.length;
  }
  return (await flush()) || json(200, { restored });
}

async function listBackups(env) {
  const out = [];
  let cursor;
  do {
    const page = await env.BACKUPS.list({ prefix: "backups/accounts-", cursor });
    out.push(...page.objects);
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  return out;
}

/** /v1/admin/backup, /v1/admin/restore, /v1/admin/account: null when the path is not one of them. */
export async function adminRoute(request, env, path, method) {
  if (!["/v1/admin/backup", "/v1/admin/restore", "/v1/admin/account"].includes(path)) return null;
  if (!(await adminOk(request, env))) return json(404, { error: "not found" });
  const stub = env.HUB.get(env.HUB.idFromName("hub"));
  if (path === "/v1/admin/backup" && method === "POST") {
    try { return json(200, await runBackup(env, new Date(), "manual")); } catch (e) { return json(500, { error: String(e.message || e) }); }
  }
  if (path === "/v1/admin/backup" && method === "GET") {
    if (!env.BACKUPS) return json(500, { error: "no backup bucket is bound" });
    return json(200, { keepDays: KEEP_DAYS, backups: (await listBackups(env)).map((o) => ({ key: o.key, bytes: o.size, uploaded: o.uploaded })) });
  }
  if (path === "/v1/admin/restore" && method === "POST") {
    if (env.ALLOW_RESTORE !== "1") return json(403, { error: "restore is not enabled (deploy with ALLOW_RESTORE=1 for the restore, then remove it)" });
    let key = "";
    try { key = String((await request.json()).key || ""); } catch { return json(400, { error: "bad request" }); }
    if (!/^backups\/accounts-\d{4}-\d{2}-\d{2}(T\d{9}Z-(manual|scheduled))?\.(json|ndjson)$/.test(key) || !env.BACKUPS) return json(400, { error: "name a backup key" });
    if (key.endsWith(".ndjson")) {
      try { return await restoreLines(env, stub, key); } catch (e) { return json(e.message === "no such backup" ? 404 : 500, { error: String(e.message || e) }); }
    }
    const obj = await env.BACKUPS.get(key);                      // a backup from before: one JSON document
    if (!obj) return json(404, { error: "no such backup" });
    return intCall(env, stub, "/_int/restore", "POST", await obj.text());
  }
  if (path === "/v1/admin/account" && method === "POST") {
    let body;
    try { body = await request.json(); } catch { return json(400, { error: "bad request" }); }
    return intCall(env, stub, "/_int/remove", "POST", JSON.stringify({ name: body && body.name }));
  }
  return json(405, { error: "method not allowed" });
}
