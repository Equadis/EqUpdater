// The pages this service renders itself: the sign-in page EqUpdater opens (PKCE), the reset-password page and the verification notice.
// The public account page (sign in, profile, picture, password) is on equadis.dev/account and talks to this service's API. These pages
// look like the launcher (skins/bubbles), have no external scripts, fonts or images, and a strict Content-Security-Policy with a per-response nonce.
import { PRESETS } from "./logic.js";

// Colours and corners are the launcher's (skins/bubbles/theme.json); equadis.dev has the same ones in its themes.css.
const CSS = `
@font-face{font-family:"Arial Rounded";font-weight:700;src:local("Arial Rounded MT Bold"),local("Arial Rounded MT Std Bold"),local("ArialRoundedMTBold")}
:root{color-scheme:dark;--title:"Arial Rounded","Nunito","Varela Round","Segoe UI",system-ui,Arial,sans-serif}*{box-sizing:border-box}[hidden]{display:none!important}
html{background:#06132d}body{margin:0;min-height:100vh;color:#f6f3ea;font:14px/1.5 Arial,Helvetica,sans-serif}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:linear-gradient(#06132d,transparent 120px),linear-gradient(transparent calc(100% - 200px),#06132d),url(/theme/ocean.webp) center/cover}
main{max-width:480px;margin:0 auto;padding:32px 16px 60px}
header{display:flex;align-items:center;gap:14px;margin:0 0 22px}header img{display:block}
.brand{color:#b7cae6;font-size:11px;font-weight:700;letter-spacing:.14em;line-height:14px}header b{display:block;margin-top:3px;font:700 27px/1.15 var(--title)}
h1{display:flex;align-items:center;gap:10px;margin:0 0 10px;font:700 20px/1.25 var(--title)}h1 svg{width:24px;height:24px;flex:none;color:#eec626}
svg{fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.card{background:rgba(13,47,99,.8);border:1px solid #3f6ea8;border-radius:16px;padding:20px 22px}label{display:block;margin:14px 0 6px}
input{width:100%;height:40px;padding:8px 18px;background:#0a2349;border:1px solid #3f6ea8;border-radius:999px;color:#f6f3ea;font:15px Arial,Helvetica,sans-serif}
input:hover,input:focus-visible{border-color:#eec626}:focus-visible{outline:2px solid #f6db6a;outline-offset:2px}
button,.btn{display:block;width:100%;min-height:40px;margin-top:20px;padding:8px 20px;background:#eec626;border:1px solid #f6db6a;border-radius:999px;color:#152033;font:700 14px/1.5 var(--title);text-align:center;text-decoration:none;cursor:pointer;transition:background-color .12s ease}
button:hover,.btn:hover{background:#f6db6a}button:active,.btn:active{background:#d4ad12}
button.alt,.btn.alt{margin-top:8px;background:#1f66bd;border-color:#5b9bea;color:#fff}button.alt:hover,.btn.alt:hover{background:#2f7bd8}button:disabled{opacity:.5;cursor:default}
a{color:#eec626}a:hover{color:#f6db6a}.msg{margin-top:12px;min-height:1.2em}.msg:empty{margin:0;min-height:0}.bad{color:#ff9d92}.ok{color:#7ce69a}h1.bad svg{color:#ff9d92}h1.ok svg{color:#7ce69a}
.dim{color:#b7cae6}.links{margin:16px 0 0;text-align:center}
.pw{position:relative}.pw input{padding-right:48px}.eye{position:absolute;right:4px;top:0;width:40px;margin:0;padding:0;display:flex;align-items:center;justify-content:center;background:transparent;border:0;color:#b7cae6}
.eye:hover,.eye:active{background:transparent;color:#f6db6a}.eye svg{width:20px;height:20px}.eye .slash{display:none}.eye.on .slash{display:inline}
@media(prefers-reduced-motion:reduce){body::before{background:linear-gradient(#06132d,transparent 120px),linear-gradient(transparent calc(100% - 200px),#06132d),url(/theme/ocean-still.jpg) center/cover}button,.btn{transition:none}}`;

// The launcher's line icons (24 by 24, drawn in the heading's colour).
const icon = (paths) => `<svg viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;
const USER = icon('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>');
const LOCK = icon('<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>');
const CHECK = icon('<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>');
const ALERT = icon('<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5v.1"/>');
const HEADER = `<header><img src="/theme/octobot.png" width="48" height="48" alt=""><div><div class="brand">OCTOBOT</div><b>Your account</b></div></header>`;

function shell(title, body, script, nonce, status = 200) {
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${title} · OctoBot</title><style nonce="${nonce}">${CSS}</style></head><body><main>${HEADER}${body}</main>${script ? `<script nonce="${nonce}">${script}</script>` : ""}</body></html>`;
  return new Response(html, { status, headers: {
    "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "content-security-policy": `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; img-src 'self' blob: data:; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'`,
  } });
}

/** Where people manage their account: the public page on equadis.dev. This service only answers its API and the three pages below. */
export const ACCOUNT_SITE = "https://equadis.dev/account";

/** A password field with its show/hide eye (hidden by default). */
const EYE = `<button type="button" class="eye" aria-label="Show password"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="M4 4l16 16"/></svg></button>`;
const pw = (id, autocomplete, extra = "") => `<div class="pw"><input type="password" id="${id}" autocomplete="${autocomplete}" ${extra} required>${EYE}</div>`;
const EYES = `document.querySelectorAll('.pw').forEach(function(w){var i=w.querySelector('input'),b=w.querySelector('.eye');
  var set=function(v){i.type=v?'text':'password';var t=v?'Hide password':'Show password';b.setAttribute('aria-label',t);b.title=t;b.setAttribute('aria-pressed',v);b.classList.toggle('on',v)};
  set(false);b.onclick=function(){set(i.type==='password');i.focus()}});`;

const nonce = () => { const b = crypto.getRandomValues(new Uint8Array(12)); let s = ""; for (const x of b) s += String.fromCharCode(x); return btoa(s).replace(/[+/=]/g, ""); };

/** A one-line result page (verification links). */
export function notice(status, text, tone) {
  const n = nonce();
  return shell("OctoBot account", `<div class="card"><h1 class="${tone}">${tone === "bad" ? ALERT : CHECK}<span>${text}</span></h1><a class="btn" href="${ACCOUNT_SITE}">Go to your account</a></div>`, "", n, status);
}

// The helper every page script starts with: JSON calls that always carry the header the server requires on cookie sessions.
const API = `
const $=(s)=>document.querySelector(s);
async function api(method,path,body,raw){
  const r=await fetch(path,{method,credentials:'same-origin',headers:Object.assign({'x-requested-with':'octobot'},raw?{'content-type':raw}:body?{'content-type':'application/json'}:{}),body:raw?body:body?JSON.stringify(body):undefined});
  let j={};try{j=await r.json()}catch(e){}
  return {ok:r.ok,status:r.status,j};
}
function say(el,text,ok){el.textContent=text||'';el.className='msg '+(ok?'ok':'bad')}`;

export function resetPage() {
  const n = nonce();
  const body = `<div class="card"><h1>${LOCK}Choose a new password</h1><form id="f"><label for="pw">New password</label>${pw("pw", "new-password", 'minlength="8" maxlength="128"')}
<label for="pw2">Confirm new password</label>${pw("pw2", "new-password", 'minlength="8" maxlength="128"')}
<button>Set password</button><div class="msg" id="m"></div></form><p class="links"><a href="${ACCOUNT_SITE}">Back to sign in</a></p></div>`;
  const script = `${API}${EYES}
const token=new URLSearchParams(location.search).get('token')||'';history.replaceState(null,'',location.pathname);
$('#f').onsubmit=async(e)=>{e.preventDefault();if($('#pw').value!==$('#pw2').value){say($('#m'),'The passwords do not match.');return}
  const r=await api('POST','/v1/auth/reset',{token,password:$('#pw').value});say($('#m'),r.ok?'Password changed. You can sign in now.':r.j.error,r.ok);if(r.ok){$('#pw').value='';$('#pw2').value=''}};`;
  return shell("Reset password", body, script, n);
}

/** The page EqUpdater opens in the browser: sign in (or continue) and hand a one-time code back to the loopback address. */
export function authorizePage() {
  const n = nonce();
  const body = `<div class="card"><h1>${USER}Sign in to EqUpdater</h1><p class="dim">Your password goes to OctoBot only. EqUpdater never sees it.</p>
<div id="cont" hidden><p>Signed in as <b id="who"></b>.</p><button id="go">Continue to EqUpdater</button><button class="alt" id="other">Use a different account</button></div>
<form id="f"><label for="id">Username or email</label><input type="text" id="id" autocomplete="username" required><label for="pw">Password</label>${pw("pw", "current-password")}
<button>Sign in</button><p class="links"><a href="${ACCOUNT_SITE}" target="_blank" rel="noopener">Create an account or reset your password</a></p></form>
<div class="msg" id="m"></div></div>`;
  const script = `${API}${EYES}
const q=Object.fromEntries(new URLSearchParams(location.search));
const base={client_id:q.client_id,redirect_uri:q.redirect_uri,state:q.state,code_challenge:q.code_challenge,code_challenge_method:q.code_challenge_method};
async function finish(extra){const r=await api('POST','/oauth/login',Object.assign({},base,extra));
  if(r.ok&&r.j.redirect){$('.card').innerHTML='<h1 class="ok">${CHECK}Signed in</h1><p>You can close this tab and return to EqUpdater.</p>';location.href=r.j.redirect}
  else say($('#m'),r.j.error||'Sign in failed.')}
(async()=>{const r=await api('GET','/v1/account');if(r.ok){$('#who').textContent=r.j.username;$('#cont').hidden=false;$('#f').hidden=true}})();
$('#go').onclick=()=>finish({approve:true});
$('#other').onclick=async()=>{await api('POST','/v1/auth/logout',{});$('#cont').hidden=true;$('#f').hidden=false};
$('#f').onsubmit=(e)=>{e.preventDefault();finish({ident:$('#id').value,password:$('#pw').value})};`;
  return shell("Sign in", body, script, n);
}

export { PRESETS };
