// The edge Worker: cheap checks first, password hashing, the account pages, then everything else goes to the one SocialHub object.
// It holds no state. Requests that cannot possibly succeed are turned away here, before a Durable Object is woken (each wake
// is billed): wrong path or method, oversized bodies, missing credentials, and per-IP floods (the Workers Rate Limiting API).
//
// Passwords are hashed and checked here, in the stateless Worker, because the object serves everybody's presence from a single
// thread and must not spend hundreds of milliseconds on one person's sign-in. The object receives only the hash (or, for a
// sign-in, a statement that the password was right) over a call only this Worker can make (the `x-int` secret).
import { SocialHub } from "./hub.js";
import { MAX_AVATAR_BODY, MAX_BODY, MAX_SYNC_BODY, json } from "./logic.js";
import { dummyHash, hashPassword, passwordProblem, verifyPassword } from "./passwords.js";
import { ACCOUNT_SITE, authorizePage, resetPage } from "./pages.js";
import { adminRoute, runBackup } from "./backup.js";

export { SocialHub };

const METHODS = new Set(["GET", "POST", "PUT", "DELETE"]);
const NO_TOKEN = new Set(["/v1/info", "/v1/register", "/v1/admin/metrics", "/v1/admin/outbox", "/v1/admin/mail", "/v1/auth/register", "/v1/auth/login",
  "/v1/auth/forgot", "/v1/auth/reset", "/verify", "/oauth/token", "/oauth/revoke", "/oauth/login"]);
// Every one of these costs a password hash (about 0.3 s of billed CPU time) whether or not the password is right.
const HASHES = new Set(["POST /v1/auth/register", "POST /v1/auth/reset", "POST /v1/auth/login", "POST /oauth/login",
  "PUT /v1/account/password", "PUT /v1/account/email", "DELETE /v1/account"]);
// The object answers "paused" for the rest of the day once the daily request limit is reached, and every such answer would be a billed
// request to it. After the first one, this copy of the Worker answers by itself.
let paused = { until: 0, body: "" };
const PAGES = { "/account/reset": resetPage, "/oauth/authorize": authorizePage };

// The public account page is a website (equadis.dev/account) that calls this API from the browser. Only the site's own origins may do so,
// with the session cookie (which stays host-only on this service and SameSite=Strict: equadis.dev and this host are one site). Everything
// else about the API is unchanged: the header the service requires on cookie sessions still has to be sent, and from any other origin the
// browser's preflight fails.
const SITE_ORIGINS = ["https://equadis.dev", "https://www.equadis.dev"];
const corsPath = (p) => p.startsWith("/v1/auth/") || p.startsWith("/v1/account");
const siteOrigin = (request, env) => {
  const o = request.headers.get("origin") || "";
  const allowed = env.SITE_ORIGINS ? String(env.SITE_ORIGINS).split(",").map((x) => x.trim()) : SITE_ORIGINS;
  return o && allowed.includes(o) ? o : "";
};
function withCors(res, origin) {
  const out = new Response(res.body, res);
  out.headers.set("access-control-allow-origin", origin);
  out.headers.set("access-control-allow-credentials", "true");
  out.headers.append("vary", "Origin");
  return out;
}
const preflight = (origin) => new Response(null, { status: 204, headers: {
  "access-control-allow-origin": origin, "access-control-allow-credentials": "true", "access-control-allow-methods": "GET, POST, PUT, DELETE",
  "access-control-allow-headers": "content-type, x-requested-with", "access-control-max-age": "600", vary: "Origin" } });

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const origin = siteOrigin(request, env);
    if (origin && corsPath(url.pathname)) {
      if (request.method === "OPTIONS") return preflight(origin);
      return withCors(await handle(request, env), origin);
    }
    return handle(request, env);
  },

  /** The daily backup (cron trigger in wrangler.toml): the account data to the private R2 bucket. */
  async scheduled(event, env, ctx) {
    ctx.waitUntil(runBackup(env).catch((e) => console.log(JSON.stringify({ backup: "failed", error: String(e.message || e).slice(0, 120) }))));
  },
};

async function handle(request, env) {
  {
    const url = new URL(request.url);
    const path = url.pathname, method = request.method;
    if ((method === "GET" || method === "HEAD") && path === "/account") return Response.redirect((env.ACCOUNT_PAGE || ACCOUNT_SITE) + url.search, 301);   // the old page moved
    if (method === "GET" && PAGES[path]) return PAGES[path]();
    if (method === "GET" && (path.startsWith("/avatars/") || path.startsWith("/theme/")) && env.ASSETS) return env.ASSETS.fetch(request);
    if (path.startsWith("/_int/") || (!path.startsWith("/v1/") && !path.startsWith("/oauth/") && path !== "/verify")) return json(404, { error: "not found" });
    if (!METHODS.has(method)) return json(405, { error: "method not allowed" });
    const admin = await adminRoute(request, env, path, method);          // backup, restore, remove an account: admin key only
    if (admin) return admin;
    const limit = path === "/v1/account/avatar" ? MAX_AVATAR_BODY : path === "/v1/sync" ? MAX_SYNC_BODY : MAX_BODY;
    if (Number(request.headers.get("content-length") || 0) > limit) return json(413, { error: "too large" });
    const isWs = (request.headers.get("upgrade") || "").toLowerCase() === "websocket";
    if (path === "/v1/ws" && !isWs) return json(426, { error: "a WebSocket connection is required" });
    const bearer = (request.headers.get("authorization") || "").startsWith("Bearer ");
    const cookie = /(?:^|;\s*)octobot_session=/.test(request.headers.get("cookie") || "");
    const open = NO_TOKEN.has(path) || path.startsWith("/v1/avatar/");
    if (!open && !bearer && !(cookie && (path.startsWith("/v1/account") || path.startsWith("/v1/auth/") || path.startsWith("/oauth/")))) {
      return json(401, { error: "sign in again" });
    }
    const limiter = isWs ? env.WS_LIMIT : env.HTTP_LIMIT;
    if (limiter && env.EDGE_LIMITS_OFF !== "1") {            // (the test suite switches only this off, on a local copy)
      const { success } = await limiter.limit({ key: request.headers.get("cf-connecting-ip") || "unknown" });
      if (!success) return json(429, { error: "Too many requests. Slow down." }, { "retry-after": "30" });
    }
    if (env.PASSWORD_LIMIT && env.EDGE_LIMITS_OFF !== "1" && HASHES.has(method + " " + path)) {
      const { success } = await env.PASSWORD_LIMIT.limit({ key: request.headers.get("cf-connecting-ip") || "unknown" });
      if (!success) return json(429, { error: "Too many attempts. Try again in a minute." }, { "retry-after": "60" });
    }
    if (Date.now() < paused.until && path !== "/v1/admin/metrics") {
      return new Response(paused.body, { status: 503, headers: { "content-type": "application/json", "cache-control": "no-store", "retry-after": String(Math.ceil((paused.until - Date.now()) / 1000)) } });
    }
    const res = await toObject(request, env, path, method);
    if (res.status === 503 && res.headers.get("x-paused")) {
      paused = { until: Date.now() + Number(res.headers.get("retry-after")) * 1000, body: await res.clone().text() };
    }
    return res;
  }
}

async function toObject(request, env, path, method) {
  const stub = env.HUB.get(env.HUB.idFromName("hub"));
  if (path === "/v1/sync") {
    const body = method === "PUT" ? await readUpTo(request, MAX_SYNC_BODY) : undefined;
    if (body === null) return json(413, { error: "too large" });
    return stub.fetch(new Request(request.url, { method, headers: request.headers, body }));
  }
  if (!env.INTERNAL_KEY) return stub.fetch(request);                 // an old-style deployment without accounts
  const headers = new Headers(request.headers);
  headers.delete("x-pw-ok");
  headers.set("x-int", env.INTERNAL_KEY);
  return passwords(request, env, stub, headers, path, method);
}

/** The request's body, or null as soon as it passes `limit` bytes (a chunked request states no length). */
async function readUpTo(request, limit) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request.body || []) {
    size += chunk.byteLength;
    if (size > limit) return null;
    chunks.push(chunk);
  }
  return new Blob(chunks);
}

async function cred(stub, env, query) {
  const r = await stub.fetch(new Request("https://hub/_int/cred", { method: "POST", headers: { "x-int": env.INTERNAL_KEY, "content-type": "application/json" }, body: JSON.stringify(query) }));
  return r.ok ? r.json() : {};
}

/** Hash or check the password the route carries, then forward. The plaintext never leaves this function. */
async function passwords(request, env, stub, headers, path, method) {
  const needsBody = (method === "POST" || method === "PUT" || method === "DELETE") && path !== "/v1/account/avatar";
  if (path === "/v1/account/avatar") return stub.fetch(new Request(request.url, { method, headers, body: request.body }));   // the picture itself, untouched
  if (!needsBody) return stub.fetch(new Request(request.url, { method, headers, body: undefined }));
  const type = request.headers.get("content-type") || "";
  const text = await request.text();
  let body = {};
  if (text) {
    try { body = type.startsWith("application/x-www-form-urlencoded") ? Object.fromEntries(new URLSearchParams(text)) : JSON.parse(text); }
    catch { return json(400, { error: "bad request" }); }
    if (!body || typeof body !== "object" || Array.isArray(body)) return json(400, { error: "bad request" });
  }
  const bad = (m) => json(400, { error: m });
  const setNew = (extra = {}) => {
    const problem = passwordProblem(body.password, extra.username || "", extra.email || "");
    if (problem) return problem;
    body.pwHash = hashPassword(body.password);
    delete body.password;
    return "";
  };
  if ((path === "/v1/auth/register" && method === "POST") || (path === "/v1/auth/reset" && method === "POST")) {
    const p = setNew({ username: body.username, email: body.email });
    if (p) return bad(p);
  } else if (((path === "/v1/auth/login" || path === "/oauth/login") && method === "POST") && !(path === "/oauth/login" && body.approve)) {
    const c = await cred(stub, env, { ident: body.ident });
    const ok = typeof body.password === "string" && body.password.length <= 128 && verifyPassword(body.password, c.pw || dummyHash()) && !!c.id && !c.locked;
    delete body.password;
    if (ok) headers.set("x-pw-ok", c.id);
  } else if ((path === "/v1/account/password" && method === "PUT") || (path === "/v1/account/email" && method === "PUT") || (path === "/v1/account" && method === "DELETE")) {
    const h = request.headers.get("authorization") || "";
    const session = h.startsWith("Bearer ") ? h.slice(7) : ((/(?:^|;\s*)octobot_session=([A-Za-z0-9_-]+)/.exec(request.headers.get("cookie") || "") || [])[1] || "");
    const c = await cred(stub, env, { session });
    const given = path === "/v1/account/password" ? body.current : body.password;
    const ok = !!c.id && !c.locked && typeof given === "string" && given.length <= 128 && verifyPassword(given, c.pw);
    if (ok) headers.set("x-pw-ok", c.id);
    if (path === "/v1/account/password") {
      const p = setNew({});
      delete body.current;
      if (p) return bad(p);
    } else delete body.password;
  }
  headers.set("content-type", "application/json");
  return stub.fetch(new Request(request.url, { method, headers, body: JSON.stringify(body) }));
}
