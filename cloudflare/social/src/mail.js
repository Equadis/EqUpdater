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

export async function sendMail(env, hub, msg) {
  const mode = env.MAIL_MODE || "off";
  if (mode === "capture") {
    if (env.TEST_OUTBOX !== "1") return { ok: false, error: "capture is for tests only" };
    hub.q("INSERT INTO outbox (to_addr, subject, body, created) VALUES (?,?,?,?)", msg.to, msg.subject, msg.text, Date.now());
    return { ok: true };
  }
  if (mode !== "resend" || !env.RESEND_API_KEY) return { ok: false, error: "email is not configured" };
  const day = hub.today();
  const sent = (hub.q("SELECT n FROM mail_daily WHERE day = ?", day)[0] || {}).n || 0;
  if (sent >= Number(env.MAIL_DAILY_CAP || 80)) return { ok: false, error: "The daily email limit was reached. Try again tomorrow." };
  hub.q("INSERT INTO mail_daily (day, n) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1", day);
  let res;
  try {
    res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { authorization: "Bearer " + env.RESEND_API_KEY, "content-type": "application/json" },
      body: JSON.stringify({ from: env.MAIL_FROM || "OctoBot <onboarding@resend.dev>", to: [msg.to], subject: msg.subject, html: msg.html, text: msg.text }),
    });
  } catch { return { ok: false, error: "The email service could not be reached." }; }
  return res.ok ? { ok: true } : { ok: false, error: "The email service refused the message." };
}
