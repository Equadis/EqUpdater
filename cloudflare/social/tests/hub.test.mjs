import test from "node:test";
import assert from "node:assert/strict";
import { Socket, storage } from "./object.mjs";

const account = (db, id) => db.prepare("INSERT INTO accounts (id, name, key, session_hash, created, last_day, verified) VALUES (?,?,?,?,1,1,1)").run(id, id, id, "h-" + id);
const befriend = (db, a, b) => db.prepare("INSERT INTO friends (owner, friend) VALUES (?,?)").run(a, b);
const scans = (s) => s.statements.filter((q) => /friends f\s|FROM friends WHERE NOT EXISTS|skel IS NULL/.test(q));

test("old rows are repaired once, not at every wake", () => {
  const s = storage();
  s.wake();
  for (const id of ["ann", "bob", "cid"]) account(s.db, id);
  befriend(s.db, "ann", "bob"); befriend(s.db, "bob", "ann"); befriend(s.db, "cid", "ann");      // cid's is one-way: an old test row
  s.db.exec("DROP TABLE IF EXISTS meta");                                                                    // a database from before the marker

  s.wake();
  assert.deepEqual(s.db.prepare("SELECT owner, friend FROM friends ORDER BY owner").all().map((r) => r.owner + ">" + r.friend), ["ann>bob", "bob>ann"]);
  assert.deepEqual(s.db.prepare("SELECT from_id, to_id FROM requests").all().map((r) => r.from_id + ">" + r.to_id), ["cid>ann"]);
  assert.equal(s.db.prepare("SELECT COUNT(*) AS n FROM accounts WHERE skel IS NULL OR pid IS NULL").get().n, 0);

  s.wake();
  assert.deepEqual(scans(s), []);
});

test("rows put back by a restore are repaired at the next wake", () => {
  const s = storage();
  const hub = s.wake();
  hub.restoreData({ format: 1, tables: { accounts: ["ann", "bob"].map((id) => ({ id, name: id, key: id, session_hash: "", created: 1, last_day: 1 })), friends: [{ owner: "ann", friend: "bob", favourite: 0 }] } });
  s.wake();
  assert.equal(s.db.prepare("SELECT COUNT(*) AS n FROM friends").get().n, 0);
  assert.equal(s.db.prepare("SELECT COUNT(*) AS n FROM requests").get().n, 1);
  assert.equal(s.db.prepare("SELECT COUNT(*) AS n FROM accounts WHERE pid IS NULL").get().n, 0);
});

const crowd = (s, n) => { for (let i = 0; i < n; i++) s.sockets.push(new Socket("p" + i)); return s.sockets; };

test("a status change looks at the player's friends, not at everybody connected", async () => {
  const s = storage();
  const hub = s.wake();
  for (const id of ["p0", "p1", "p2"]) account(s.db, id);
  befriend(s.db, "p0", "p1"); befriend(s.db, "p1", "p0");
  const socks = crowd(s, 500);
  await hub.webSocketMessage(socks[0], JSON.stringify({ t: "state", status: "online", activity: "in_game", realm: "nzoth" }));
  assert.deepEqual(socks[1].sent.map((m) => [m.t, m.u, m.activity, m.realm]), [["presence", "p0", "in_game", "nzoth"]]);
  assert.equal(socks.slice(2).reduce((n, w) => n + (w.reads || 0) + w.sent.length, 0), 0);
});

test("the sweep counts who is playing, without the invisible", async () => {
  const s = storage();
  const hub = s.wake();
  s.sockets.push(new Socket("a", { ac: "in_game" }), new Socket("b", { ac: "in_game" }), new Socket("c", { ac: "in_game", st: "invisible" }), new Socket("d"));
  await hub.alarm();
  assert.equal(s.db.prepare("SELECT peak_game FROM daily").get().peak_game, 2);
});
