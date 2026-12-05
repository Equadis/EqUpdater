import test from "node:test";
import assert from "node:assert/strict";
import { mailLimit, mailStatus, sendMail } from "../src/mail.js";

// A hub with just what sendMail touches.
const hub = () => { const n = { v: 0 }; return { today: () => 1, q: (sql) => (/SELECT n/.test(sql) ? [{ n: n.v }] : (n.v++, [])) }; };
const msg = { to: "someone@example.com", subject: "s", html: "<p>x</p>", text: "x" };
const SECRET = "re_SECRET_KEY_VALUE";

async function withFetch(impl, fn) {
  const real = globalThis.fetch, log = console.log, lines = [];
  globalThis.fetch = impl;
  console.log = (...a) => lines.push(a.join(" "));
  try { return await fn(lines); } finally { globalThis.fetch = real; console.log = log; }
}

test("switched off, or no key: not sent, and the answer says which", async () => {
  await withFetch(() => assert.fail("must not call out"), async () => {
    assert.equal((await sendMail({ MAIL_MODE: "off" }, hub(), msg)).reason, "not_configured");
    assert.equal((await sendMail({ MAIL_MODE: "resend" }, hub(), msg)).reason, "no_key");
  });
});

test("an accepted message is ok; the call carries the key and the configured sender", async () => {
  let seen;
  await withFetch(async (url, init) => { seen = { url, init }; return new Response("{}", { status: 200 }); }, async () => {
    const r = await sendMail({ MAIL_MODE: "resend", RESEND_API_KEY: SECRET, MAIL_FROM: "OctoBot <noreply@mail.equadis.dev>" }, hub(), msg);
    assert.equal(r.ok, true);
  });
  assert.equal(seen.url, "https://api.resend.com/emails");
  assert.equal(seen.init.headers.authorization, "Bearer " + SECRET);
  assert.equal(JSON.parse(seen.init.body).from, "OctoBot <noreply@mail.equadis.dev>");
});

test("a refusal is classified, and neither the key nor the address reaches the log", async () => {
  for (const [status, name, reason] of [[403, "validation_error", "rejected_auth"], [401, "invalid_api_key", "rejected_auth"], [429, "rate_limit_exceeded", "rate_limited"], [422, "validation_error", "refused"]]) {
    await withFetch(async () => new Response(JSON.stringify({ name, message: "The someone@example.com domain is not verified", statusCode: status }), { status }), async (lines) => {
      const r = await sendMail({ MAIL_MODE: "resend", RESEND_API_KEY: SECRET }, hub(), msg);
      assert.deepEqual([r.ok, r.reason], [false, reason]);
      const log = lines.join("\n");
      assert.ok(log.includes(name) && log.includes(String(status)), log);
      assert.ok(!log.includes(SECRET) && !log.includes("someone@") && !log.includes("not verified"), log);
    });
  }
});

test("an unreachable service is reported, not thrown", async () => {
  await withFetch(async () => { throw new TypeError("network"); }, async () => {
    assert.equal((await sendMail({ MAIL_MODE: "resend", RESEND_API_KEY: SECRET }, hub(), msg)).reason, "unreachable");
  });
});

test("the daily cap stops sending before the vendor's limit", async () => {
  const h = { today: () => 1, q: (sql) => (/SELECT n/.test(sql) ? [{ n: 80 }] : []) };
  await withFetch(() => assert.fail("must not call out"), async () => {
    assert.equal((await sendMail({ MAIL_MODE: "resend", RESEND_API_KEY: SECRET }, h, msg)).reason, "daily_cap");
  });
});

test("the status report never contains the key", () => {
  const s = mailStatus({ MAIL_MODE: "resend", RESEND_API_KEY: SECRET, MAIL_FROM: "x" }, 3);
  assert.deepEqual([s.mode, s.keyConfigured, s.sentToday], ["resend", true, 3]);
  assert.ok(!JSON.stringify(s).includes(SECRET));
});

test("sign-up mail stops short of the daily cap so resets keep room; the monthly cap stops both", async () => {
  const at = (today, month) => ({ today: () => 100, q: (sql) => (/SELECT n/.test(sql) ? [{ n: today }] : /SUM/.test(sql) ? [{ total: month }] : []) });
  const env = { MAIL_MODE: "resend", MAIL_DAILY_CAP: "95", MAIL_RECOVERY_RESERVE: "20", MAIL_MONTHLY_CAP: "2900" };
  assert.equal(mailLimit(env, at(75, 75), true), "daily_cap");
  assert.equal(mailLimit(env, at(75, 75), false), "");
  assert.equal(mailLimit(env, at(95, 95), false), "daily_cap");
  assert.equal(mailLimit(env, at(0, 2900), false), "monthly_cap");
});
