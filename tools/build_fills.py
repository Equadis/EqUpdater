"""Write each game loading screen's edge colours to ``equpdater/data/loadingscreens/fills.json``.

    python tools/build_fills.py <game folder>

The screens are those of the client's own ``LoadingScreens.dbc`` and its fallback, read from the archives in ``Data``
with the newest winning, so run it again when the game gets new ones. Only colours are kept, no art. Needs Pillow, on the
developer's machine only."""

from __future__ import annotations

import bz2
import glob
import io
import json
import os
import re
import struct
import sys
import zlib

from PIL import Image, ImageStat

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from equpdater.core import fillart                       # noqa: E402
from equpdater.core.mpqwrite import _hash, _table        # noqa: E402

FALLBACK = "Interface\\Glues\\loading.blp"               # what the client shows for a map with no screen
BASE = ["base", "dbc", "speech", "fonts", "interface", "misc", "sound", "wmo", "terrain", "texture", "model"]
T = _table()


def _decrypt(data: bytes, key: int) -> bytes:
    out, s2 = [], 0xEEEEEEEE
    for (v,) in struct.iter_unpack("<I", data[:len(data) // 4 * 4]):
        s2 = (s2 + T[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        v = (v ^ (key + s2)) & 0xFFFFFFFF
        key = (((~key << 21) + 0x11111111) | (key >> 11)) & 0xFFFFFFFF
        s2 = (v + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
        out.append(v)
    return struct.pack("<%dI" % len(out), *out) + data[len(data) // 4 * 4:]


def _unpack(chunk: bytes, size: int) -> bytes:
    if len(chunk) >= size:
        return chunk[:size]
    kind, data = chunk[0], chunk[1:]
    if kind & ~0x12:
        raise SystemExit(f"unsupported compression {kind:#x}")
    if kind & 0x10:
        data = bz2.decompress(data)
    return zlib.decompress(data) if kind & 0x02 else data


class Archive:
    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            _, _, _, _, shift, hashes, blocks, self.slots, count = struct.unpack("<4sIIHHIIII", f.read(32))
            self.sector = 512 << shift
            f.seek(hashes)
            self.hash = list(struct.iter_unpack("<IIII", _decrypt(f.read(self.slots * 16), _hash(T, "(hash table)", 3))))
            f.seek(blocks)
            self.block = list(struct.iter_unpack("<IIII", _decrypt(f.read(count * 16), _hash(T, "(block table)", 3))))

    def read(self, name: str) -> bytes | None:
        a, b, i = _hash(T, name, 1), _hash(T, name, 2), _hash(T, name, 0) & (self.slots - 1)
        for _ in range(self.slots):
            ha, hb, locale, block = self.hash[i]
            if block == 0xFFFFFFFF and locale == 0xFFFFFFFF:
                return None
            if (ha, hb) == (a, b) and block < len(self.block):
                return self._file(name, *self.block[block])
            i = (i + 1) % self.slots
        return None

    def _file(self, name, pos, packed, size, flags) -> bytes:
        key = None
        if flags & 0x10000:
            key = _hash(T, name.split("\\")[-1], 3)
            if flags & 0x20000:
                key = ((key + pos) ^ size) & 0xFFFFFFFF
        plain = lambda data, i: data if key is None else _decrypt(data, (key + i) & 0xFFFFFFFF)
        with open(self.path, "rb") as f:
            f.seek(pos)
            if flags & 0x1000000:
                return _unpack(plain(f.read(packed), 0), size)
            if not flags & 0x200:
                return plain(f.read(size), 0)
            count = (size + self.sector - 1) // self.sector
            offsets = struct.unpack("<%dI" % (count + 1), plain(f.read(4 * (count + 1)), -1))
            out = bytearray()
            for k in range(count):
                f.seek(pos + offsets[k])
                out += _unpack(plain(f.read(offsets[k + 1] - offsets[k]), k), min(self.sector, size - k * self.sector))
            return bytes(out)


def _rank(path: str) -> int:
    """The client's load order, the higher winning: base archives, patch.MPQ, patch-1.., then the lettered ones."""
    stem = os.path.basename(path).lower().rsplit(".", 1)[0]
    m = re.match(r"patch-(.)$", stem)
    if m:
        return (300 if m[1].isdigit() else 400) + ord(m[1])
    return 200 if stem == "patch" else 100 + BASE.index(stem) if stem in BASE else 50


def reader(game: str):
    """``read(path in the archives) -> bytes or None`` for a game folder."""
    archives = []
    for path in sorted(glob.glob(os.path.join(game, "Data", "*.[mM][pP][qQ]")), key=_rank, reverse=True):
        try:
            archives.append(Archive(path))
        except (OSError, struct.error):
            print("skipped", os.path.basename(path))

    def read(name):
        for archive in archives:
            data = archive.read(name)
            if data is not None:
                return data
        return None
    return read


def screens(read) -> list:
    """The paths of every loading screen the client can ask for."""
    dbc = read("DBFilesClient\\LoadingScreens.dbc")
    _, count, _, size, _ = struct.unpack_from("<4s4I", dbc)
    strings = dbc[20 + count * size:]
    text = lambda at: strings[at:strings.index(b"\0", at)].decode("utf-8")
    return sorted({text(struct.unpack_from("<I", dbc, 20 + i * size + 8)[0]) for i in range(count)} | {FALLBACK})


def edge_colours(art: Image.Image) -> list:
    """Left and right, taken as ``tools/build_splash.py`` takes them: the outer 2% of the picture, a little darker."""
    strip = max(round(art.width / 48), 1)
    return ["%02X%02X%02X" % tuple(int(c * 0.9) for c in ImageStat.Stat(art.crop(box)).mean)
            for box in ((0, 0, strip, art.height), (art.width - strip, 0, art.width, art.height))]


def main(game: str) -> None:
    read, found, missing = reader(game), {}, []
    for path in screens(read):
        data = read(path)
        if data is None:
            missing.append(path)
            continue
        name = path.rsplit("\\", 1)[-1].rsplit(".", 1)[0].lower()
        found[name] = edge_colours(Image.open(io.BytesIO(data)).convert("RGB"))
    with open(fillart.FILLS, "w", encoding="utf-8", newline="\n") as f:
        json.dump(found, f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"{len(found)} screens written to {fillart.FILLS}")
    for path in missing:
        print("no picture in the client:", path)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
