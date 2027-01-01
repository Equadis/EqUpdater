"""Official client updates, installed from files the player already has. Qt-free.

EqUpdater downloads no game files. It reads the client manifest (the ``.torrent`` metadata: names, sizes and SHA-1 of
1 MiB pieces, ``core/manifest.py``), compares the installed client with it, and installs replacements the player brings:
a ZIP archive or a client folder that already holds the new files.

**What can be checked.** A torrent hashes pieces, not files: the files are laid end to end and cut every ``piece_length``
bytes, so a piece can hold the end of one file and the start of the next.

* A missing file, or one of the wrong size, is certain.
* A bad piece that lies wholly inside one file convicts that file.
* A bad piece shared by several files convicts only the ones too small to have a piece of their own ("suspect"); a file
  whose own pieces are all good is left alone.
* A piece that touches a file EqUpdater does not judge (a mod's DLL, ``realmlist.wtf``) convicts nothing, because that
  file is expected to differ.

``WoW.exe`` is patched on purpose, so it is compared through a clean copy of it when the one on disk does not verify.

**Installing** (``install``): every replacement is copied into a staging folder inside the game folder, verified there
against the manifest, and only then swapped in by rename, with the old file moved aside first. A journal records the
swaps, so a failure, or a crash found at the next start (``recover``), puts every old file back. Only files the manifest
names are ever written; nothing is deleted from the game folder that EqUpdater did not put aside itself.
"""

from __future__ import annotations

import filecmp
import hashlib
import json
import os
import shutil
import time
import zipfile
from dataclasses import dataclass, field

from .. import gamepaths
from . import atomic
from .manifest import _bdecode, _is_torrent_excluded

#: Player-edited files the manifest lists: installed when missing, never judged or replaced.
USER_FILES = frozenset({"realmlist.wtf"})
GAME_EXE = "WoW.exe"
WORK_DIR = ".equpdater-update"
_JOURNAL = "journal.json"
_CHUNK = 1 << 20

MISSING, OUTDATED, SUSPECT = "missing", "outdated", "suspect"


class UpdateError(RuntimeError):
    pass


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Entry:
    rel: str                 # "Data/patch-1.mpq"
    length: int
    offset: int


@dataclass
class Manifest:
    version: str
    piece_length: int
    pieces: bytes
    files: list              # [Entry], in torrent order

    def overlapping(self, index: int) -> list:
        """[(entry, start in the file, length)] for one piece."""
        lo = index * self.piece_length
        hi = lo + self.piece_length
        out = []
        for e in self.files:
            a, b = max(lo, e.offset), min(hi, e.offset + e.length)
            if a < b:
                out.append((e, a - e.offset, b - a))
        return out

    def span(self, e: Entry) -> range:
        if not e.length:
            return range(0)
        return range(e.offset // self.piece_length, (e.offset + e.length - 1) // self.piece_length + 1)

    def inside(self, e: Entry, index: int) -> bool:
        return index * self.piece_length >= e.offset and (index + 1) * self.piece_length <= e.offset + e.length

    def expected(self, index: int) -> bytes:
        return self.pieces[index * 20:index * 20 + 20]


def _safe_rel(parts) -> str:
    """The manifest's path as "a/b", refusing anything that could leave the game folder."""
    for p in parts:
        if p in ("", ".", "..") or any(c in p for c in "/\\:\0"):
            raise UpdateError(f"The client manifest names an unsafe path: {parts!r}")
    if not parts or parts[0].lower() == WORK_DIR:
        raise UpdateError(f"The client manifest names an unsafe path: {parts!r}")
    return "/".join(parts)


def parse_manifest(raw: bytes) -> Manifest:
    try:
        info = _bdecode(raw)[0][b"info"]
        piece_length, pieces = int(info[b"piece length"]), info[b"pieces"]
        files, offset = [], 0
        for f in info[b"files"]:
            rel = _safe_rel([p.decode("utf-8") for p in f[b"path"]])
            files.append(Entry(rel, int(f[b"length"]), offset))
            offset += files[-1].length
    except UpdateError:
        raise
    except Exception as exc:                                  # noqa: BLE001 - any malformed input
        raise UpdateError(f"The client manifest cannot be read ({exc}).") from exc
    if piece_length <= 0 or len(pieces) != 20 * -(-offset // piece_length):
        raise UpdateError("The client manifest is damaged (piece count).")
    return Manifest(hashlib.sha1(raw).hexdigest(), piece_length, pieces, files)


def judged(e: Entry) -> bool:
    parts = e.rel.split("/")
    return not _is_torrent_excluded(parts) and e.rel.lower() not in USER_FILES


def _path(root: str, rel: str) -> str:
    return gamepaths.game_path(root, *rel.split("/"))


def _stat(path: str):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns)


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def _piece_ok(m: Manifest, index: int, path_of) -> bool:
    """Hash one piece from what ``path_of(entry)`` names, a path or a ``read(start, length)``; False when any of them
    is short or missing."""
    h = hashlib.sha1()
    for e, start, n in m.overlapping(index):
        path = path_of(e)
        if path is None:
            return False
        try:
            if callable(path):
                block = path(start, n)
                if len(block) != n:
                    return False
                h.update(block)
                continue
            with open(path, "rb") as f:
                f.seek(start)
                while n:
                    block = f.read(min(_CHUNK, n))
                    if not block:
                        return False
                    h.update(block)
                    n -= len(block)
        except (OSError, zipfile.BadZipFile, RuntimeError):
            return False
    return h.digest() == m.expected(index)


class PieceCache:
    """Pieces already found good, remembered by the expected hash and the size and time of every file in them, so only
    what changed (on disk or in the manifest) is read again."""

    def __init__(self, path: str | None):
        self.path, self.good, self._seen, self._stats = path, set(), set(), {}
        if path:
            try:
                with open(path, encoding="utf-8") as f:
                    self.good = set(json.load(f)["good"])
            except (OSError, ValueError, KeyError, TypeError):
                pass

    def check(self, m: Manifest, index: int, path_of) -> bool:
        parts = []
        for e, start, n in m.overlapping(index):
            path = path_of(e)
            if path not in self._stats:               # one stat a file: a cache lasts one check
                self._stats[path] = _stat(path or "")
            parts.append((e.rel, start, n, path, self._stats[path]))
        key = hashlib.sha1(repr((m.expected(index), parts)).encode()).hexdigest()
        if key in self.good:
            self._seen.add(key)
            return True
        ok = _piece_ok(m, index, path_of)
        if ok:
            self.good.add(key)
            self._seen.add(key)
        return ok

    def save(self, prune: bool = True):
        if not self.path:
            return
        try:
            atomic.write_text(self.path, json.dumps({"good": sorted(self._seen if prune else self.good)}),
                              encoding="utf-8")
        except OSError:
            pass


@dataclass
class Report:
    version: str
    files: dict = field(default_factory=dict)        # rel -> MISSING | OUTDATED | SUSPECT
    exe_base: str = ""                               # a clean WoW.exe that matches this manifest, when one was found
    checked: int = 0

    @property
    def update_available(self) -> bool:
        return bool(self.files)


def check(client_dir: str, m: Manifest, cache: PieceCache | None = None, exe_candidates=(), cancel=None,
          progress=None) -> Report:
    """Compare ``client_dir`` with the manifest. Reads only. ``exe_candidates`` are clean copies of WoW.exe to compare
    through when the installed one is patched."""
    cache = cache or PieceCache(None)
    report = Report(m.version)
    on_disk = {e.rel: _path(client_dir, e.rel) for e in m.files}
    wrong = set()                                    # certain without hashing
    for e in m.files:
        st = _stat(on_disk[e.rel])
        if st is None:
            wrong.add(e.rel)
            if not _is_torrent_excluded(e.rel.split("/")):
                report.files[e.rel] = MISSING
        elif st[0] != e.length:
            wrong.add(e.rel)
            if judged(e):
                report.files[e.rel] = OUTDATED

    exe = next((e for e in m.files if e.rel == GAME_EXE), None)
    if exe is not None:
        report.exe_base = _clean_exe(m, exe, on_disk, cache, exe_candidates, cancel)
        if report.exe_base and report.exe_base != on_disk[exe.rel] and _patched_copy(on_disk[exe.rel], report.exe_base):
            on_disk[exe.rel] = report.exe_base
            wrong.discard(exe.rel)
            report.files.pop(exe.rel, None)

    total = len(m.files and m.pieces) // 20
    bad = []
    for index in range(total):
        _check_cancel(cancel)
        parts = m.overlapping(index)
        if any(e.rel in wrong for e, _s, _n in parts):
            continue
        if not cache.check(m, index, lambda e: on_disk[e.rel]):
            bad.append(index)
        report.checked += 1
        if progress and index % 64 == 0:
            progress(index, total)

    own_bad, shared_bad = set(), []
    for index in bad:
        parts = [e for e, _s, _n in m.overlapping(index)]
        if len(parts) == 1 or any(m.inside(e, index) for e in parts):
            own_bad.update(e.rel for e in parts if judged(e))
        elif all(judged(e) for e in parts):
            shared_bad.append(parts)
    for rel in own_bad:
        report.files[rel] = OUTDATED
    for parts in shared_bad:
        for e in parts:                               # a file with pieces of its own is judged by those alone
            if not any(m.inside(e, i) for i in m.span(e)):
                report.files.setdefault(e.rel, SUSPECT)
    cache.save()
    return report


def _clean_exe(m, exe, on_disk, cache, candidates, cancel) -> str:
    """The first of the installed WoW.exe and ``candidates`` whose own pieces all match, or ""."""
    inner = [i for i in m.span(exe) if m.inside(exe, i)]
    for path in [on_disk[exe.rel], *candidates]:
        st = _stat(path)
        if st is None or st[0] != exe.length or not inner:
            continue
        _check_cancel(cancel)
        if all(cache.check(m, i, lambda e, p=path: p) for i in inner):
            return path
    return ""


def _patched_copy(installed: str, base: str, limit: int = 4096) -> bool:
    """Whether ``installed`` is ``base`` with only tweak-sized changes."""
    try:
        with open(installed, "rb") as a, open(base, "rb") as b:
            x, y = a.read(), b.read()
    except OSError:
        return False
    if len(x) != len(y):
        return False
    changed = 0
    for off in range(0, len(x), 4096):
        p, q = x[off:off + 4096], y[off:off + 4096]
        if p != q:
            changed += sum(1 for i, j in zip(p, q) if i != j)
            if changed > limit:
                return False
    return True


# -- the player's files ------------------------------------------------------------------------------------------------

class Source:
    """A client folder or a ZIP of one; the client may sit in one subfolder of it."""

    def __init__(self, path: str, m: Manifest):
        self.path, self._zip, self._names = path, None, {}
        wanted = {e.rel.lower(): e.rel for e in m.files}
        if os.path.isdir(path):
            found = []
            for e in m.files:
                if os.path.isfile(_path(path, e.rel)):
                    found.append(e.rel)
            if not found:
                for child in sorted(os.listdir(path)):
                    sub = os.path.join(path, child)
                    if os.path.isdir(sub) and any(os.path.isfile(_path(sub, e.rel)) for e in m.files):
                        self.path = sub
                        break
            self._names = {e.rel: _path(self.path, e.rel) for e in m.files if os.path.isfile(_path(self.path, e.rel))}
        else:
            try:
                self._zip = zipfile.ZipFile(path)
            except (OSError, zipfile.BadZipFile) as exc:
                raise UpdateError(f"This is not a ZIP archive that can be read ({exc}).") from exc
            infos = [i for i in self._zip.infolist() if not i.is_dir()]
            prefixes = {""} | {i.filename.split("/", 1)[0] + "/" for i in infos if "/" in i.filename}

            def matches(prefix):
                return {wanted[i.filename[len(prefix):].lower()]: i for i in infos
                        if i.filename.startswith(prefix) and i.filename[len(prefix):].lower() in wanted}
            self._names = max((matches(p) for p in sorted(prefixes)), key=len)
        if not self._names:
            self.close()
            raise UpdateError("No file of this client was found there.")

    def has(self, rel: str) -> bool:
        return rel in self._names

    def size(self, rel: str) -> int:
        item = self._names[rel]
        return item.file_size if self._zip else os.path.getsize(item)

    def reader(self, rel: str):
        """``read(start, length)`` of one file, without unpacking it."""
        item = self._names[rel]

        def read(start, n):
            with (self._zip.open(item) if self._zip else open(item, "rb")) as f:
                f.seek(start)
                return f.read(n)
        return read

    def copy(self, rel: str, dest: str, cancel=None):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        item = self._names[rel]
        try:
            with (self._zip.open(item) if self._zip else open(item, "rb")) as src, open(dest, "wb") as out:
                while True:
                    _check_cancel(cancel)
                    block = src.read(_CHUNK)
                    if not block:
                        break
                    out.write(block)
                out.flush()
                os.fsync(out.fileno())
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:      # RuntimeError: an encrypted ZIP
            raise UpdateError(f"{rel} could not be read from your files ({exc}).") from exc

    def close(self):
        if self._zip:
            self._zip.close()


@dataclass
class Staged:
    folder: str
    files: list = field(default_factory=list)        # rel paths verified and ready to swap in
    absent: list = field(default_factory=list)       # needed, but not in the player's files
    rejected: list = field(default_factory=list)     # in the player's files, but not what the manifest describes


def stage(client_dir: str, m: Manifest, report: Report, source: Source, cancel=None, progress=None) -> Staged:
    """Copy what the client needs out of ``source`` and verify it. Writes only inside the work folder."""
    work = os.path.join(client_dir, WORK_DIR)
    out = Staged(os.path.join(work, "staged"))
    shutil.rmtree(out.folder, ignore_errors=True)
    by_rel = {e.rel: e for e in m.files}
    needed = []
    for rel in report.files:
        if not source.has(rel):
            out.absent.append(rel)
        elif source.size(rel) != by_rel[rel].length:
            out.rejected.append(rel)
        else:
            needed.append(rel)
    total = sum(by_rel[r].length for r in needed)
    free = shutil.disk_usage(client_dir).free
    if total + 64 * _CHUNK > free:
        raise UpdateError(f"Not enough free disk space: {total // _CHUNK} MB are needed.")

    staged, done = {}, 0
    for rel in needed:
        if progress:
            progress(done, total, rel)
        staged[rel] = _path(out.folder, rel)
        source.copy(rel, staged[rel], cancel)
        done += by_rel[rel].length

    def candidates(e):
        """Where a neighbouring file's bytes may come from, best first. Neighbours are only read, never installed."""
        if e.rel in staged:
            return [staged[e.rel]]
        found = []
        if source.has(e.rel) and source.size(e.rel) == e.length:
            found.append(source.reader(e.rel))
        if e.rel == GAME_EXE and report.exe_base:
            found.append(report.exe_base)
        found.append(_path(client_dir, e.rel))
        return found

    for rel in needed:
        e = by_rel[rel]
        own = proven = shared_bad = 0
        own_bad = False
        for index in m.span(e):
            _check_cancel(cancel)
            if m.inside(e, index):
                own += 1
                if _piece_ok(m, index, lambda x: staged[rel]):
                    proven += 1
                    continue
                own_bad = True
                break
            options = {x.rel: candidates(x) for x, _s, _n in m.overlapping(index)}
            options[rel] = [staged[rel]]
            if any(_piece_ok(m, index, lambda x, k=k: options[x.rel][k]) for k in (0, -1)):
                proven += 1
            elif all(judged(x) for x, _s, _n in m.overlapping(index)):
                shared_bad += 1
        # a bad shared piece does not condemn a file with good pieces of its own: the neighbour may be at fault
        if own_bad or not proven or (shared_bad and not own):
            out.rejected.append(rel)
        elif not _same(staged[rel], _path(client_dir, rel)):      # a suspect that turns out current stays
            out.files.append(rel)
    return out


def _same(a: str, b: str) -> bool:
    try:
        return filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


# -- swapping them in --------------------------------------------------------------------------------------------------

def _journal_path(client_dir: str) -> str:
    return os.path.join(client_dir, WORK_DIR, _JOURNAL)


def pending_recovery(client_dir: str) -> bool:
    return os.path.isfile(_journal_path(client_dir))


def recover(client_dir: str) -> list:
    """Undo an installation that did not finish. Returns the files put back."""
    path = _journal_path(client_dir)
    try:
        with open(path, encoding="utf-8") as f:
            journal = json.load(f)
    except OSError:
        return []
    except ValueError as exc:
        raise UpdateError(f"The record of an unfinished update is damaged: {path}") from exc
    restored = []
    backup = os.path.join(client_dir, WORK_DIR, journal["backup"])
    for item in reversed(journal["files"]):
        target, saved = _path(client_dir, item["rel"]), _path(backup, item["rel"])
        if item["existed"]:
            if os.path.exists(saved):                        # not moved yet otherwise: the old file is still in place
                os.replace(saved, target)
                restored.append(item["rel"])
        elif os.path.exists(target):
            os.remove(target)
            restored.append(item["rel"])
    os.remove(path)
    return restored


def install(client_dir: str, staged: Staged, keep=frozenset(), replace=os.replace) -> str:
    """Swap the verified files in, all or none. Returns the backup folder, or "" when nothing was worth keeping:
    ``keep`` names the files whose old copy stays (the ones that may hold the player's own changes)."""
    name = os.path.join("backup", time.strftime("%Y%m%d-%H%M%S"))
    backup = os.path.join(client_dir, WORK_DIR, name)
    items = [{"rel": rel, "existed": os.path.exists(_path(client_dir, rel))} for rel in staged.files]
    atomic.write_text(_journal_path(client_dir), json.dumps({"backup": name, "files": items}), encoding="utf-8")
    try:
        for item in items:
            rel = item["rel"]
            target = _path(client_dir, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if item["existed"]:
                saved = _path(backup, rel)
                os.makedirs(os.path.dirname(saved), exist_ok=True)
                replace(target, saved)
            replace(_path(staged.folder, rel), target)
    except BaseException as exc:
        recover(client_dir)
        if isinstance(exc, OSError):
            raise UpdateError(f"Could not replace a game file, so every file was put back: {exc}") from exc
        raise
    os.remove(_journal_path(client_dir))                     # committed
    for item in items:
        if item["existed"] and item["rel"] not in keep:
            try:
                os.remove(_path(backup, item["rel"]))
            except OSError:
                pass
    shutil.rmtree(staged.folder, ignore_errors=True)
    for root, _dirs, _files in os.walk(os.path.join(client_dir, WORK_DIR), topdown=False):
        try:
            os.rmdir(root)                                   # only empty ones go
        except OSError:
            pass
    return backup if os.path.isdir(backup) else ""
