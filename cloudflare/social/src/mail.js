// Transactional email. One provider (Resend, free tier: 100 a day, 3,000 a month), reached by one HTTPS call with an API key
// kept as a Worker secret. Modes (var MAIL_MODE): "resend" sends; "capture" stores the message in the object's outbox for the
// test suite (only when TEST_OUTBOX=1, never on a public deployment); anything else sends nothing and says so.
// A daily cap (MAIL_DAILY_CAP, default 80) stays under the free tier's 100 a day so the account is never throttled by the vendor.

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** The one-button message. `button` is the label, `url` the single-use link. */
export function buttonMail({ to, subject, heading, intro, button, url, outro }) {
  const html = `<!doctype html><html><body style="margin:0;background:#101418;font-family:Segoe UI,Arial,sans-serif;color:#e8ecf1">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 12px">
<table width="480" cellpadding="0" cellspacing="0" style="background:#1a2028;border-radius:8px;padding:28px">
<tr><td style="font-size:20px;font-weight:600;padding-bottom:12px">${esc(heading)}</td></tr>
<tr><td style="font-size:15px;line-height:1.5;padding-bottom:24px">${esc(intro)}</td></tr>
<tr><td align="center" style="padding-bottom:24px"><a href="${esc(url)}" style="display:inline-block;background:#3b82f6;color:#fff;text-decoration:none;font-weight:600;font-size:16px;padding:14px 28px;border-radius:6px">${esc(button)}</a></td></tr>
<tr><td style="font-size:13px;line-height:1.5;color:#9aa5b1">${esc(outro)}</td></tr>
</table></td></tr></table></body></html>`;
  const text = `${heading}\n\n${intro}\n\n${button}: ${url}\n\n${outro}\n`;
  return { to, subject, html, text };
}

/** Why no mail can go out right now ("" when it can): the caps keep the account inside the provider's plan. Sign-up mails stop
 *  `MAIL_RECOVERY_RESERVE` short of the daily cap, so password resets and resends still have room on a busy day. */
export function mailLimit(env, hub, signup = false) {
  if (env.MAIL_MODE === "capture" && !env.MAIL_DAILY_CAP) return "";
  const day = hub.today(), cap = Number(env.MAIL_DAILY_CAP || 80), month = Number(env.MAIL_MONTHLY_CAP || 2900);
  const sent = (hub.q("SELECT n FROM mail_daily WHERE day = ?", day)[0] || {}).n || 0;
  if (sent >= (signup ? cap - Number(env.MAIL_RECOVERY_RESERVE || 0) : cap)) return "daily_cap";
  const recent = (hub.q("SELECT SUM(n) AS total FROM mail_daily WHERE day > ?", day - 30)[0] || {}).total || 0;
  return recent >= month ? "monthly_cap" : "";
}

export const LIMIT_TEXT = {
  daily_cap: "The daily email limit was reached. Try again tomorrow.",
  monthly_cap: "The monthly email limit was reached. Try again in a few days.",
};

export async function sendMail(env, hub, msg, { signup = false } = {}) {
  const mode = env.MAIL_MODE || "off";
  if (mode === "capture") {
    if (env.TEST_OUTBOX !== "1") return { ok: false, error: "capture is for tests only" };
    const full = mailLimit(env, hub, signup);
    if (full) return fail(full, LIMIT_TEXT[full], {});
    hub.q("INSERT INTO mail_daily (day, n) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1", hub.today());
    hub.q("INSERT INTO outbox (to_addr, subject, body, created) VALUES (?,?,?,?)", msg.to, msg.subject, msg.text, Date.now());
    return { ok: true };
  }
  if (mode !== "resend") return fail("not_configured", "Email sending is switched off on this service.", { mode });
  if (!env.RESEND_API_KEY) return fail("no_key", "Email sending is not set up on this service yet.", { mode });
  const day = hub.today();
  const full = mailLimit(env, hub, signup);
  if (full) return fail(full, LIMIT_TEXT[full], {});
  hub.q("INSERT INTO mail_daily (day, n) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1", day);
  let res;
  try {
    res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { authorization: "Bearer " + env.RESEND_API_KEY, "content-type": "application/json" },
      body: JSON.stringify({ from: env.MAIL_FROM || "OctoBot <onboarding@resend.dev>", to: [msg.to], subject: msg.subject, html: msg.html, text: msg.text }),
    });
  } catch { return fail("unreachable", "The email service could not be reached.", {}); }
  if (res.ok) { console.log(JSON.stringify({ mail: "sent", status: res.status, domain: domainOf(msg.to) })); return { ok: true }; }
  // Resend answers {name, message, statusCode}: the NAME ("validation_error", "invalid_api_key", "rate_limit_exceeded" ...) and the status
  // say what to fix; the message can quote the address, so only the name is logged. No key, no address, no body of the mail.
  let name = "";
  try { name = String((await res.json()).name || "").slice(0, 60); } catch { /* no body */ }
  if (res.status === 401 || res.status === 403) return fail("rejected_auth", "The email service did not accept this service's credentials or sender domain.", { status: res.status, name });
  if (res.status === 429 && /quota/.test(name)) { const q = /month/.test(name) ? "monthly_cap" : "daily_cap"; return fail(q, LIMIT_TEXT[q], { status: res.status, name }); }
  if (res.status === 429) return fail("rate_limited", "The email service is busy. Try again in a few minutes.", { status: res.status, name });
  return fail("refused", "The email service refused the message.", { status: res.status, name });
}

const domainOf = (addr) => String(addr).split("@")[1] || "";

/** One failed send: a line in the Worker log (wrangler tail / dashboard logs) with the reason and nothing private, and the answer. */
function fail(reason, error, detail) {
  console.log(JSON.stringify({ mail: "failed", reason, ...detail }));
  return { ok: false, error, reason };
}

/** What the mail setup looks like, with no secret in it (the admin page uses this). */
export function mailStatus(env, sentToday, sent30Days = 0) {
  return { mode: env.MAIL_MODE || "off", keyConfigured: !!env.RESEND_API_KEY, from: env.MAIL_FROM || "", dailyCap: Number(env.MAIL_DAILY_CAP || 80), sentToday,
    monthlyCap: Number(env.MAIL_MONTHLY_CAP || 2900), sent30Days, recoveryReserve: Number(env.MAIL_RECOVERY_RESERVE || 0) };
}
