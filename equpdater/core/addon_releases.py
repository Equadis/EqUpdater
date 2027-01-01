"""Addons that come as a package from a GitHub release: one download, one row, often many folders. Qt-free.

``clients.active().release_addons`` is the list; it is empty for 1.12, and then nothing here does anything. The record of an
installed one is an ordinary addon record under its main folder, in the client's own config, with two more keys::

    "sha":     the release's tag
    "release": {"repo", "asset", "published"}     where it came from and when that release was published
    "folders": {folder: fingerprint}              every folder the package put into AddOns

**A folder is EqUpdater's only while it is exactly what was installed.** Any other folder a package would replace, somebody
else's or a changed one, stops the install (``FoldersInTheWay``) until the player says yes, and is copied to the backups first.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import stat
import time
import zipfile

from .. import versions
from ..config import load_config, new_addon_record, update_config
from ..gitcompare import Ancestry, same_repo
from ..hashing import folder_hash
from ..planner import plan
from ..states import Status
from . import addons as A, clients, fileops, mods as M, oplock
from .forever_addons import INTERFACE, ReleaseAddon
from .logsink import log

CACHE = "addon_release_cache"           # in the client's config: {repo: {"timestamp", "fetched", "release"}}
MAX_UNPACKED = 1 << 30
#: What no file of an addon is called: these mean something else to Windows than a name.
_BAD_NAME = re.compile(r'.*[<>:"|?*\x00-\x1f].*|.*[ .]|(con|prn|aux|nul|com\d|lpt\d)(\..*)?|', re.I | re.S)


class FoldersInTheWay(Exception):
    """The package holds folders that are in AddOns already and are not, or no longer, what EqUpdater installed."""

    def __init__(self, folders: list, url: str):
        super().__init__(", ".join(folders))
        self.folders, self.url = folders, url


# -- which addon a folder is ----------------------------------------------------------------------------------------

def listed_as(url: str) -> ReleaseAddon | None:
    """The listed addon that comes from this repository."""
    return next((e for e in clients.active().release_addons if same_repo(e.url, url)), None)


def entry_for(folder: str, saved: dict | None) -> ReleaseAddon | None:
    """The release addon that ``folder`` is, or could become. An installed one keeps its own source, listed or not; a folder
    managed from a Git repository is none."""
    listed = next((e for e in clients.active().release_addons if e.folder == folder), None)
    came = (saved or {}).get("release")
    if came:
        return listed if listed and listed.repo == came["repo"] else ReleaseAddon(folder, folder, came["repo"], came["asset"])
    return None if A.addon_is_managed(saved) else listed


def companions(records: dict, root: str) -> set:
    """The folders in AddOns that belong to the row of another one."""
    return {n for main, saved in records.items() if saved.get("folders") and os.path.isdir(os.path.join(root, main))
            for n in saved["folders"] if n != main}


# -- the latest release ---------------------------------------------------------------------------------------------

def _package(entry: ReleaseAddon, rel: dict) -> dict:
    found = M._pick_asset(rel["assets"], entry.asset, "nolib")
    if not found:
        raise A.AddonProblem("unsupported")
    return found


def latest(entry: ReleaseAddon, force: bool = False) -> dict:
    """The newest release, asked at most once an hour (``force``: now), and of GitHub's counted API only when its tag has
    changed or the last answer is six hours old. Raises when it cannot be told; the reason stays in ``A.ADDON_LOOKUP_FAILURES`` until it can."""
    now, key = time.time(), entry.url + "#"
    known = load_config().get(CACHE, {}).get(entry.repo)
    try:
        if force or not known or now - known["timestamp"] >= A.ADDON_SHA_CACHE_TTL:
            owner, repo = entry.repo.split("/")
            rel = M._unchanged_release({"kind": "github_release", "owner": owner, "repo": repo}, known, now)
            if rel is not None:
                known = {**known, "timestamp": now}
            else:
                found = M._github_latest(owner, repo, raise_errors=True)
                known = {"timestamp": now, "fetched": now,
                         "release": {**M._slim_release(found), "published_at": found.get("published_at") or ""}}
            update_config(lambda c: c.setdefault(CACHE, {}).__setitem__(entry.repo, known))
        _package(entry, known["release"])
    except Exception as e:
        A.ADDON_LOOKUP_FAILURES[key] = str(e)
        raise
    A.ADDON_LOOKUP_FAILURES.pop(key, None)
    return known["release"]


def order(saved: dict, rel: dict) -> Ancestry:
    """How ``rel`` relates to the installed release. The dates decide: tags of one project do not always sort (v432, v432.1;
    3.9.124, r126). A later release with lower numbers is the update of an old branch, and never replaces a newer one."""
    was, now = saved["release"]["published"], rel["published_at"]
    if was == now:
        return Ancestry.IDENTICAL
    a, b = (v and versions.Version(v.parts, "", v.raw) for v in map(versions.parse, (saved["sha"], rel["tag_name"])))
    if now < was or (a and b and versions.compare(a, b) is versions.Ordering.OLDER):
        return Ancestry.LOCAL_AHEAD
    return Ancestry.REMOTE_AHEAD


def fingerprint(folders: dict) -> str:
    return hashlib.sha256("\n".join(f"{n}\0{h}" for n, h in sorted(folders.items())).encode()).hexdigest()


def status(entry: ReleaseAddon, saved: dict, root: str, remote_checks: bool, force: bool, hashed: bool = True) -> dict:
    """What the row of an installed release addon says. Without ``remote_checks``: from the last answer, no network. Without
    ``hashed``: its files are taken as unchanged, because reading them all takes seconds (a quest addon is 200 MB)."""
    if remote_checks:
        try:
            latest(entry, force)
        except Exception as e:
            log(f"Addon source check failed: {entry.folder} from {entry.url}: {e}")
    failed = A.addon_lookup_reason(entry.url)
    rel = None if failed else (load_config().get(CACHE, {}).get(entry.repo) or {}).get("release")
    tag = rel["tag_name"] if rel else None if failed else saved["sha"]
    decision = plan(A.addon_component(
        entry.folder, saved, installed=True, remote_sha=tag, lookup_failed=bool(failed),
        ancestry_result=order(saved, rel) if rel else Ancestry.IDENTICAL,
        current_hash=fingerprint({n: folder_hash(os.path.join(root, n)) for n in saved["folders"]}) if hashed
        else saved["content_hash"]))
    out = {"plan": decision, "status": A.ADDON_STATUS_NAMES[decision.status], "reason": decision.reason,
           "remote_sha": tag, "installed_sha": saved["sha"]}
    if failed and decision.status is Status.UNVERIFIABLE:
        out["check_failed"] = failed
    return out


# -- installing -----------------------------------------------------------------------------------------------------

def unpack(data: bytes, main: str, target: str) -> dict:
    """Unpack a package's addon folders into ``target``: {folder: fingerprint}. An archive with a link, a path that leads
    anywhere else, or a name Windows reads differently is refused whole. Files beside the folders are left out."""
    files, size = [], 0
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            parts = info.filename.replace("\\", "/").split("/")
            if info.is_dir():
                parts.pop()
            size += info.file_size
            if any(_BAD_NAME.fullmatch(p) for p in parts) or stat.S_ISLNK(info.external_attr >> 16) or size > MAX_UNPACKED:
                raise zipfile.BadZipFile(f"refused: {info.filename!r}")
            if len(parts) > 1 and not info.is_dir():
                files.append((info, parts))
        for info, parts in files:
            dest = os.path.join(target, *parts)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with zf.open(info) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
    names = [n for n in sorted({parts[0] for _i, parts in files})
             if A.find_toc(os.path.join(target, n), n) and not n.lower().startswith("blizzard_")]     # the game's own
    if main not in names:
        raise zipfile.BadZipFile(f"no addon {main} in it")
    home = os.path.join(target, main)
    tocs = [A.read_toc_file(os.path.join(home, f)) for f in os.listdir(home) if f.lower().endswith(".toc")]
    if not any(INTERFACE.search(v) for toc in tocs for k, v in toc.items() if k.startswith("Interface")):
        raise A.AddonProblem("unsupported")
    return {n: folder_hash(os.path.join(target, n)) for n in names}


def _download(asset: dict) -> bytes:
    url = asset["browser_download_url"]
    kept = A._ARCHIVES.pop(url, None)               # kept while the player was asked about folders in the way
    if kept and time.time() - kept[0] <= A._ARCHIVE_KEEP:
        return kept[1]
    log(f"  Downloading {asset['name']}…")
    data = A._download_archive(url)
    try:
        M._check_digest(asset, data)
    except RuntimeError as e:
        raise zipfile.BadZipFile(str(e)) from e
    return data


def forget_download(url: str):
    A._ARCHIVES.pop(url, None)


def _put_back(old: str, root: str):
    """Return the folders set aside in ``old`` to AddOns, where their place is still empty."""
    for n in os.listdir(old) if os.path.isdir(old) else ():
        if not os.path.lexists(os.path.join(root, n)):
            fileops.replace(os.path.join(old, n), os.path.join(root, n))


def _swap(work: str, root: str, out: list, new: dict):
    """Set the folders ``out`` aside and move ``new`` in: all of it, or none. ``old`` exists exactly as long as an interrupted
    swap has to be undone, by the lines below or by the next install."""
    old, fresh, moved = os.path.join(work, "old"), os.path.join(work, "new"), []
    os.makedirs(old)
    os.makedirs(root, exist_ok=True)
    try:
        for n in out:
            fileops.replace(os.path.join(root, n), os.path.join(old, n))
        for n in new:
            fileops.replace(os.path.join(fresh, n), os.path.join(root, n))
            moved.append(n)
    except BaseException:
        for n in moved:
            fileops.replace(os.path.join(root, n), os.path.join(fresh, n))
        _put_back(old, root)
        os.rmdir(old)
        raise
    fileops.replace(old, os.path.join(work, "done"))


@oplock.guarded(0, "installing an addon")
def install(client_dir: str, entry: ReleaseAddon, consent: frozenset = frozenset()) -> dict:
    """Install or update from the latest release; returns the new record. ``consent`` names the folders the player agreed to
    have replaced: they are copied to the backups first."""
    root = A.writable_addons_path(client_dir)
    work = os.path.join(client_dir, M.STAGING_NAME, "addon-" + entry.folder)
    _put_back(os.path.join(work, "old"), root)
    fileops.rmtree(work)
    rel = latest(entry)
    saved = load_config().get("addons", {}).get(entry.folder) or {}
    mine = saved["folders"] if saved.get("release") and A.addon_is_managed(saved) else {}
    if mine and entry.folder not in consent and os.path.isdir(os.path.join(root, entry.folder)) \
            and order(saved, rel) is Ancestry.LOCAL_AHEAD:
        raise A.AddonProblem("older")
    asset = _package(entry, rel)
    data = _download(asset)
    try:
        new = unpack(data, entry.folder, os.path.join(work, "new"))
        ours = {n.lower(): h for n, h in mine.items()}
        out, foreign = [], []
        for n in new:
            if os.path.lexists(os.path.join(root, n)):
                out.append(n)
                if folder_hash(os.path.join(root, n)) not in (new[n], ours.get(n.lower())):
                    foreign.append(n)
        for n in mine:                                  # no longer in the package: goes too, unless the player changed it
            there = os.path.join(root, n)
            if n.lower() not in {x.lower() for x in new} and os.path.lexists(there) and (
                    n in consent or folder_hash(there) == mine[n]):
                out.append(n)
        if not consent.issuperset(foreign):
            A._ARCHIVES[asset["browser_download_url"]] = (time.time(), data)
            raise FoldersInTheWay(foreign, asset["browser_download_url"])
        for n in out:
            if n in consent and not M.backup_component(os.path.join(root, n), "addons"):
                raise A.AddonProblem("backup", name=n)
        _swap(work, root, out, new)
    finally:
        if not os.path.isdir(os.path.join(work, "old")):
            try:
                fileops.rmtree(work)
            except OSError as e:
                log(f"  Could not remove {work}: {e}")
        M.clean_staging(client_dir)
    log(f"  Installed {entry.folder} {rel['tag_name']} ({len(new)} folders)")
    return {**new_addon_record(managed=True, git=entry.url, sha=rel["tag_name"], content_hash=fingerprint(new)),
            "release": {"repo": entry.repo, "asset": entry.asset, "published": rel["published_at"]}, "folders": new}


def write_record(config: dict, folder: str, record: dict):
    """Save an installed package's record. A folder it now holds belongs to no other addon's record any more."""
    names = {n.lower() for n in record["folders"]}
    records = config.setdefault("addons", {})
    for other, saved in list(records.items()):
        if other != folder and other.lower() in names:
            del records[other]
        elif other != folder and saved.get("folders"):
            saved["folders"] = {n: h for n, h in saved["folders"].items() if n.lower() not in names}
            saved["content_hash"] = fingerprint(saved["folders"])
    records[folder] = record
