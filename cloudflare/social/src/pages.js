// The pages this service renders itself: the sign-in page EqUpdater opens (PKCE), the reset-password page and the verification notice.
// The public account page (sign in, profile, picture, password) is on equadis.dev/account and talks to this service's API. These pages
// have no external scripts, fonts or images, and a strict Content-Security-Policy with a per-response nonce.
import { PRESETS } from "./logic.js";

const CSS = `
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0f1419;color:#e8ecf1;font:15px/1.5 "Segoe UI",system-ui,Arial,sans-serif}
main{max-width:560px;margin:0 auto;padding:28px 16px 60px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:26px 0 8px;color:#9fb3c8}
.card{background:#1a2028;border:1px solid #2a3340;border-radius:8px;padding:18px}label{display:block;margin:10px 0 4px;color:#9aa5b1;font-size:13px}
input[type=text],input[type=password],input[type=email]{width:100%;padding:10px;background:#0f1419;border:1px solid #33404f;border-radius:6px;color:#e8ecf1;font:inherit}
button,.btn{background:#3b82f6;color:#fff;border:0;border-radius:6px;padding:10px 16px;font:inherit;font-weight:600;cursor:pointer;margin-top:12px}
button.alt{background:#2a3340;color:#e8ecf1}button.danger{background:#b3261e}button:disabled{opacity:.5;cursor:default}
a{color:#7db4ff}.msg{margin-top:12px;min-height:1.2em}.bad{color:#ff8a80}.ok{color:#7ee0a0}.dim{color:#9aa5b1;font-size:13px}
.tabs{display:flex;gap:6px;margin-bottom:12px}.tabs button{margin:0;flex:1;background:#2a3340}.tabs button.on{background:#3b82f6}
.grid{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;max-width:380px}.grid button{background:#0f1419;border:2px solid #2a3340;padding:4px;margin:0;border-radius:50%;aspect-ratio:1}
.grid button.sel{border-color:#3b82f6}.grid img{width:100%;height:100%;border-radius:50%;display:block;object-fit:cover}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 0;border-top:1px solid #2a3340}.row:first-child{border-top:0}
#me{display:flex;align-items:center;gap:12px;margin-bottom:6px}#me img{width:56px;height:56px;border-radius:50%;background:#0f1419}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.7);display:none;align-items:center;justify-content:center;z-index:9}.modal.on{display:flex}
.crop{background:#1a2028;border-radius:10px;padding:16px;width:min(360px,94vw);position:relative}.crop .x{position:absolute;top:8px;right:8px;margin:0;padding:2px 10px;background:transparent;font-size:22px;line-height:1}
.pw{position:relative}.pw input{padding-right:40px}.eye{position:absolute;right:2px;top:2px;bottom:2px;width:36px;margin:0;padding:0;display:flex;align-items:center;justify-content:center;background:transparent;color:#9aa5b1}
.eye svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}.eye .slash{display:none}.eye.on .slash{display:inline}.eye:hover{color:#e8ecf1}
canvas{width:100%;height:auto;touch-action:none;cursor:grab;border-radius:6px;background:#000;display:block}`;

function shell(title, body, script, nonce, status = 200) {
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${title} · OctoBot</title><style nonce="${nonce}">${CSS}</style></head><body><main>${body}</main>${script ? `<script nonce="${nonce}">${script}</script>` : ""}</body></html>`;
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
  return shell("OctoBot account", `<div class="card"><h1 class="${tone}">${text}</h1><p><a href="${ACCOUNT_SITE}">Go to your account</a></p></div>`, "", n, status);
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
  const body = `<div class="card"><h1>Choose a new password</h1><form id="f"><label>New password</label>${pw("pw", "new-password", 'minlength="8" maxlength="128"')}
<label>Confirm new password</label>${pw("pw2", "new-password", 'minlength="8" maxlength="128"')}
<button>Set password</button><div class="msg" id="m"></div></form><p><a href="${ACCOUNT_SITE}">Back to sign in</a></p></div>`;
  const script = `${API}${EYES}
const token=new URLSearchParams(location.search).get('token')||'';history.replaceState(null,'',location.pathname);
$('#f').onsubmit=async(e)=>{e.preventDefault();if($('#pw').value!==$('#pw2').value){say($('#m'),'The passwords do not match.');return}
  const r=await api('POST','/v1/auth/reset',{token,password:$('#pw').value});say($('#m'),r.ok?'Password changed. You can sign in now.':r.j.error,r.ok);if(r.ok){$('#pw').value='';$('#pw2').value=''}};`;
  return shell("Reset password", body, script, n);
}

/** The page EqUpdater opens in the browser: sign in (or continue) and hand a one-time code back to the loopback address. */
export function authorizePage() {
  const n = nonce();
  const body = `<div class="card"><h1>Sign in to EqUpdater</h1><p class="dim">Your password goes to OctoBot only. EqUpdater never sees it.</p>
<div id="cont" hidden><p>Signed in as <b id="who"></b>.</p><button id="go">Continue to EqUpdater</button> <button class="alt" id="other">Use a different account</button></div>
<form id="f"><label>Username or email</label><input type="text" id="id" autocomplete="username" required><label>Password</label>${pw("pw", "current-password")}
<button>Sign in</button><p class="dim"><a href="${ACCOUNT_SITE}" target="_blank" rel="noopener">Create an account or reset your password</a></p></form>
<div class="msg" id="m"></div></div>`;
  const script = `${API}${EYES}
const q=Object.fromEntries(new URLSearchParams(location.search));
const base={client_id:q.client_id,redirect_uri:q.redirect_uri,state:q.state,code_challenge:q.code_challenge,code_challenge_method:q.code_challenge_method};
async function finish(extra){const r=await api('POST','/oauth/login',Object.assign({},base,extra));
  if(r.ok&&r.j.redirect){document.body.innerHTML='<main><div class="card"><h1 class="ok">Signed in</h1><p>You can close this tab and return to EqUpdater.</p></div></main>';location.href=r.j.redirect}
  else say($('#m'),r.j.error||'Sign in failed.')}
(async()=>{const r=await api('GET','/v1/account');if(r.ok){$('#who').textContent=r.j.username;$('#cont').hidden=false;$('#f').hidden=true}})();
$('#go').onclick=()=>finish({approve:true});
$('#other').onclick=async()=>{await api('POST','/v1/auth/logout',{});$('#cont').hidden=true;$('#f').hidden=false};
$('#f').onsubmit=(e)=>{e.preventDefault();finish({ident:$('#id').value,password:$('#pw').value})};`;
  return shell("Sign in", body, script, n);
}

export { PRESETS };
