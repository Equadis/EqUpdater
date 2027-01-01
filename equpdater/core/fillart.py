"""The coloured sides of the game's own loading screens on a wide monitor, as textures the EqLoadingScreens mod draws
under the client's 4:3 picture. Colour ramps only, made from ``data/loadingscreens/fills.json`` (each screen's two edge
colours, written by ``tools/build_fills.py``): nothing of the game's art is in them."""

from __future__ import annotations

import json
import os
import struct

FILLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "loadingscreens", "fills.json")
FORMAT = 2                  # raise it when the textures are drawn differently: installed games rebuild theirs
WIDTH, HEIGHT = 512, 256    # stretched over a 32:9 area, of which the client's 4:3 picture hides u 0.3125 to 0.6875
_ART_LEFT = 0.3125
_RAMP = 0.25                # the fade's length as a share of the width: the same distance as on the season's pictures
_EDGE = 0.45                # how much of the edge colour is left at the far end of the fade


def colours() -> dict:
    """``{screen name, lower case: [left RRGGBB, right RRGGBB]}``."""
    with open(FILLS, encoding="utf-8") as f:
        return json.load(f)


def _shade(colour: str, k: float) -> tuple:
    return tuple(round(int(colour[i:i + 2], 16) * k) for i in (0, 2, 4))


def _keep(u: float) -> float:
    """The share of the edge colour at ``u``, measured from the left (the right side mirrors it)."""
    t = min(max((_ART_LEFT - u) / _RAMP, 0.0), 1.0)
    return 1 + (_EDGE - 1) * t * t * (3 - 2 * t)


def _565(rgb: tuple, up: bool) -> int:
    """``rgb`` in the block's 16 bits, rounded up or down, so that a block's two ends hold its colours between them."""
    r, g, b = (min(top, max(0, int(v * top / 255) + up)) for v, top in zip(rgb, (31, 63, 31)))
    return (r << 11) | (g << 5) | b


def _rgb(c: int) -> tuple:
    r, g, b = c >> 11, (c >> 5) & 63, c & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


# ordered dithering, in colour steps: without it the dark ramps show as stripes
_DITHER = tuple(tuple((v - 7.5) * 0.5 for v in line) for line in ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5)))


def _block(columns: list) -> bytes:
    """One DXT1 block of four columns, each one colour from top to bottom."""
    high = max(_565(c, True) for c in columns)
    low = min(_565(c, False) for c in columns)
    a, b = _rgb(high), _rgb(low)
    # the four colours a block with high > low can show, in the order of their two-bit codes
    steps = [a, b, tuple((2 * x + y) // 3 for x, y in zip(a, b)), tuple((x + 2 * y) // 3 for x, y in zip(a, b))]
    rows = bytearray()
    for line in _DITHER:
        row = 0
        for at, colour in enumerate(columns):
            nearest = 0 if high == low else min(range(4), key=lambda i: sum((x - y - line[at]) ** 2 for x, y in zip(steps[i], colour)))
            row |= nearest << (2 * at)
        rows.append(row)
    return struct.pack("<HH", high, low) + bytes(rows)


def texture(left: str, right: str, gradient: bool = True) -> bytes:
    """A DXT1 BLP2 with every mip level, the format of the game's own loading screens and of the season's pictures."""
    levels, w, h = [], WIDTH, HEIGHT
    while True:
        columns = []
        for x in range(w):
            u = (x + 0.5) / w
            columns.append(_shade(left if u < 0.5 else right, _keep(min(u, 1 - u)) if gradient else 1.0))
        columns += columns[-1:] * (-w % 4)
        row = b"".join(_block(columns[x:x + 4]) for x in range(0, len(columns), 4))
        levels.append(row * ((h + 3) // 4))
        if (w, h) == (1, 1):
            break
        w, h = max(w // 2, 1), max(h // 2, 1)
    offsets, at = [], 20 + 128 + 1024
    for level in levels:
        offsets.append(at)
        at += len(level)
    pad = [0] * (16 - len(levels))
    head = b"BLP2" + struct.pack("<IBBBBII", 1, 2, 0, 0, 1, WIDTH, HEIGHT)
    head += struct.pack("<16I", *offsets, *pad) + struct.pack("<16I", *[len(v) for v in levels], *pad)
    return head + bytes(1024) + b"".join(levels)           # the palette's place, unused by this format


def textures(folder: str) -> dict:
    """``{path in the archive: texture}`` for every screen, gradient (``_g``) and flat."""
    files = {}
    for name, (left, right) in colours().items():
        files[folder + f"fill_{name}_g.blp"] = texture(left, right, True)
        files[folder + f"fill_{name}.blp"] = texture(left, right, False)
    return files
