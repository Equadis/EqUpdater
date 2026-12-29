// The cloud copy of a player's setup: one row an account, a JSON manifest and its revision (docs/v3/CLOUD_SYNC.md).
import { json, parseSyncUpload } from "./logic.js";

const HOUR = 3600000;
const WRITES_PER_HOUR = 30, READS_PER_HOUR = 120;

export function installSync(Hub) {
  const P = Hub.prototype;

  /** GET, PUT and DELETE /v1/sync: null when the path is another one. */
  P.routeSync = async function (request, path, method) {
    if (path !== "/v1/sync") return null;
    // The body is read before the sign-in check, so nothing waits between that check and the write: an account deleted meanwhile
    // cannot be left with a copy.
    const text = method === "PUT" ? await request.text() : "";
    const me = await this.account(request);
    if (!me || me.cookie) return json(401, { error: "sign in again" });
    if (!me.verified) return json(403, { error: "Verify your email address first. We sent you a link." });
    const read = method === "GET";
    if (!this.limiter.hit((read ? "sync-r:" : "sync-w:") + me.id, read ? READS_PER_HOUR : WRITES_PER_HOUR, HOUR)) {
      return json(429, { error: "Too many requests. Slow down." });
    }
    if (method === "GET") return this.syncGet(me);
    if (method === "PUT") return this.syncPut(me, text);
    if (method === "DELETE") {
      this.q("DELETE FROM cloud_sync WHERE account = ?", me.id);
      return json(204);
    }
    return json(405, { error: "method not allowed" });
  };

  P.syncGet = function (me) {
    const row = this.q("SELECT revision, updated, body FROM cloud_sync WHERE account = ?", me.id)[0];
    return json(200, row ? { revision: row.revision, updated: row.updated, manifest: JSON.parse(row.body) } : { revision: 0, manifest: null });
  };

  P.syncPut = function (me, text) {
    const up = parseSyncUpload(text);
    if (up.error) return json(up.status, { error: up.error });
    const row = this.q("SELECT revision, updated FROM cloud_sync WHERE account = ?", me.id)[0] || { revision: 0, updated: 0 };
    if (up.revision !== row.revision) return json(409, { error: "The cloud copy has changed.", revision: row.revision, updated: row.updated });
    const now = Date.now();
    const revision = Math.max(now, row.revision + 1);     // from the clock, so a deleted and re-made copy never repeats a number
    this.q(`INSERT INTO cloud_sync (account, revision, updated, body) VALUES (?,?,?,?)
            ON CONFLICT(account) DO UPDATE SET revision = excluded.revision, updated = excluded.updated, body = excluded.body`, me.id, revision, now, up.body);
    return json(200, { revision, updated: now });
  };
}
