// The real SocialHub and the real edge Worker in this process: SQLite is Node's own, and the few Cloudflare classes they
// touch are stand-ins. Sockets are plain objects that record what they were sent. For what only workerd can show (hibernation,
// real WebSockets), see tests/test_v3_social_worker.py.
import { registerHooks } from "node:module";
import { DatabaseSync } from "node:sqlite";

registerHooks({
  resolve: (name, context, next) => (name === "cloudflare:workers"
    ? { url: "data:text/javascript,export class DurableObject { constructor(ctx, env) { this.ctx = ctx; this.env = env; } }", shortCircuit: true }
    : next(name, context)),
});
globalThis.WebSocketRequestResponsePair = class {};

export const { SocialHub } = await import("../src/hub.js");
export const edge = (await import("../src/index.js")).default;

export class Socket {
  constructor(account, attachment = {}) { this.account = account; this.att = { a: account, n: account, st: "online", ac: "launcher", rm: "", t: Date.now(), ...attachment }; this.sent = []; }
  serializeAttachment(a) { this.att = a; }
  deserializeAttachment() { this.reads = (this.reads || 0) + 1; return this.att; }
  send(text) { this.sent.push(JSON.parse(text)); }
  close() {}
}

/** Storage that outlives the object, as Cloudflare's does: `wake()` starts the object again on the same rows and sockets. */
export function storage(env = {}) {
  const db = new DatabaseSync(":memory:"), sockets = [], statements = [];
  let alarm = null;
  const sql = { exec: (query, ...values) => {
    statements.push(query);
    const rows = db.prepare(query).all(...values);
    return { toArray: () => rows, rowsRead: 0, rowsWritten: 0 };
  } };
  const ctx = {
    storage: { sql, getAlarm: async () => alarm, setAlarm: async (t) => { alarm = t; } },
    getWebSockets: (tag) => sockets.filter((s) => !tag || s.account === tag),
    getWebSocketAutoResponseTimestamp: () => null,
    setWebSocketAutoResponse() {},
    blockConcurrencyWhile: (f) => f(),
  };
  return { db, sockets, statements, wake: () => { statements.length = 0; return new SocialHub(ctx, env); } };
}
