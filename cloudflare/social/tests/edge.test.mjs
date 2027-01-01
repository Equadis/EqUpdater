import test from "node:test";
import assert from "node:assert/strict";
import { edge } from "./object.mjs";

/** The edge with an object that counts what reaches it. `limits`: the names of rate limits that refuse. */
function world(answer = () => new Response("{}", { status: 200 }), limits = []) {
  const seen = [];
  const limit = (name) => ({ limit: async () => ({ success: !limits.includes(name) }) });
  const env = {
    INTERNAL_KEY: "k", HTTP_LIMIT: limit("HTTP_LIMIT"), WS_LIMIT: limit("WS_LIMIT"), PASSWORD_LIMIT: limit("PASSWORD_LIMIT"),
    HUB: { idFromName: (n) => n, get: () => ({ fetch: async (r) => { seen.push(r.method + " " + new URL(r.url).pathname); return answer(r); } }) },
  };
  const ask = (method, path, body) => edge.fetch(new Request("https://accounts.test" + path, { method, headers: { authorization: "Bearer t" }, body: body && JSON.stringify(body) }), env);
  return { seen, ask };
}

test("an address that tries passwords too fast is refused before one is hashed", async () => {
  const w = world(undefined, ["PASSWORD_LIMIT"]);
  for (const [method, path] of [["POST", "/v1/auth/login"], ["POST", "/oauth/login"], ["POST", "/v1/auth/register"], ["POST", "/v1/auth/reset"],
    ["PUT", "/v1/account/password"], ["PUT", "/v1/account/email"], ["DELETE", "/v1/account"]]) {
    const started = performance.now();
    const r = await w.ask(method, path, { ident: "ann", password: "correct horse", current: "x" });
    assert.equal(r.status, 429, path);
    assert.equal(r.headers.get("retry-after"), "60");
    assert.ok(performance.now() - started < 50, path + " took the time of a hash");
  }
  assert.deepEqual(w.seen, []);
});

test("everything else an account does is not held by the password limit", async () => {
  const w = world(undefined, ["PASSWORD_LIMIT"]);
  for (const [method, path] of [["GET", "/oauth/userinfo"], ["POST", "/oauth/token"], ["GET", "/v1/account"], ["POST", "/v1/friends"], ["GET", "/v1/sync"]]) {
    assert.equal((await w.ask(method, path, method === "POST" ? {} : undefined)).status, 200, path);
  }
  assert.equal(w.seen.length, 5);
});

test("once the service is paused for the day the object is left alone until it resumes", async () => {
  const pausedAnswer = () => new Response('{"error":"daily limit","reason":"daily_requests"}', { status: 503, headers: { "retry-after": "1", "x-paused": "1" } });
  const w = world(pausedAnswer);
  const first = await w.ask("GET", "/oauth/userinfo"), second = await w.ask("GET", "/v1/account");
  for (const r of [first, second]) {
    assert.equal(r.status, 503);
    assert.ok(Number(r.headers.get("retry-after")) >= 1);
    assert.equal((await r.json()).reason, "daily_requests");
  }
  assert.deepEqual(w.seen, ["GET /oauth/userinfo"]);
  await w.ask("GET", "/v1/admin/metrics");                                      // the operator can still look
  assert.equal(w.seen.length, 2);

  await new Promise((done) => setTimeout(done, 1100));
  const open = world();
  assert.equal((await open.ask("GET", "/v1/account")).status, 200);
});

test("a refusal for another reason does not pause anybody", async () => {
  const w = world(() => new Response('{"error":"full","reason":"connections_full"}', { status: 503, headers: { "retry-after": "120" } }));
  await w.ask("GET", "/v1/account"); await w.ask("GET", "/v1/account");
  assert.equal(w.seen.length, 2);
});
