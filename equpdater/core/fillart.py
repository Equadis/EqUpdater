"""The coloured sides of the game's own loading screens on a wide monitor, as textures the EqLoadingScreens mod draws
under the client's 4:3 picture. Colour ramps only, made from ``data/loadingscreens/fills.json`` (each screen's two edge
colours, written by ``tools/build_fills.py``): nothing of the game's art is in them."""

from __future__ import annotations

import json
import os
import struct

FILLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "loadingscreens", "fills.json")
FORMAT = 1                  # raise it when the textures are drawn differently: installed games rebuild theirs
WIDTH, HEIGHT = 512, 64     # stretched over a 32:9 area, of which the client's 4:3 picture hides u 0.3125 to 0.6875
_ART_LEFT = 0.3125
_RAMP = 0.25                # the fade's length as a share of the width: the same distance as on the season's pictures
_EDGE = 0.45                # how much of the edge colour is left at the far end of the fade


def colours() -> dict:
    """``{screen name, lower case: [left RRGGBB, right RRGGBB]}``."""
    with open(FILLS, encoding="utf-8") as f:
        return json.load(f)


def _shade(colour: str, k: float) -> bytes:
    r, g, b = (round(int(colour[i:i + 2], 16) * k) for i in (0, 2, 4))
    return bytes((b, g, r, 255))


def _keep(u: float) -> float:
    """The share of the edge colour at ``u``, measured from the left (the right side mirrors it)."""
    t = min(max((_ART_LEFT - u) / _RAMP, 0.0), 1.0)
    return 1 + (_EDGE - 1) * t * t * (3 - 2 * t)


def texture(left: str, right: str, gradient: bool = True) -> bytes:
    """A palettised BLP2 with every mip level: palette 0-127 are shades of the left colour, 128-255 of the right."""
    palette = b"".join(_shade(c, _EDGE + (1 - _EDGE) * i / 127) for c in (left, right) for i in range(128))
    levels, w, h = [], WIDTH, HEIGHT
    while True:
        row = bytearray()
        for x in range(w):
            u = (x + 0.5) / w
            k = _keep(min(u, 1 - u)) if gradient else 1.0
            row.append((0 if u < 0.5 else 128) + round((k - _EDGE) / (1 - _EDGE) * 127))
        levels.append(bytes(row) * h)
        if (w, h) == (1, 1):
            break
        w, h = max(w // 2, 1), max(h // 2, 1)
    offsets, at = [], 20 + 128 + len(palette)
    for level in levels:
        offsets.append(at)
        at += len(level)
    pad = [0] * (16 - len(levels))
    head = b"BLP2" + struct.pack("<IBBBBII", 1, 1, 0, 0, 1, WIDTH, HEIGHT)
    head += struct.pack("<16I", *offsets, *pad) + struct.pack("<16I", *[len(v) for v in levels], *pad)
    return head + palette + b"".join(levels)


def textures(folder: str) -> dict:
    """``{path in the archive: texture}`` for every screen, gradient (``_g``) and flat."""
    files = {}
    for name, (left, right) in colours().items():
        files[folder + f"fill_{name}_g.blp"] = texture(left, right, True)
        files[folder + f"fill_{name}.blp"] = texture(left, right, False)
    return files
