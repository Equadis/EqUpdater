// The account pages: plain HTML served by the Worker itself, so the session cookie is first-party (HttpOnly, SameSite=Strict)
// and no password ever crosses to another origin. No external scripts, fonts or images. A strict Content-Security-Policy with
// a per-response nonce allows only the page's own script. OctoBot's site links here from its account icon.
import { PRESETS } from "./logic.js";

const FACTIONS = {
  Alliance: ["human", "dwarf", "nightelf", "gnome", "highelf"],
  Horde: ["orc", "undead", "tauren", "troll", "goblin"],
};
const LABELS = { human: "Human", dwarf: "Dwarf", nightelf: "Night Elf", gnome: "Gnome", highelf: "High Elf", orc: "Orc", undead: "Undead", tauren: "Tauren", troll: "Troll", goblin: "Goblin" };

const CSS = `
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0f1419;color:#e8ecf1;font:15px/1.5 "Segoe UI",system-ui,Arial,sans-serif}
main{max-width:560px;margin:0 auto;padding:28px 16px 60px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:26px 0 8px;color:#9fb3c8}
.card{background:#1a2028;border:1px solid #2a3340;border-radius:8px;padding:18px}label{display:block;margin:10px 0 4px;color:#9aa5b1;font-size:13px}
input[type=text],input[type=password],input[type=email]{width:100%;padding:10px;background:#0f1419;border:1px solid #33404f;border-radius:6px;color:#e8ecf1;font:inherit}
button,.btn{background:#3b82f6;color:#fff;border:0;border-radius:6px;padding:10px 16px;font:inherit;font-weight:600;cursor:pointer;margin-top:12px}
button.alt{background:#2a3340;color:#e8ecf1}button.danger{background:#b3261e}button:disabled{opacity:.5;cursor:default}
a{color:#7db4ff}.msg{margin-top:12px;min-height:1.2em}.bad{color:#ff8a80}.ok{color:#7ee0a0}.dim{color:#9aa5b1;font-size:13px}
.tabs{display:flex;gap:6px;margin-bottom:12px}.tabs button{margin:0;flex:1;background:#2a3340}.tabs button.on{background:#3b82f6}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(64px,1fr));gap:8px}.grid button{background:#0f1419;border:2px solid #2a3340;padding:4px;margin:0;border-radius:50%;aspect-ratio:1}
.grid button.sel{border-color:#3b82f6}.grid img{width:100%;height:100%;border-radius:50%;display:block;object-fit:cover}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 0;border-top:1px solid #2a3340}.row:first-child{border-top:0}
#me{display:flex;align-items:center;gap:12px;margin-bottom:6px}#me img{width:56px;height:56px;border-radius:50%;background:#0f1419}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.7);display:none;align-items:center;justify-content:center;z-index:9}.modal.on{display:flex}
.crop{background:#1a2028;border-radius:10px;padding:16px;width:min(360px,94vw);position:relative}.crop .x{position:absolute;top:8px;right:8px;margin:0;padding:2px 10px;background:transparent;font-size:22px;line-height:1}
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

const nonce = () => { const b = crypto.getRandomValues(new Uint8Array(12)); let s = ""; for (const x of b) s += String.fromCharCode(x); return btoa(s).replace(/[+/=]/g, ""); };

/** A one-line result page (verification links). */
export function notice(status, text, tone) {
  const n = nonce();
  return shell("OctoBot account", `<div class="card"><h1 class="${tone}">${text}</h1><p><a href="/account">Go to your account</a></p></div>`, "", n, status);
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

const AUTH_FORMS = `
<div class="card" id="auth">
  <h1>OctoBot account</h1><p class="dim">One account for OctoBot and EqUpdater.</p>
  <div class="tabs"><button id="t-in" class="on">Sign in</button><button id="t-new">Create account</button></div>
  <form id="f-in"><label>Username or email</label><input type="text" id="in-id" autocomplete="username" required>
    <label>Password</label><input type="password" id="in-pw" autocomplete="current-password" required>
    <button>Sign in</button> <p class="dim"><a href="#" id="forgot">Forgot password?</a></p><div class="msg" id="m-in"></div></form>
  <form id="f-new" hidden><label>Username</label><input type="text" id="n-user" autocomplete="username" minlength="3" maxlength="20" required>
    <label>Email address</label><input type="email" id="n-mail" autocomplete="email" required>
    <label>Password</label><input type="password" id="n-pw" autocomplete="new-password" minlength="8" maxlength="128" required>
    <button>Create account</button><div class="msg" id="m-new"></div></form>
  <form id="f-forgot" hidden><label>Email address</label><input type="email" id="fg-mail" required>
    <button>Send reset link</button> <button type="button" class="alt" id="fg-back">Back</button><div class="msg" id="m-fg"></div></form>
</div>`;

const AUTH_JS = `
function tab(w){for(const [t,f] of [['in','in'],['new','new']]){$('#t-'+t).className=w===t?'on':'';$('#f-'+f).hidden=w!==f}$('#f-forgot').hidden=true;$('.tabs').hidden=false}
$('#t-in').onclick=()=>tab('in');$('#t-new').onclick=()=>tab('new');
$('#forgot').onclick=(e)=>{e.preventDefault();$('#f-in').hidden=true;$('#f-new').hidden=true;$('.tabs').hidden=true;$('#f-forgot').hidden=false};
$('#fg-back').onclick=()=>tab('in');
$('#f-new').onsubmit=async(e)=>{e.preventDefault();const r=await api('POST','/v1/auth/register',{username:$('#n-user').value,email:$('#n-mail').value,password:$('#n-pw').value});
  say($('#m-new'),r.ok?(r.j.message||'Check your email for the verification link.'):(r.j.error||'Something went wrong.'),r.ok)};
$('#f-forgot').onsubmit=async(e)=>{e.preventDefault();const r=await api('POST','/v1/auth/forgot',{email:$('#fg-mail').value});say($('#m-fg'),r.j.message||'Try again later.',r.ok)};`;

export function accountPage() {
  const n = nonce();
  const presets = Object.entries(FACTIONS).map(([f, races]) => `<h2>${f}</h2><div class="grid">` + races.flatMap((r) => ["male", "female"].map((g) =>
    `<button data-p="${r}_${g}" title="${LABELS[r]} ${g === "male" ? "male" : "female"}"><img alt="${LABELS[r]} ${g}" src="/avatars/${r}_${g}.png"></button>`)).join("")
    + (f === "Alliance" ? `<button data-p="alliance_flag" title="Alliance flag"><img alt="Alliance flag" src="/avatars/alliance_flag.png"></button>` : `<button data-p="horde_flag" title="Horde flag"><img alt="Horde flag" src="/avatars/horde_flag.png"></button>`) + `</div>`).join("");
  const more = `<h2>More</h2><div class="grid">` + [["inky", "Inky"], ["thrall", "Thrall"], ["eye_of_nzoth", "Eye of N'Zoth"], ["varian", "King Varian Wrynn"]].map(([id, t]) =>
    `<button data-p="${id}" title="${t}"><img alt="${t}" src="/avatars/${id}.png"></button>`).join("") + `</div>`;
  const body = `${AUTH_FORMS}
<div id="dash" hidden>
  <div class="card"><div id="me"><img id="me-img" alt=""><div><h1 id="me-name"></h1><div class="dim" id="me-mail"></div></div></div>
    <div id="unv" class="bad" hidden>Your email address is not verified yet. Friends and presence are off until it is.
      <br><button id="resend" class="alt">Resend verification email</button><div class="msg" id="m-resend"></div></div>
    <button class="alt" id="signout">Sign out</button></div>
  <h2>Profile picture</h2><div class="card">${presets}${more}
    <p><button class="alt" id="upload-btn">Upload your own picture…</button><input type="file" id="file" accept="image/png,image/jpeg,image/webp,image/gif" hidden>
    <button class="alt" id="clear-pic">Remove picture</button></p><div class="msg" id="m-pic"></div></div>
  <h2>Username</h2><div class="card"><input type="text" id="u-new" maxlength="20"><button id="u-save">Change username</button><div class="msg" id="m-user"></div></div>
  <h2>Email address</h2><div class="card"><label>New address</label><input type="email" id="e-new"><label>Current password</label><input type="password" id="e-pw" autocomplete="current-password">
    <button id="e-save">Change email address</button><div class="msg" id="m-email"></div></div>
  <h2>Password</h2><div class="card"><label>Current password</label><input type="password" id="p-cur" autocomplete="current-password">
    <label>New password</label><input type="password" id="p-new" autocomplete="new-password" minlength="8"><button id="p-save">Change password</button><div class="msg" id="m-pw"></div></div>
  <h2>Where you are signed in</h2><div class="card" id="sessions"></div><div class="msg" id="m-ses"></div>
  <h2>Delete account</h2><div class="card"><p class="dim">This removes your account, friendships and picture for good. It cannot be undone.</p>
    <label>Password</label><input type="password" id="d-pw" autocomplete="current-password"><button class="danger" id="d-go">Delete my account</button><div class="msg" id="m-del"></div></div>
</div>
<div class="modal" id="crop"><div class="crop"><button class="x" id="c-x" aria-label="Close">×</button><h2 style="margin-top:0">Profile picture</h2>
  <canvas id="cv" width="320" height="320"></canvas><input type="range" id="zoom" min="1" max="4" step="0.01" value="1" style="width:100%;margin-top:10px" aria-label="Zoom">
  <button id="c-save">Save</button><div class="msg" id="m-crop"></div></div></div>`;
  const script = `${API}${AUTH_JS}
function showAuth(){$('#auth').hidden=false;$('#dash').hidden=true}
async function load(){
  const r=await api('GET','/v1/account');
  if(!r.ok){showAuth();return}
  $('#auth').hidden=true;$('#dash').hidden=false;const a=r.j;
  $('#me-name').textContent=a.username;$('#me-mail').textContent=a.email;$('#u-new').value=a.username;$('#unv').hidden=a.verified;
  const av=a.avatar;$('#me-img').src=av.startsWith('preset:')?'/avatars/'+av.slice(7)+'.png':av.startsWith('u:')?'/v1/avatar/'+av.slice(2).split('.')[0]+'/'+av.slice(2).split('.')[1]:'data:image/gif;base64,R0lGODlhAQABAAAAACw=';
  document.querySelectorAll('[data-p]').forEach(b=>b.classList.toggle('sel',av==='preset:'+b.dataset.p));
  sessions();
}
async function sessions(){const r=await api('GET','/v1/account/sessions');const box=$('#sessions');box.textContent='';
  for(const s of r.j.sessions||[]){const d=document.createElement('div');d.className='row';const t=document.createElement('span');
    t.textContent=s.device+(s.current?' (this browser)':'')+' · last used '+new Date(s.last_seen).toLocaleString();d.append(t);
    if(!s.current){const b=document.createElement('button');b.className='alt';b.textContent='Sign out';b.onclick=async()=>{await api('DELETE','/v1/account/sessions/'+encodeURIComponent(s.id));sessions()};d.append(b)}
    box.append(d)}}
$('#f-in').onsubmit=async(e)=>{e.preventDefault();const r=await api('POST','/v1/auth/login',{ident:$('#in-id').value,password:$('#in-pw').value});
  if(r.ok){$('#in-pw').value='';load()}else say($('#m-in'),r.j.error||'Sign in failed.')};
$('#signout').onclick=async()=>{await api('POST','/v1/auth/logout',{});showAuth()};
$('#resend').onclick=async()=>{const r=await api('POST','/v1/auth/resend',{});say($('#m-resend'),r.ok?'Sent. Check your email.':(r.j.error||'Try again later.'),r.ok)};
$('#u-save').onclick=async()=>{const r=await api('PUT','/v1/account/username',{username:$('#u-new').value});say($('#m-user'),r.ok?'Username changed.':r.j.error,r.ok);if(r.ok)load()};
$('#e-save').onclick=async()=>{const r=await api('PUT','/v1/account/email',{email:$('#e-new').value,password:$('#e-pw').value});say($('#m-email'),r.ok?(r.j.message||'Check the new address.'):r.j.error,r.ok);if(r.ok)$('#e-pw').value=''};
$('#p-save').onclick=async()=>{const r=await api('PUT','/v1/account/password',{password:$('#p-new').value,current:$('#p-cur').value});say($('#m-pw'),r.ok?'Password changed. Other devices were signed out.':r.j.error,r.ok);if(r.ok){$('#p-cur').value='';$('#p-new').value=''}};
$('#d-go').onclick=async()=>{if(!confirm('Delete your account for good?'))return;const r=await api('DELETE','/v1/account',{password:$('#d-pw').value});if(r.ok)showAuth();else say($('#m-del'),r.j.error)};
document.querySelectorAll('[data-p]').forEach(b=>b.onclick=async()=>{const r=await api('PUT','/v1/account/avatar',{preset:b.dataset.p});say($('#m-pic'),r.ok?'Picture saved.':r.j.error,r.ok);if(r.ok)load()});
$('#clear-pic').onclick=async()=>{const r=await api('PUT','/v1/account/avatar',{preset:''});if(r.ok)load()};
// ── the cropper: a square editing area, a circular preview, the area outside the circle dimmed ──
const cv=$('#cv'),cx=cv.getContext('2d'),S=320;let img=null,zoom=1,ox=0,oy=0,drag=null;
function base(){return S/Math.min(img.width,img.height)}
function clamp(){const w=img.width*base()*zoom,h=img.height*base()*zoom;ox=Math.min(0,Math.max(S-w,ox));oy=Math.min(0,Math.max(S-h,oy))}
function draw(){cx.clearRect(0,0,S,S);if(!img)return;clamp();cx.drawImage(img,ox,oy,img.width*base()*zoom,img.height*base()*zoom);
  cx.save();cx.fillStyle='rgba(0,0,0,.62)';cx.beginPath();cx.rect(0,0,S,S);cx.arc(S/2,S/2,S/2-6,0,Math.PI*2,true);cx.fill('evenodd');cx.restore();
  cx.strokeStyle='#fff';cx.lineWidth=2;cx.beginPath();cx.arc(S/2,S/2,S/2-6,0,Math.PI*2);cx.stroke()}
$('#upload-btn').onclick=()=>$('#file').click();
$('#file').onchange=()=>{const f=$('#file').files[0];$('#file').value='';if(!f)return;if(f.size>12*1024*1024){say($('#m-pic'),'Choose a picture under 12 MB.');return}
  const i=new Image();i.onload=()=>{img=i;zoom=1;$('#zoom').value=1;ox=(S-i.width*base())/2;oy=(S-i.height*base())/2;$('#crop').classList.add('on');say($('#m-crop'),'');draw()};
  i.onerror=()=>say($('#m-pic'),'That file is not a picture this browser can open.');i.src=URL.createObjectURL(f)};
$('#zoom').oninput=()=>{const old=zoom,cxs=S/2;zoom=Number($('#zoom').value);const k=zoom/old;ox=cxs-(cxs-ox)*k;oy=cxs-(cxs-oy)*k;draw()};
cv.onpointerdown=(e)=>{drag={x:e.clientX,y:e.clientY,ox,oy};cv.setPointerCapture(e.pointerId);cv.style.cursor='grabbing'};
cv.onpointermove=(e)=>{if(!drag)return;const k=S/cv.getBoundingClientRect().width;ox=drag.ox+(e.clientX-drag.x)*k;oy=drag.oy+(e.clientY-drag.y)*k;draw()};
cv.onpointerup=()=>{drag=null;cv.style.cursor='grab'};
const closeCrop=()=>{$('#crop').classList.remove('on');img=null};
$('#c-x').onclick=closeCrop;document.addEventListener('keydown',(e)=>{if(e.key==='Escape')closeCrop()});
$('#c-save').onclick=async()=>{const out=document.createElement('canvas');out.width=out.height=256;const o=out.getContext('2d');const k=256/S;
  o.drawImage(img,ox*k,oy*k,img.width*base()*zoom*k,img.height*base()*zoom*k);
  const blob=await new Promise(r=>out.toBlob(r,'image/png'));const r=await api('PUT','/v1/account/avatar',await blob.arrayBuffer(),'image/png');
  if(r.ok){closeCrop();say($('#m-pic'),'Picture saved.',true);load()}else say($('#m-crop'),r.j.error||'Could not save the picture.')};
load();`;
  return shell("Account", body, script, n);
}

export function resetPage() {
  const n = nonce();
  const body = `<div class="card"><h1>Choose a new password</h1><form id="f"><label>New password</label><input type="password" id="pw" autocomplete="new-password" minlength="8" maxlength="128" required>
<button>Set password</button><div class="msg" id="m"></div></form><p><a href="/account">Back to sign in</a></p></div>`;
  const script = `${API}
const token=new URLSearchParams(location.search).get('token')||'';history.replaceState(null,'',location.pathname);
$('#f').onsubmit=async(e)=>{e.preventDefault();const r=await api('POST','/v1/auth/reset',{token,password:$('#pw').value});say($('#m'),r.ok?'Password changed. You can sign in now.':r.j.error,r.ok);if(r.ok)$('#pw').value=''};`;
  return shell("Reset password", body, script, n);
}

/** The page EqUpdater opens in the browser: sign in (or continue) and hand a one-time code back to the loopback address. */
export function authorizePage() {
  const n = nonce();
  const body = `<div class="card"><h1>Sign in to EqUpdater</h1><p class="dim">Your password goes to OctoBot only. EqUpdater never sees it.</p>
<div id="cont" hidden><p>Signed in as <b id="who"></b>.</p><button id="go">Continue to EqUpdater</button> <button class="alt" id="other">Use a different account</button></div>
<form id="f"><label>Username or email</label><input type="text" id="id" autocomplete="username" required><label>Password</label><input type="password" id="pw" autocomplete="current-password" required>
<button>Sign in</button><p class="dim"><a href="/account" target="_blank" rel="noopener">Create an account or reset your password</a></p></form>
<div class="msg" id="m"></div></div>`;
  const script = `${API}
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
