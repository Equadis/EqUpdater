// Backups of the account data, and the operator's account tools.
//
// What is saved: accounts (name, e-mail, password HASH, picture reference), friends and favourites, pending requests, uploaded
// pictures. What is not: sessions, sign-in codes, mail links and counters (restoring signs everybody out, which is the safe
// direction; nobody loses an account). The file holds password hashes and e-mail addresses, so it goes only to a PRIVATE R2 bucket
// (no public address, no custom domain) and is never returned by an open route.
//
//   daily cron (index.js scheduled)  ->  object /_int/backup  ->  R2  backups/accounts-<date>T<time>Z-scheduled.json, KEEP_DAYS kept
//   POST /v1/admin/backup            ->  the same, on demand (admin key), as ...-manual.json: it never replaces another backup
//   GET  /v1/admin/backup            ->  what is stored: names, sizes and times, no contents (admin key)
//   POST /v1/admin/restore {key}     ->  only while the variable ALLOW_RESTORE=1 is deployed; puts the saved rows back (admin key)
//   POST /v1/admin/account {name}    ->  removes one account the way its owner could (admin key)
import { json, sha256hex, timingSafeEqual } from "./logic.js";

export const KEEP_DAYS = 30;
const TABLES = ["accounts", "friends", "requests", "avatars"];
const NAME = /^[a-z_]{1,32}$/;

const b64 = (buf) => { let s = ""; for (const b of new Uint8Array(buf)) s += String.fromCharCode(b); return btoa(s); };
const unb64 = (t) => Uint8Array.from(atob(t), (c) => c.charCodeAt(0)).buffer;

export function installBackup(Hub) {
  const P = Hub.prototype;

  P.backupData = function () {
    const out = { format: 1, taken: new Date().toISOString(), tables: {} };
    for (const t of TABLES) {
      out.tables[t] = this.sql.exec(`SELECT * FROM ${t}`).toArray().map((row) => {
        const r = {};
        for (const [k, v] of Object.entries(row)) r[k] = v instanceof ArrayBuffer ? { b64: b64(v) } : v;
        return r;
      });
    }
    out.counts = Object.fromEntries(TABLES.map((t) => [t, out.tables[t].length]));
    return out;
  };

  /** Put saved rows back (rows with the same key are replaced; nothing that is not in the file is deleted). */
  P.restoreData = function (data) {
    if (!data || data.format !== 1 || typeof data.tables !== "object") throw new Error("not a backup file");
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
    for (const t of ["sessions", "tokens", "codes", "avatars"]) this.q(`DELETE FROM ${t} WHERE account = ?`, a.id);
    this.q("DELETE FROM friends WHERE owner = ? OR friend = ?", a.id, a.id);
    this.q("DELETE FROM requests WHERE from_id = ? OR to_id = ?", a.id, a.id);
    this.q("DELETE FROM accounts WHERE id = ?", a.id);
    this.pushSocial(...friends);
    return json(200, { removed: a.name });
  };

  /** The object's side of the above; only the edge Worker (the x-int secret) can reach it. */
  P.routeBackup = async function (request, path, method) {
    if (!path.startsWith("/_int/backup") && !path.startsWith("/_int/restore") && !path.startsWith("/_int/remove")) return null;
    if (!this.intOk(request)) return json(403, { error: "no" });
    if (path === "/_int/backup" && method === "GET") return json(200, this.backupData());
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

/** Write one backup to R2 and drop the ones older than KEEP_DAYS. Returns {key, counts, bytes, removed}. */
export async function runBackup(env, now = new Date(), kind = "scheduled") {
  if (!env.BACKUPS) throw new Error("no backup bucket is bound");
  const stub = env.HUB.get(env.HUB.idFromName("hub"));
  const res = await intCall(env, stub, "/_int/backup", "GET");
  if (!res.ok) throw new Error("the object refused the backup (" + res.status + ")");
  const text = await res.text();
  const stamp = now.toISOString().replace(/[:.]/g, "");           // 2026-12-04T031700123Z
  const key = `backups/accounts-${stamp}-${kind}.json`;
  await env.BACKUPS.put(key, text, { httpMetadata: { contentType: "application/json" } });
  const cutoff = now.getTime() - KEEP_DAYS * 86400000;
  const old = [];
  for (const o of await listBackups(env)) if (new Date(o.uploaded).getTime() < cutoff) old.push(o.key);
  if (old.length) await env.BACKUPS.delete(old.slice(0, 1000));
  const counts = JSON.parse(text).counts;
  console.log(JSON.stringify({ backup: "ok", key, bytes: text.length, counts, removed: old.length }));
  return { key, counts, bytes: text.length, removed: old.length };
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
    if (!/^backups\/accounts-\d{4}-\d{2}-\d{2}(T\d{9}Z-(manual|scheduled))?\.json$/.test(key) || !env.BACKUPS) return json(400, { error: "name a backup key" });
    const obj = await env.BACKUPS.get(key);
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
