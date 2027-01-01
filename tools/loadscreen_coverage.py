"""Write which loading screen each map of a 1.12 client asks for, and which have a picture to replace it.

    python tools/loadscreen_coverage.py <game folder>

Reads ``Map.dbc`` and ``LoadingScreens.dbc`` from the client's own archives and the reviewed pictures from
``equpdater/data/loadingscreens/art.json`` (names and sources only). Writes ``docs/v3/LOADING_SCREENS.md``."""

from __future__ import annotations

import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]
import build_fills                                       # noqa: E402

ART = os.path.join(HERE, "equpdater", "data", "loadingscreens", "art.json")
REPORT = os.path.join(HERE, "docs", "v3", "LOADING_SCREENS.md")
#: Outdoor continents: the season's rotating picture already covers these.
CONTINENTS = {"easternkingdom", "kalimdor"}
#: Content later than the season's progress (raids up to Ahn'Qiraj).
LATER = {"naxxramas", "karazhanforty", "timbermaw"}


def table(read, name):
    data = read("DBFilesClient\\" + name)
    _, count, fields, size, _ = struct.unpack_from("<4s4I", data)
    strings = data[20 + count * size:]
    rows = [struct.unpack_from("<%dI" % fields, data, 20 + i * size) for i in range(count)]
    return rows, lambda at: strings[at:strings.index(b"\0", at)].decode("utf-8")


def key_of(path: str) -> str:
    return path.rsplit("\\", 1)[-1].rsplit(".", 1)[0].lower().removeprefix("loadscreen")


def coverage(read, art) -> dict:
    """{"matched" | "awaiting" | "missing" | "excluded" | "unused": rows}."""
    screens, screen_text = table(read, "LoadingScreens.dbc")
    paths = {r[0]: screen_text(r[2]) for r in screens}
    maps, map_text = table(read, "Map.dbc")
    out = {k: [] for k in ("matched", "awaiting", "missing", "excluded", "unused")}
    used = set()
    for row in sorted(maps):
        # field 4: the English name. The fourth from last: the map's row in LoadingScreens.dbc.
        ident, name, path = row[0], map_text(row[4]), paths.get(row[-4])
        key = key_of(path) if path else ""
        used.add(key)
        there = bool(path) and read(path) is not None
        entry = {"map": ident, "name": name, "screen": key or "(none)", "art": art.get(key, {}).get("title", ""),
                 "original": there, "why": ""}
        if key in CONTINENTS:
            entry["why"] = "continent: the season's rotating picture covers it"
        elif key in LATER:
            entry["why"] = "later than the current phase (raids up to Ahn'Qiraj)"
        elif not path:
            entry["why"] = "the map names no loading screen"
        if entry["why"]:
            out["excluded"].append(entry)
        else:
            out["matched" if art.get(key, {}).get("approved") else "awaiting" if key in art else "missing"].append(entry)
    for path in sorted(set(paths.values())):
        if key_of(path) not in used:
            out["unused"].append({"screen": key_of(path), "art": art.get(key_of(path), {}).get("title", "")})
    return out


def report(found: dict, art: dict) -> str:
    lines = ["# Loading screens: coverage", "",
             "Written by `python tools/loadscreen_coverage.py <game folder>` from the game's own `Map.dbc` and",
             "`LoadingScreens.dbc`. Do not edit by hand. 1.12 client only.", "",
             "No picture is replaced yet: this is the mapping the replacement will use. A screen with no picture keeps the",
             "game's original.", ""]
    heads = (("matched", "Approved picture"), ("awaiting", "Picture proposed, not approved"), ("missing", "No suitable picture"),
             ("excluded", "Left as it is"))
    lines += [f"- {title}: {len(found[k])} maps" for k, title in heads]
    lines += [f"- Screens in the game that no map uses: {len(found['unused'])}", ""]
    for k, title in heads:
        last = "Reason" if k == "excluded" else "Picture"
        lines += [f"## {title}", "", f"| Map | Location | Screen | {last} |", "|---|---|---|---|"]
        lines += [f"| {e['map']} | {e['name']} | {e['screen']} | {e['why'] if k == 'excluded' else e['art'].replace('|', '/')} |" for e in found[k]]
        lines.append("")
    lines += ["## Screens no map uses (their pictures are not needed)", ""]
    lines += [f"- {e['screen']}" + (f" (excluded from the pictures: {e['art']})" if e["art"] else "") for e in found["unused"]]
    shared = {}
    for key, v in art.items():
        shared.setdefault(v["title"], []).append(key)
    lines += ["", "## One picture, more than one screen (stored once)", ""]
    lines += [f"- {t}: {', '.join(sorted(k))}" for t, k in sorted(shared.items()) if len(k) > 1]
    gone = [e["name"] for k in found if k != "unused" for e in found[k] if not e.get("original")]
    lines += ["", "## Original screen files", "",
              "Every map's original screen is in the client." if not gone else "Not found in the client: " + ", ".join(gone), ""]
    return "\n".join(lines)


def main(game: str) -> None:
    with open(ART, encoding="utf-8") as f:
        art = json.load(f)
    found = coverage(build_fills.reader(game), art)
    with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
        f.write(report(found, art))
    print({k: len(v) for k, v in found.items()})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
