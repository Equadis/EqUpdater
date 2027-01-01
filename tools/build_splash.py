"""Pack one season's loading-screen pictures and make it the current season.

    python tools/build_splash.py christmas-2026

Reads every picture in ``splash/<season>/`` (sorted by name), writes ``splash/<season>/pack.zip`` (one client texture each)
and ``splash/current.json``. Commit both and push to main: EqUpdater picks the new season up by itself. Needs Pillow,
on the developer's machine only. 16:9 pictures are used as they are, wider or slightly taller ones are centre-cropped,
and much taller ones are shown whole over a blurred copy of themselves."""

from __future__ import annotations

import hashlib
import io
import json
import os
import struct
import sys
import zipfile

from PIL import Image, ImageFilter, ImageStat

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CURRENT = os.path.join(HERE, "splash", "current.json")
W, H = 1920, 1080
SIDE = 960                              # the fill either side of the art: a 32:9 texture for wide screens
EDGE = 0.45                             # how much of the edge colour is left at the monitor's edge


def cover(im, top=0.4):
    k = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (im.width - W) // 2, round((im.height - H) * top)
    return im.crop((x, y, x + W, y + H))


def frame(im):
    if im.width / im.height >= 1.5:
        return cover(im)
    out = cover(im).filter(ImageFilter.GaussianBlur(40))
    w = round(im.width * H / im.height)
    mask = Image.new("L", (w, H), 255)
    for x in range(60):
        v = round(255 * x / 60)
        mask.paste(v, (x, 0, x + 1, H))
        mask.paste(v, (w - 1 - x, 0, w - x, H))
    out.paste(im.resize((w, H), Image.LANCZOS), ((W - w) // 2, 0), mask)
    return out


def side(colour, mirrored):
    row = []
    for x in range(SIDE):
        t = x / (SIDE - 1)
        k = 1 + (EDGE - 1) * t * t * (3 - 2 * t)
        row.append(tuple(round(c * k) for c in colour))
    strip = Image.new("RGB", (SIDE, 1))
    strip.putdata(row[::-1] if mirrored else row)
    return strip.resize((SIDE, H), Image.NEAREST)


def edge_colour(art, box):
    return tuple(int(c * 0.9) for c in ImageStat.Stat(art.crop(box)).mean)


def blp(img):
    """BLP2, DXT1, with every mip level down to 1x1 (a missing level shows as garbage)."""
    levels, cur = [], img
    while True:
        small = cur if min(cur.size) >= 4 else cur.resize((max(cur.width, 4), max(cur.height, 4)), Image.BOX)
        buf = io.BytesIO()
        small.save(buf, format="DDS", pixel_format="DXT1")
        levels.append(buf.getvalue()[128:])
        if cur.size == (1, 1):
            break
        cur = cur.resize((max(cur.width // 2, 1), max(cur.height // 2, 1)), Image.BOX)
    offsets, off = [], 1172
    for level in levels:
        offsets.append(off)
        off += len(level)
    pad = [0] * (16 - len(levels))
    head = b"BLP2" + struct.pack("<IBBBBII", 1, 2, 0, 0, 1, img.width, img.height)
    head += struct.pack("<16I", *offsets, *pad) + struct.pack("<16I", *[len(v) for v in levels], *pad) + bytes(1024)
    return head + b"".join(levels)


def texture(path):
    """A picture as one 32:9 client texture, and the colours of its two sides."""
    art = frame(Image.open(path).convert("RGB"))
    left, right = edge_colour(art, (0, 0, 40, H)), edge_colour(art, (W - 40, 0, W, H))
    canvas = Image.new("RGB", (W + 2 * SIDE, H))
    canvas.paste(side(left, True), (0, 0))
    canvas.paste(art, (SIDE, 0))
    canvas.paste(side(right, False), (SIDE + W, 0))
    return blp(canvas.resize((4096, 2048), Image.LANCZOS)), left, right


def main(season):
    folder = os.path.join(HERE, "splash", season)
    pictures = sorted(n for n in os.listdir(folder) if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))
    if not pictures:
        raise SystemExit("no pictures in " + folder)
    variants, pack = [], os.path.join(folder, "pack.zip")
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for i, name in enumerate(pictures, 1):
            data, left, right = texture(os.path.join(folder, name))
            stem = f"splash{i}"
            zf.writestr(stem + ".blp", data)
            variants.append({"name": stem, "left": "%02X%02X%02X" % left, "right": "%02X%02X%02X" % right})
            print(name, "->", stem)
    with open(pack, "rb") as f:
        data = f.read()
    info = {"season": season, "pack": season + "/pack.zip", "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "variants": variants}
    locations = None
    if os.path.isfile(CURRENT):
        with open(CURRENT, encoding="utf-8") as f:
            locations = json.load(f).get("locations")
    if locations:                                           # a new season leaves the locations' pictures as they are
        info["locations"] = locations
    with open(CURRENT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, indent=1)
        f.write("\n")
    print(f"{pack}: {len(data) / 1e6:.1f} MB; splash/current.json now names {season}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
