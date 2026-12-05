// Avatar uploads. The browser crops and scales to exactly 256x256 and sends a PNG; the server does not trust that.
// It parses the file, checks every chunk's CRC, accepts only what an avatar needs (8-bit RGB or RGBA, not interlaced,
// exactly 256x256), inflates the pixel data to prove it is a real image of the right size, and writes a NEW file
// containing only the critical chunks. Every other chunk (text, EXIF, colour profiles, timestamps, anything unknown)
// is dropped, so no metadata survives. Any other format (JPEG, GIF, WebP, SVG, ...) is refused: those are the formats
// with scripting or parser-bug history, and a PNG made by a canvas needs none of it.
export const AVATAR_SIZE = 256;
export const MAX_AVATAR_BYTES = 150 * 1024;

const SIG = [137, 80, 78, 71, 13, 10, 26, 10];
const KEEP = new Set(["IHDR", "IDAT", "IEND"]);                      // 8-bit RGB/RGBA has no palette to keep

let table;
function crc32(bytes) {
  if (!table) { table = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; table[n] = c >>> 0; } }
  let c = 0xffffffff;
  for (const b of bytes) c = table[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const put32 = (b, o, v) => { b[o] = v >>> 24; b[o + 1] = (v >>> 16) & 255; b[o + 2] = (v >>> 8) & 255; b[o + 3] = v & 255; };

async function inflatedLength(parts) {
  const total = parts.reduce((n, p) => n + p.length, 0);
  const joined = new Uint8Array(total);
  let o = 0;
  for (const p of parts) { joined.set(p, o); o += p.length; }
  const stream = new Blob([joined]).stream().pipeThrough(new DecompressionStream("deflate"));
  const reader = stream.getReader();
  let n = 0;
  const limit = AVATAR_SIZE * (1 + AVATAR_SIZE * 4) + 1;               // never inflate more than the largest valid image
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    n += value.length;
    if (n > limit) { await reader.cancel(); return -1; }
  }
  return n;
}

/** The sanitised PNG bytes, or {error}. */
export async function cleanAvatar(input) {
  const b = input instanceof Uint8Array ? input : new Uint8Array(input);
  if (b.length < 40 || b.length > MAX_AVATAR_BYTES) return { error: "The picture must be a PNG under 150 KB." };
  for (let i = 0; i < 8; i++) if (b[i] !== SIG[i]) return { error: "Only PNG pictures are accepted." };
  const kept = [];
  const idat = [];
  let o = 8, ihdr = null, sawEnd = false;
  while (o + 12 <= b.length && !sawEnd) {
    const len = u32(b, o);
    if (len > b.length || o + 12 + len > b.length) return { error: "The picture is damaged." };
    const type = String.fromCharCode(b[o + 4], b[o + 5], b[o + 6], b[o + 7]);
    const data = b.subarray(o + 8, o + 8 + len);
    if (crc32(b.subarray(o + 4, o + 8 + len)) !== u32(b, o + 8 + len)) return { error: "The picture is damaged." };
    if (kept.length === 0 && type !== "IHDR") return { error: "The picture is damaged." };
    if (type === "IHDR") {
      if (len !== 13 || ihdr) return { error: "The picture is damaged." };
      ihdr = { w: u32(data, 0), h: u32(data, 4), depth: data[8], color: data[9], comp: data[10], filt: data[11], inter: data[12] };
    }
    if (KEEP.has(type)) kept.push(b.slice(o, o + 12 + len));
    if (type === "IDAT") idat.push(data);
    if (type === "IEND") sawEnd = true;
    o += 12 + len;
  }
  if (!ihdr || !sawEnd || !idat.length) return { error: "The picture is damaged." };
  if (ihdr.w !== AVATAR_SIZE || ihdr.h !== AVATAR_SIZE) return { error: "The picture must be exactly 256 by 256 pixels." };
  if (ihdr.depth !== 8 || (ihdr.color !== 2 && ihdr.color !== 6) || ihdr.comp !== 0 || ihdr.filt !== 0 || ihdr.inter !== 0) return { error: "Unsupported picture type." };
  const bpp = ihdr.color === 6 ? 4 : 3;
  const want = AVATAR_SIZE * (1 + AVATAR_SIZE * bpp);
  let got;
  try { got = await inflatedLength(idat); } catch { return { error: "The picture is damaged." }; }
  if (got !== want) return { error: "The picture is damaged." };
  const size = SIG.length + kept.reduce((n, c) => n + c.length, 0);
  const out = new Uint8Array(size);
  out.set(SIG, 0);
  let p = 8;
  for (const c of kept) { out.set(c, p); p += c.length; }
  return { bytes: out };
}

export { crc32, put32 };
