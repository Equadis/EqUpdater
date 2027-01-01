"""Custom splash art: the season's loading screens, from this repository's ``splash/`` folder.

Turning it on downloads the current season's pack into ``<game>/EqLoadingScreens/splash/``, puts its textures in a patch
archive of our own, makes sure the EqLoadingScreens mod (bundled, ``data/loadingscreens``) is there and listed in
``dlls.txt``, and names the season's pictures in ``runtime_assets.txt``, the list the mod picks from. The same archive
holds the side fills that colour the game's other loading screens on a wide monitor (``fillart``), named in
``fills.txt``, and, when the season list names a location pack, wide pictures for single dungeons, raids and
battlegrounds, named in ``locations.txt``. Turning it off empties those and puts the player's own pictures back on the
list (none: the game's loading screens). The mod reads it all when the game starts.

A new season is a new ``splash/current.json`` on main (``tools/build_splash.py``); ``tools/build_locations.py`` adds the
location pack to it: ``"locations": {"pack", "sha256", "screens": {screen name as in fills.json: texture in the pack}}``."""

from __future__ import annotations

import filecmp
import hashlib
import io
import json
import os
import re
import shutil
import urllib.error
import zipfile

from .. import gamepaths
from . import atomic, fillart, mpqwrite, net

BASE_URL = "https://raw.githubusercontent.com/Equadis/EqUpdater/main/splash/"
_HOSTS = {"raw.githubusercontent.com"}
_MAX_PACK = 60 * 1024 * 1024
_FOLDER = "EqLoadingScreens"
_DLL = "EqLoadingScreens.dll"
_TEXTURES = "Interface\\Glues\\LoadingScreens\\EqLoadingScreens\\"
_BUNDLED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "loadingscreens", _DLL)
_LETTERS = "EFGHIJK"
_STEM = re.compile(r"^splash\d{1,2}$")
_LOCATION_STEM = re.compile(r"^loc\d{1,3}$")
_PACK = re.compile(r"^[\w-]+/pack\.zip$")
_COLOUR = re.compile(r"^[0-9A-Fa-f]{6}$")
_CONFIG = "[general]\nenabled=1\nultrawide_fill=gradient\nlog=0\n\n[variants]\n"


#: The task that sets it up: the key a view starts it under.
TASK = "splash:sync"


class SplashError(Exception):
    pass


class NoArt(SplashError):
    """No season is published."""


def _fills_id() -> str:
    """Which side fills an archive holds: their colours and the way they are drawn."""
    text = json.dumps(fillart.colours(), sort_keys=True)
    return f"{fillart.FORMAT}-{hashlib.sha256(text.encode()).hexdigest()[:16]}"


def _path(game: str, *parts: str) -> str:
    return os.path.join(game, _FOLDER, *parts)


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def installed(game: str) -> dict:
    """What this module last installed: {} when nothing, or when its archive has gone."""
    try:
        info = json.loads(_read(_path(game, "splash", "installed.json")))
        if os.path.isfile(gamepaths.game_path(game, "Data", info["archive"])) and info["stems"]:
            return info
    except (ValueError, KeyError, TypeError):
        pass
    return {}


def in_place(game: str) -> bool:
    """Whether the art is set up: the archive, the mod that shows it, and the list ``apply`` writes last."""
    have = installed(game)
    return bool(have) and os.path.isfile(os.path.join(game, _DLL)) and _read(_path(game, "runtime_assets.txt")).split() == have["stems"]


def _web(name: str) -> bytes:
    with net.secure_urlopen(BASE_URL + name, timeout=60, allowed_hosts=_HOSTS) as r:
        data = r.read(_MAX_PACK + 1)
    if len(data) > _MAX_PACK:
        raise SplashError("the splash pack is too large")
    return data


def _season(fetch) -> dict:
    info = json.loads(fetch("current.json").decode("utf-8"))
    variants = info["variants"]
    if not variants or not all(_STEM.match(v["name"]) and _COLOUR.match(v["left"]) and _COLOUR.match(v["right"]) for v in variants):
        raise SplashError("the season list is not one this version understands")
    if not _PACK.match(info["pack"]):
        raise SplashError("the season list is not one this version understands")
    locations = info.setdefault("locations", {})           # none published: every location keeps the game's screen
    if locations and not (_PACK.match(locations["pack"]) and set(locations["screens"]) <= set(fillart.colours())
                          and all(_LOCATION_STEM.match(stem) for stem in locations["screens"].values())):
        raise SplashError("the location list is not one this version understands")
    return info


def _pack(fetch, wanted: dict, kept: str) -> bytes:
    """The pack ``wanted`` names: the copy kept from last time when it is still the same one, else a checked download."""
    try:
        with open(kept, "rb") as f:
            data = f.read()
    except OSError:
        data = b""
    if hashlib.sha256(data).hexdigest() != wanted["sha256"]:
        data = fetch(wanted["pack"])
        if hashlib.sha256(data).hexdigest() != wanted["sha256"]:
            raise SplashError("the download does not match its checksum")
    return data


def _free_archive(game: str, ours: str) -> str:
    """Our archive's name: the one we used before, else the first patch letter nobody has."""
    data = gamepaths.game_path(game, "Data")
    if ours:
        return ours
    taken = {n.lower() for n in os.listdir(data)}
    for letter in _LETTERS:
        name = f"patch-{letter}.mpq"
        if not any(t == name.lower() or t.startswith(name.lower() + ".") for t in taken):
            return name
    raise SplashError("no free patch archive name in Data")


def update(game: str, fetch=_web) -> str:
    """Bring the installed pictures up to the current season; returns its name. Nothing is replaced until all of it is
    downloaded and checked."""
    try:
        info = _season(fetch)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        raise NoArt("there is no splash art at the moment") from e
    have = installed(game)
    fills, locations = _fills_id(), info["locations"]
    if have.get("sha256") == info["sha256"] and have.get("fills") == fills and have.get("locations", {}) == locations:
        return info["season"]
    pack = _pack(fetch, info, _path(game, "splash", "pack.zip"))
    files = {}
    with zipfile.ZipFile(io.BytesIO(pack)) as zf:
        for v in info["variants"]:
            texture = zf.read(v["name"] + ".blp")
            files[_TEXTURES + v["name"] + "_g.blp"] = texture
            files[_TEXTURES + v["name"] + ".blp"] = texture      # for a config that asks for the flat fill
    files.update(fillart.textures(_TEXTURES))
    if locations:
        location_pack = _pack(fetch, locations, _path(game, "splash", "locations.zip"))
        with zipfile.ZipFile(io.BytesIO(location_pack)) as zf:
            files.update({_TEXTURES + stem + ".blp": zf.read(stem + ".blp") for stem in locations["screens"].values()})
    archive = _free_archive(game, have.get("archive", ""))
    atomic.write_bytes(gamepaths.game_path(game, "Data", archive), mpqwrite.build(files))
    atomic.write_bytes(_path(game, "splash", "pack.zip"), pack)
    if locations:
        atomic.write_bytes(_path(game, "splash", "locations.zip"), location_pack)
    atomic.write_text(_path(game, "splash", "installed.json"), json.dumps(
        {"season": info["season"], "sha256": info["sha256"], "archive": archive, "stems": [v["name"] for v in info["variants"]],
         "fills": fills, "locations": locations}))
    _write_config(game, info["variants"])
    return info["season"]


def _write_config(game: str, variants: list) -> None:
    """The mod's config names every picture it may show: keep the player's lines, replace the season's."""
    path = _path(game, "loading_screens.ini")
    text = _read(path) or _CONFIG
    kept = [ln for ln in text.splitlines() if not re.match(r"^\s*variant\s*=\s*(splash|event)\d", ln)]
    if "[variants]" not in (ln.strip().lower() for ln in kept):
        kept.append("[variants]")
    kept += [f"variant={v['name']}.png,{v['left']},{v['right']}" for v in variants]
    atomic.write_text(path, "\n".join(kept) + "\n")


def _own_pictures(game: str) -> list:
    """The player's own converted pictures (not a season's)."""
    out = []
    for name in re.findall(r"(?m)^\s*variant\s*=\s*([^,\r\n]+)", _read(_path(game, "loading_screens.ini"))):
        stem = os.path.splitext(name.strip())[0]
        if not stem.lower().startswith(("splash", "event")) and os.path.isfile(_path(game, "generated", stem + ".blp")):
            out.append(stem)
    return out


def _ensure_mod(game: str) -> None:
    dll = os.path.join(game, _DLL)
    if not os.path.isfile(dll):
        shutil.copyfile(_BUNDLED, dll)
    elif not filecmp.cmp(dll, _BUNDLED, shallow=False):    # an older one (it replaced every loading screen)
        try:
            shutil.copyfile(_BUNDLED, dll)
        except PermissionError:
            pass                                           # the game holds it: the next run replaces it
    listing = gamepaths.game_path(game, "dlls.txt")
    try:
        with open(listing, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return                                             # no VanillaFixes list: the mod cannot be loaded from here
    if any(ln.strip().lower() == _DLL.lower().encode() for ln in data.splitlines()):
        return
    nl = b"\r\n" if b"\r\n" in data else b"\n"
    if data and not data.endswith((b"\n", b"\r")):
        data += nl
    atomic.write_bytes(listing, data + _DLL.encode() + nl)


def _write_list(path: str, lines: list) -> None:
    """A list the mod reads: no file when there is nothing to list."""
    text = "".join(line + "\n" for line in lines)
    if text and _read(path) != text:
        atomic.write_text(path, text)
    elif not text and os.path.isfile(path):
        os.remove(path)


def apply(game: str, on: bool) -> None:
    """List the season's pictures, or the player's own, for the next game start."""
    have = installed(game)
    fills, locations = _path(game, "fills.txt"), _path(game, "locations.txt")
    if on:
        if not have:
            raise SplashError("the splash art has not been downloaded")
        _ensure_mod(game)
        stems = have["stems"]
        # only what the archive holds: one the game kept open may predate the fills
        _write_list(fills, sorted(fillart.colours()) if have.get("fills") == _fills_id() else [])
        _write_list(locations, [f"{screen} {stem}" for screen, stem in have.get("locations", {}).get("screens", {}).items()])
    else:
        _write_list(fills, [])
        _write_list(locations, [])
        if not os.path.isfile(_path(game, "runtime_assets.txt")):
            return                                         # never set up: nothing to put back
        stems = _own_pictures(game)
    path = _path(game, "runtime_assets.txt")
    if _read(path).split() != stems:
        atomic.write_text(path, "".join(s + "\n" for s in stems))
