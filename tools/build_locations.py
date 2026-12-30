"""Pack the wide pictures of single dungeons, raids and battlegrounds, and publish them beside the current season.

    python tools/build_locations.py <pictures folder> <game folder>

Takes only the pictures that ``equpdater/data/loadingscreens/art.json`` marks as approved and that a map of the 1.12
client uses (``tools/loadscreen_coverage.py``: no continents, nothing from a later phase). Each is a file named after its
screen, for example ``deadmines.jpg``. Screens that share a picture need it once, under either name. Writes
``splash/locations/pack.zip`` (one texture for each picture) and the ``locations`` part of ``splash/current.json``. The game
folder is only read. Needs Pillow, on the developer's machine only."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]
import build_fills                                       # noqa: E402
import build_splash                                      # noqa: E402
import loadscreen_coverage                               # noqa: E402
from equpdater.core import fillart, loadingscreens       # noqa: E402


def wanted(read, art: dict) -> list:
    """The screens that share a picture, for each picture to pack: ``[["blackrockdepths", "blackwinglair"], ...]``."""
    screens = {}
    for entry in loadscreen_coverage.coverage(read, art)["matched"]:
        picture = art[entry["screen"]]
        screens.setdefault((picture["source"], picture["title"]), set()).add(entry["screen"])
    return sorted(map(sorted, screens.values()))


def main(pictures: str, game: str) -> None:
    with open(loadscreen_coverage.ART, encoding="utf-8") as f:
        groups = wanted(build_fills.reader(game), json.load(f))
    files = {os.path.splitext(n)[0].lower(): os.path.join(pictures, n) for n in sorted(os.listdir(pictures))}
    missing = [" or ".join(group) for group in groups if not files.keys() & set(group)]
    if missing:
        raise SystemExit("no picture for: " + ", ".join(missing))
    names = {loadscreen_coverage.key_of(name): name for name in fillart.colours()}
    screens, pack = {}, os.path.join(HERE, "splash", "locations", "pack.zip")
    os.makedirs(os.path.dirname(pack), exist_ok=True)
    with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for i, group in enumerate(groups, 1):
            path = next(files[key] for key in group if key in files)
            zf.writestr(f"loc{i}.blp", build_splash.texture(path)[0])
            screens.update({names[key]: f"loc{i}" for key in group})
            print(os.path.basename(path), "->", ", ".join(group))
    with open(pack, "rb") as f:
        data = f.read()
    if len(data) > loadingscreens._MAX_PACK:
        raise SystemExit(f"{pack}: {len(data) / 1e6:.1f} MB is more than EqUpdater downloads")
    with open(build_splash.CURRENT, encoding="utf-8") as f:
        info = json.load(f)
    info["locations"] = {"pack": "locations/pack.zip", "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                         "screens": dict(sorted(screens.items()))}
    with open(build_splash.CURRENT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, indent=1)
        f.write("\n")
    print(f"{pack}: {len(data) / 1e6:.1f} MB, {len(groups)} pictures for {len(screens)} screens")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
