// Pure helpers for the social test backend (no Cloudflare APIs): testable with `node --test`.

export const NAME_RE = /^[A-Za-z0-9_-]{3,20}$/;
export const STATUSES = ["online", "away", "dnd", "invisible"];
export const ACTIVITIES = ["launcher", "in_game"];
export const REALMS = ["nzoth", "yshaarj", "cthun"];
export const MAX_BODY = 4096;
export const MAX_AVATAR_BODY = 160 * 1024;
export const MAX_SYNC_BODY = 256 * 1024;
export const MAX_SYNC_MANIFEST = 240 * 1024;             // as stored; the answer around it stays under the 256 KB EqUpdater reads
export const ACCOUNT_TABLES = ["sessions", "tokens", "codes", "avatars", "cloud_sync"];   // deleted with the account, by their `account` column
export const MAX_FRIENDS = 200;
export const PRESETS = [
  "human_male", "human_female", "dwarf_male", "dwarf_female", "nightelf_male", "nightelf_female", "gnome_male", "gnome_female",
  "highelf_male", "highelf_female", "orc_male", "orc_female", "undead_male", "undead_female", "tauren_male", "tauren_female",
  "troll_male", "troll_female", "goblin_male", "goblin_female", "alliance_flag", "horde_flag", "nzoth", "cthun", "yshaarj",
];                                                       // the 25 profile pictures: five rows of five (see pages.js)
export const RESERVED_NAMES = new Set(["admin", "administrator", "octobot", "octowow", "octo", "moderator", "mod", "support", "system",
  "staff", "gm", "root", "equpdater", "official", "help", "security", "null", "undefined"]);
export const EMAIL_RE = /^[^\s@<>()\[\]\,;:"]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;
export const validEmail = (s) => typeof s === "string" && s.length <= 254 && EMAIL_RE.test(s);

/** What a name looks like at a glance: case, 0/o, 1/l/i and separators ignored, so "Adm1n" and "ADMIN" are the same name. */
export function skeleton(name) {
  return String(name).toLowerCase().replace(/[-_]/g, "").replace(/0/g, "o").replace(/[1i]/g, "l").replace(/5/g, "s").replace(/rn/g, "m").replace(/vv/g, "w");
}
export const MAX_REQUESTS = 50;                          // pending outgoing friend requests per account
export const MAX_TEXT = 500;                             // characters in one chat message
export const MAX_FRAME = 4096;                           // a WebSocket message (a chat message with escapes)
export const MAX_STATE = 512;                            // every WebSocket message but a chat message
export const MAX_WAITING = 100;                          // undelivered messages from one sender to one friend
export const INBOX_BATCH = 20;
export const MESSAGE_DAYS = 30;                          // an undelivered message is dropped after this

export async function sha256hex(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function randomToken(bytes) {
  const raw = crypto.getRandomValues(new Uint8Array(bytes));
  let s = "";
  for (const b of raw) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function timingSafeEqual(a, b) {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

/** A player's validated state. Invisible keeps and sends nothing else. */
export function cleanState(msg) {
  const status = STATUSES.includes(msg.status) ? msg.status : "online";
  let activity = ACTIVITIES.includes(msg.activity) ? msg.activity : "launcher";
  let realm = REALMS.includes(msg.realm) && activity === "in_game" ? msg.realm : "";
  if (status === "invisible") { activity = "launcher"; realm = ""; }
  return { st: status, ac: activity, rm: realm };
}

/** A cloud copy upload, checked: {revision, body} with the manifest as the text to store, or {status, error}. */
export function parseSyncUpload(text) {
  let up;
  try { up = JSON.parse(text); } catch { return { status: 400, error: "bad request" }; }
  const object = (v) => !!v && typeof v === "object" && !Array.isArray(v);
  if (!object(up) || !Number.isSafeInteger(up.revision) || up.revision < 0) return { status: 400, error: "bad request" };
  if (!object(up.manifest) || !Number.isSafeInteger(up.manifest.format) || up.manifest.format < 1) return { status: 400, error: "bad request" };
  const body = JSON.stringify(up.manifest);
  if (new TextEncoder().encode(body).length > MAX_SYNC_MANIFEST) return { status: 413, error: "too large" };
  return { revision: up.revision, body };
}

/** How others see a connection's attachment. Invisible and absent both read as offline, with nothing else. */
export function shown(att) {
  if (!att || att.gone || att.st === "invisible") return { state: "offline", activity: "", realm: "" };
  return { state: att.st, activity: att.ac, realm: att.ac === "in_game" ? att.rm : "" };
}

/** Sliding-window counters kept in memory: hit(key, limit, windowMs) is true while under the limit. */
export class Limiter {
  constructor() { this.hits = new Map(); }
  hit(key, limit, windowMs, now = Date.now()) {
    const q = (this.hits.get(key) || []).filter((t) => now - t < windowMs);
    if (q.length >= limit) { this.hits.set(key, q); return false; }
    q.push(now);
    this.hits.set(key, q);
    if (this.hits.size > 5000) this.sweep(now, windowMs);
    return true;
  }
  sweep(now, windowMs) {
    for (const [k, q] of this.hits) if (!q.length || now - q[q.length - 1] > windowMs) this.hits.delete(k);
  }
}

/** A token bucket for one connection's messages. */
export function bucket(capacity = 20, perSecond = 2, start = Date.now()) {
  let tokens = capacity, last = start;
  return (now = Date.now()) => {
    tokens = Math.min(capacity, tokens + ((now - last) / 1000) * perSecond);
    last = now;
    if (tokens < 1) return false;
    tokens -= 1;
    return true;
  };
}

export function json(status, body, headers = {}) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store", ...headers },
  });
}

/** Estimated billable usage from one day's counters (see docs/v3/SOCIAL_COSTS.md for the model and prices). */
export function estimate(c, peakConnections) {
  const wsInBilled = Math.ceil((c.ws_in || 0) / 20);                  // incoming WebSocket messages bill 20:1
  const pingsBilled = Math.ceil(((peakConnections || 0) * 1920) / 20); // heartbeats answered without waking the object, worst case
  return {
    worker_requests: (c.http || 0) + (c.ws_connects || 0),
    do_requests: (c.http || 0) + (c.ws_connects || 0) + (c.alarms || 0) + wsInBilled + pingsBilled,
    do_requests_free_per_day: 100000,
    rows_read: c.rows_read || 0,
    rows_written: c.rows_written || 0,
    duration_gb_s_upper_bound: 0.125 * 86400,                           // 128 MB awake all day: the most one object can use
    duration_gb_s_free_per_day: 13000,
  };
}
