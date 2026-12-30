import test from "node:test";
import assert from "node:assert/strict";
import { storage } from "./object.mjs";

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
