// Password hashing for the account service. scrypt (N=2^15, r=8, p=3: one of OWASP's equivalent settings, 32 MiB), a random
// 16-byte salt per password, a stored format that names its own parameters so they can be raised later.
//
// It runs in the stateless edge Worker, never inside the Durable Object: one hash takes a few hundred milliseconds of
// CPU, and the object serves everybody's presence from a single thread. The Worker's CPU limit on the Free plan is
// 10 ms; on Workers Paid it is 30 s (wrangler.toml sets limits.cpu_ms), and CPU time beyond the included amount costs
// $0.02 per million CPU-ms: 10,000 sign-ins a month is about 3,000 CPU-seconds, far inside the included 30 million ms.
import { scrypt } from "@noble/hashes/scrypt.js";

const N_LOG2 = 15, R = 8, P = 3, DK = 32;
export const MIN_LENGTH = 8, MAX_LENGTH = 128;                       // the upper bound keeps one request's CPU bounded

const b64 = (u8) => { let s = ""; for (const b of u8) s += String.fromCharCode(b); return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
const unb64 = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

function derive(password, salt, nLog2, r, p) {
  return scrypt(new TextEncoder().encode(password.normalize("NFKC")), salt, { N: 2 ** nLog2, r, p, dkLen: DK });
}

export function hashPassword(password) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  return `s1$${N_LOG2}$${R}$${P}$${b64(salt)}$${b64(derive(password, salt, N_LOG2, R, P))}`;
}

export function verifyPassword(password, stored) {
  const parts = String(stored || "").split("$");
  if (parts.length !== 6 || parts[0] !== "s1") return false;
  const [, n, r, p, salt, want] = parts;
  let got;
  try { got = b64(derive(password, unb64(salt), Number(n), Number(r), Number(p))); } catch { return false; }
  if (got.length !== want.length) return false;
  let diff = 0;
  for (let i = 0; i < got.length; i++) diff |= got.charCodeAt(i) ^ want.charCodeAt(i);
  return diff === 0;
}

/** Hashed once at start-up and compared against when the account does not exist, so unknown and known names cost the same. */
let dummy = "";
export function dummyHash() { return dummy || (dummy = hashPassword("not-a-real-password-" + b64(crypto.getRandomValues(new Uint8Array(8))))); }

export function passwordProblem(password, username = "", email = "") {
  if (typeof password !== "string" || password.length < MIN_LENGTH) return `A password is at least ${MIN_LENGTH} characters.`;
  if (password.length > MAX_LENGTH) return `A password is at most ${MAX_LENGTH} characters.`;
  const low = password.toLowerCase();
  if ((username && low === username.toLowerCase()) || (email && low === email.toLowerCase())) return "The password must not be your username or email address.";
  return "";
}
