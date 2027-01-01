"""The cloud copy of a player's setup: what goes into it, and what restoring it on this computer would do.

Pure: no network, no disk, no Qt. ``build`` reads this computer's records into a manifest, ``read`` checks a downloaded
one, and ``plan`` compares it with this computer. The manifest came over the network and a player's account may be in
somebody else's hands, so every name and link in it goes through the same checks as one typed into EqUpdater, and
anything that fails them is a skipped item with a reason. What is stored, and what never is: docs/v3/CLOUD_SYNC.md.
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit, urlunsplit

from .. import gitcompare, lootgate, mpq
from ..i18n import N_, tr
from . import cloudsync_game as G
from . import launch_behaviour
from . import mods as M
from .addons import addon_is_managed, check_custom_addon_url
from .mpq_ops import mpq_patch_for
from .settings_service import FONT_OVERRIDES
from .tweaks import LOCALES, TWEAKS_DEFAULTS, TWEAKS_ITEMS
from .tweaks_service import clean_value

FORMAT = 1
MAX_BYTES = 240 * 1024                 # the service refuses more (MAX_SYNC_MANIFEST in cloudflare/social/src/logic.js)
MAX_ENTRIES = 1000                     # read from one list of a manifest

INSTALL, CHANGE, SKIP = "install", "change", "skip"
SECTIONS = ("addons", "mods", "mpqs", "prefs", "tweaks", "game")
GAME = {"bindings": N_("Key bindings"), "chat": N_("Chat settings"), "caw": N_("CAW settings")}

#: Mods that fix one computer's monitors.
MONITOR_MODS = ("no1600x1200",)

#: The preferences that travel: key -> (label, the values it may have). ``bool`` is on or off; None is checked by ``plan``.
#: A preference that is not listed here stays on its computer.
PREFS = {
    "skin": (N_("Skin"), None),
    "font_override": (N_("Font"), {k: v[0] or N_("The skin's own font") for k, v in FONT_OVERRIDES.items()}),
    "animated_background": (N_("Animated background"), bool),
    "pause_when_unfocused": (N_("Pause animation on loss of focus"), bool),
    "time_format": (N_("Message time format"), {"24": N_("24-hour"), "12": N_("12-hour")}),
    "discord_share": (N_("Share Discord Status"), bool),
    "after_game_start": (N_("After starting game"), {launch_behaviour.KEEP: N_("Keep launcher open"),
                                                     launch_behaviour.MINIMIZE: N_("Minimise launcher"),
                                                     launch_behaviour.CLOSE: N_("Close launcher")}),
    "clear_wdb_on_launch": (N_("Clear WDB on game launch"), bool),
    "ignore_speech": (N_("Ignore speech.mpq"), bool),
    "custom_splash": (N_("Use Custom Load Screen Art"), bool),
}
CONFIG_PREFS = ("after_game_start", "clear_wdb_on_launch", "ignore_speech")      # kept in config.json; the rest in settings.json

#: Field of View is left out: the right value depends on the shape of the computer's monitor.
TWEAKS = {t[0]: t[1] for t in TWEAKS_ITEMS if t[0] and t[0] != "fieldOfView"}


@dataclass
class Here:
    """This computer, as ``build`` and ``plan`` need it."""
    config: dict
    settings: dict
    tweaks: dict
    addon_folders: list                                    # in Interface/AddOns
    mpq_files: list                                        # patch-?.mpq in Data
    mods_found: set = field(default_factory=set)           # ids of the listed mods with files here
    skins: set = field(default_factory=set)
    listed_addons: dict = field(default_factory=dict)      # folder -> repository, from EqUpdater's own list
    listed_pins: dict = field(default_factory=dict)        # folder -> (branch, ref) that list names; not there: neither
    mods_folder: set = field(default_factory=set)          # file names in mods/, lower case
    wtf: str = ""                                            # the game's settings folder; "": none travel
    character: str = ""                                      # "ACCOUNT/Realm/Name" chosen for game settings; "": none


@dataclass
class Item:
    """One line of the preview. ``data`` is what the restore needs; it holds checked values only."""
    key: str
    section: str
    name: str
    action: str
    detail: str = ""
    note: str = ""
    data: dict = field(default_factory=dict)


# ── this computer -> manifest ─────────────────────────────────────────────────────────────────────

def read_prefs(config: dict, settings: dict) -> dict:
    out = {k: (config if k in CONFIG_PREFS else settings).get(k) for k in PREFS}
    chosen = settings.get("after_game_start")                    # made while the other client was in use (core/shared_prefs.py)
    out["after_game_start"] = chosen if chosen in launch_behaviour.CHOICES else launch_behaviour.current(config)
    for key, (_label, kind) in PREFS.items():
        if kind is bool:
            out[key] = bool(out[key])
    return out


def _repo_link(src: dict) -> str:
    return f"https://{M._custom_mod_host(src)}/{src['owner']}/{src['repo']}"


def _plain(url: str) -> str:
    """``url`` without a login, a query or a fragment."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path, "", ""))


def _mpq_source(record: dict, file: str) -> dict:
    src = mpq.source_of(record, file) or {}
    if src.get("kind") == "catalogue":
        return {"listed": src.get("file")}
    if src.get("kind") == "url":
        return {"link": _plain(src["url"])}
    if src.get("owner") and src.get("repo"):
        return {"link": _repo_link(src), **({"asset": src["asset"]} if src.get("asset") else {})}
    return {}


def build(here: Here, app_version: str) -> dict:
    """The manifest of this computer: sources and choices, never files, paths or anything that signs somebody in."""
    cfg = here.config
    addons = []
    records = {k.lower(): r for k, r in (cfg.get("addons") or {}).items()}
    for folder in here.addon_folders:
        if _game_folder(folder):
            continue
        rec = records.get(folder.lower())
        entry = {"folder": folder, "managed": addon_is_managed(rec)}
        ref = gitcompare.repo_ref(rec.get("git")) if entry["managed"] else None
        if ref:
            entry["git"] = ref.url                         # rebuilt from its parts: a link can carry a password
            entry.update({k: rec[k] for k in ("branch", "ref") if rec.get(k)})
        addons.append(entry)
    custom = {M._custom_rec_id(r): r for r in cfg.get("custom_mods") or []}
    internal = {m["id"] for m in M.MODS_REGISTRY if m.get("internal")}         # EqUpdater turns these on by itself where needed
    mods = []
    for mid, rec in (cfg.get("mods") or {}).items():
        if not rec.get("enabled") or mid in internal:
            continue
        entry = {"id": mid, "managed": bool(rec.get("managed", bool(rec.get("installed_version"))))}
        if mid in custom:
            entry["custom"] = {"link": _repo_link(custom[mid]), "file": custom[mid].get("asset") or custom[mid]["dll"]}
        mods.append(entry)
    mpq_records = {k.lower(): r for k, r in (cfg.get("mpq") or {}).items() if isinstance(r, dict)}
    mpqs = []
    for file in here.mpq_files:
        rec = mpq_records.get(file.lower()) or {}
        mpqs.append({"file": file, "managed": bool(rec.get("managed")), **_mpq_source(rec, file)})
    prefs = read_prefs(cfg, here.settings)
    if prefs["font_override"] not in FONT_OVERRIDES:       # a font file of the player's own is on this computer only
        del prefs["font_override"]
    return {"format": FORMAT, "app": app_version, "addons": addons, "mods": mods, "mpqs": mpqs, "prefs": prefs,
            "tweaks": {k: here.tweaks[k] for k in TWEAKS if k in here.tweaks},
            **({"game": G.read(here.wtf, here.character)} if here.wtf and here.character else {})}


def dropped(cloud: dict, new: dict) -> int:
    """How many addons, mods and MPQs ``cloud`` could restore that ``new`` could not."""
    def managed(manifest):
        return {(section, str(e.get(key)).lower()) for section, key in (("addons", "folder"), ("mods", "id"), ("mpqs", "file"))
                for e in manifest[section] if e.get("managed")}
    return len(managed(cloud) - managed(new))


# ── a downloaded manifest ─────────────────────────────────────────────────────────────────────────

def read(raw) -> dict:
    """The manifest with every section present and of the right type, or ValueError with a sentence for the player."""
    if not isinstance(raw, dict) or type(raw.get("format")) is not int:
        raise ValueError(tr("The cloud copy could not be read."))
    if raw["format"] > FORMAT:
        raise ValueError(tr("The cloud copy was made by a newer version of EqUpdater. Update EqUpdater first."))
    out = {}
    for name in ("addons", "mods", "mpqs"):
        value = raw.get(name)
        out[name] = [e for e in value if isinstance(e, dict)][:MAX_ENTRIES] if isinstance(value, list) else []
    for name in ("prefs", "tweaks"):
        out[name] = raw[name] if isinstance(raw.get(name), dict) else {}
    if isinstance(raw.get("game"), dict):                  # a copy from before 3.1.0 has none
        out["game"] = raw["game"]
    return out


# ── manifest + this computer -> what a restore would do ───────────────────────────────────────────

_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,199}")


def _game_folder(folder: str) -> bool:
    low = folder.lower()                                   # Windows sees one folder in every case
    return low == lootgate.FOLDER.lower() or low.startswith(("blizzard_", "turtle_"))


def _file_name(text) -> bool:
    """Whether ``text`` is the name of one file or folder: no path, nothing Windows or Linux reads as something else."""
    return (isinstance(text, str) and 0 < len(text) <= 100 and text.isprintable() and text == text.strip(" .")
            and not re.search(r'[\\/:*?"<>|]', text) and not _RESERVED.fullmatch(text))


def _ref_ok(text) -> bool:
    return text is None or (isinstance(text, str) and bool(_REF.fullmatch(text)) and ".." not in text)


def _shown(text) -> str:
    """Something unchecked, made fit for one line of the preview."""
    text = "".join(c for c in str(text) if c.isprintable())[:60].strip()
    return text or "?"


def _bad(section, n, name, note=None) -> Item:
    return Item(f"{section}:bad{n}", section, _shown(name), SKIP, note=note or tr("This entry is not valid."))


def _bare(url: str) -> str:
    return url.replace("https://", "", 1)


def _addon(n: int, e: dict, here: Here) -> Item:
    folder = e.get("folder")
    if not _file_name(folder) or folder.startswith("."):
        return _bad("addons", n, folder)
    item = Item("addons:" + folder.lower(), "addons", folder, SKIP)
    record = next((r for k, r in (here.config.get("addons") or {}).items() if k.lower() == folder.lower()), None)
    present = folder.lower() in {f.lower() for f in here.addon_folders}
    if _game_folder(folder):
        item.note = tr("Part of the game.")
    elif present and not addon_is_managed(record):
        item.note = tr("Already here and not managed by EqUpdater, so it is kept.")
    elif not e.get("managed"):
        item.note = tr("Already installed.") if present else tr("EqUpdater did not install it on the other computer, so its source is unknown.")
    else:
        git, branch, ref = e.get("git"), e.get("branch"), e.get("ref")
        url, _repo, problem = check_custom_addon_url(git) if isinstance(git, str) else (None, None, N_("unknown source"))
        if problem or not (_ref_ok(branch) and _ref_ok(ref)):
            item.note = tr(problem) if problem else tr("This entry is not valid.")
            return item
        url = gitcompare.repo_ref(url).url                 # rebuilt from its parts: no login, no port
        item.detail = " · ".join([_bare(url), *(pin for pin in (branch, ref) if pin)])
        if present:
            item.note = (tr("Already installed.") if gitcompare.same_repo(record.get("git"), url)
                         else tr("Installed here from another source, so it is kept."))
            return item
        # The branch and ref count too: GitHub serves the commits of every fork under the address of the listed repository.
        listed = next((f for f in here.listed_addons if f.lower() == folder.lower()), None)
        custom = not (listed and gitcompare.same_repo(here.listed_addons[listed], url)
                      and (branch, ref) == here.listed_pins.get(listed, (None, None)))
        item.action = INSTALL
        item.note = tr("Not in EqUpdater's list.") if custom else ""
        item.data = {"folder": folder, "git": url, "branch": branch, "ref": ref, "custom": custom}
    return item


def _mod(n: int, e: dict, here: Here) -> Item:
    if e.get("custom") is not None:
        return _custom_mod(n, e, here)
    mod = next((m for m in M.MODS_REGISTRY if m["id"] == e.get("id") and not m.get("custom") and not m.get("internal")), None)
    if mod is None:
        return _bad("mods", n, e.get("id"), tr("No longer in EqUpdater's list."))
    mid = mod["id"]
    item = Item("mods:" + mid, "mods", mod["name"], SKIP, detail=_bare(mod.get("repo_url") or ""))
    record = (here.config.get("mods") or {}).get(mid) or {}
    if mid in here.mods_found:
        item.note = (tr("Already installed.") if record.get("managed", bool(record.get("installed_version")))
                     else tr("Already here and not managed by EqUpdater, so it is kept."))
    elif mid in MONITOR_MODS:
        item.note = tr("Depends on the monitors of each computer.")
    elif not e.get("managed"):
        item.note = tr("EqUpdater did not install it on the other computer, so its source is unknown.")
    elif any((here.config.get("mods") or {}).get(t, {}).get("enabled") or t in here.mods_found for t in M.mod_twins(mid)):
        item.note = tr("Another build of this mod is installed here, so it is kept.")
    else:
        item.action, item.data = INSTALL, {"id": mid}
    return item


def _custom_mod(n: int, e: dict, here: Here) -> Item:
    custom = e["custom"] if isinstance(e["custom"], dict) else {}
    link, file = custom.get("link"), custom.get("file")
    name = _shown(file)
    try:
        src = M.parse_mod_release_link(link if isinstance(link, str) else "")
    except ValueError as exc:
        return _bad("mods", n, name, tr(str(exc)))
    if not isinstance(file, str) or not file.lower().endswith(M.CUSTOM_MOD_EXTS) or not _file_name(re.sub(r"[*?]|\[.\]", "x", file)):
        return _bad("mods", n, name)
    dll = file.lower().endswith(".dll")
    mid = M._custom_rec_id({**src, "dll": file} if dll else {**src, "asset": file})
    item = Item("mods:" + mid, "mods", name, SKIP, detail=_bare(_repo_link(src)))
    problem = M.custom_mod_conflict(file, src) if dll else None
    if any(m["id"] == mid for m in M.MODS_REGISTRY):
        item.note = tr("Already installed.")
    elif problem:
        item.note = tr(problem)
    elif dll and file.lower() in here.mods_folder:
        item.note = tr("There is already a file with this name here, so it is kept.")
    elif not e.get("managed"):
        item.note = tr("EqUpdater did not install it on the other computer, so its source is unknown.")
    else:
        item.action = INSTALL
        item.note = tr("Not in EqUpdater's list. You are asked before it is installed.")
        item.data = {"id": mid, "link": _repo_link(src), "file": file}
    return item


def _mpq(n: int, e: dict, here: Here) -> Item:
    try:
        file = mpq.pack_name(e["file"] if isinstance(e.get("file"), str) else "")
    except ValueError:
        return _bad("mpqs", n, e.get("file"))
    item = Item("mpqs:" + file.lower(), "mpqs", file, SKIP)
    here_already = {f.lower() for f in here.mpq_files}
    if file.lower() in here_already:
        item.note = tr("There is already a file with this name here, so it is kept.")
        return item
    if not e.get("managed"):
        item.note = tr("EqUpdater did not install it on the other computer, so its source is unknown.")
        return item
    if e.get("listed") is not None:
        entry = mpq_patch_for(e["listed"]) if isinstance(e["listed"], str) else None
        if entry is None:
            item.note = tr("No longer in EqUpdater's list.")
            return item
        item.name, source = f"{entry['name']} ({file})", mpq.catalogue_source(entry["file"])
    else:
        try:
            source = mpq.parse_source(_plain(e["link"]) if isinstance(e.get("link"), str) else "")
        except ValueError as exc:
            item.note = str(exc)
            return item
        asset = e.get("asset")
        if asset is not None:
            if source["kind"] == "url" or not _file_name(asset) or not asset.lower().endswith(".mpq"):
                item.note = tr("This entry is not valid.")
                return item
            source["asset"] = asset
        item.note = tr("Not in EqUpdater's list.")
    item.action, item.detail, item.data = INSTALL, mpq.describe_source(source), {"file": file, "source": source}
    return item


def _value(value, labels) -> str:
    if isinstance(value, bool):
        return tr("On") if value else tr("Off")
    return tr(labels[value]) if isinstance(labels, dict) and value in labels else _shown(value)


def _prefs(prefs: dict, here: Here) -> list:
    out, now = [], read_prefs(here.config, here.settings)
    for key, (label, kind) in PREFS.items():
        new = prefs.get(key)
        if new is None or new == now[key]:
            continue
        valid = isinstance(new, bool) if kind is bool else isinstance(new, str) and (kind is None or new in kind)
        if not valid:
            out.append(_bad("prefs", key, tr(label)))
        elif key == "skin" and new not in here.skins:
            out.append(_bad("prefs", key, tr(label), tr("The skin {name} is not on this computer.", name=_shown(new))))
        else:
            out.append(Item("prefs:" + key, "prefs", tr(label), CHANGE, note=f"{_value(now[key], kind)} → {_value(new, kind)}",
                            data={"key": key, "value": new}))
    return out


def _tweaks(tweaks: dict, here: Here) -> list:
    out = []
    for key, label in TWEAKS.items():
        new, now = tweaks.get(key), here.tweaks.get(key, TWEAKS_DEFAULTS[key])
        if new is None or new == now:
            continue
        if type(new) is not type(TWEAKS_DEFAULTS[key]) or clean_value(key, new) != new:
            out.append(_bad("tweaks", key, tr(label)))
            continue
        labels = {code: name for code, (_n, name) in LOCALES.items()}
        out.append(Item("tweaks:" + key, "tweaks", tr(label), CHANGE, note=f"{_value(now, labels)} → {_value(new, labels)}",
                        data={"key": key, "value": new}))
    return out


def _game(section: dict, here: Here) -> list:
    if not here.wtf:
        return []
    out = []
    source = _shown(section.get("from", "")).replace("/", " · ")
    for kind, files in G.checked(section).items():
        if not files:
            continue
        item = Item("game:" + kind, "game", tr(GAME[kind]), CHANGE)
        if not here.character:
            item.action, item.note = SKIP, tr("Log in to the game once on this computer, then download again.")
        else:
            new = G.differing(here.wtf, here.character, kind, files)
            if not new:
                continue
            item.note = f"{source} → {here.character.replace('/', ' · ')}"
            item.data = {"kind": kind, "files": new, "to": here.character}
        out.append(item)
    return out


def plan(manifest: dict, here: Here) -> list:
    """Every item of a manifest ``read`` accepted, with what a restore would do about it. Nothing on this computer is
    removed, replaced or taken over: an item is new here, a changed choice, or skipped with the reason."""
    out, seen = [], set()
    for section, one in (("addons", _addon), ("mods", _mod), ("mpqs", _mpq)):
        for n, entry in enumerate(manifest[section]):
            item = one(n, entry, here)
            if item.key not in seen:
                seen.add(item.key)
                out.append(item)
    out += _prefs(manifest["prefs"], here) + _tweaks(manifest["tweaks"], here) + _game(manifest.get("game") or {}, here)
    order = {m["id"]: i for i, m in enumerate(M.MODS_REGISTRY)}        # VanillaFixes, which loads the others, comes first
    return sorted(out, key=lambda i: (SECTIONS.index(i.section), i.action == SKIP,
                                      order.get(i.data.get("id"), len(order)) if i.section == "mods" else 0,
                                      i.name.lower() if i.section in ("addons", "mods", "mpqs") else ""))


def pick_file(names: list, pattern: str) -> str | None:
    """The file of a release a custom mod was installed from: the pattern matches later versions of its name too."""
    return pattern if pattern in names else next((n for n in names if fnmatch.fnmatch(n, pattern)), None)
