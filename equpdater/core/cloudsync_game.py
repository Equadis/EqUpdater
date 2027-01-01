"""The game's own settings that cloud sync carries: key bindings, chat settings and CAW DPS Meter's settings. Qt-free.

They live in ``WTF``. The player chooses one character, as ``ACCOUNT/Realm/Name``: an upload reads that character and its
account, a download writes to the chosen one. The account folder's name is the sign-in name, so it never leaves the
computer; the copy says only which realm and character it came from.

A downloaded copy is untrusted and CAW's files are Lua the game runs, so every file is checked before it is written:
bindings and chat against their line formats, Lua as data only (assignments of literals, nothing that runs).
"""

from __future__ import annotations

import base64
import os
import re
import zlib

from .. import config

MAX_FILE = 128 * 1024                   # one file, unpacked
LEVEL_KINDS = {"account": ("bindings", "caw"), "character": ("bindings", "chat", "caw")}
KINDS = ("bindings", "chat", "caw")
_FILES = {"bindings": ("bindings-cache.wtf",), "chat": ("chat-cache.txt",), "caw": ("SavedVariables", "CawDPSMeter.lua")}
CAW_ACCOUNT, CAW_CHARACTER = "CawDPSMeterDB", "CawDPSMeterCharDB"      # settings; its logs and threat data stay

_TOKEN = re.compile(r"""\s+|--(?!\[)[^\n]*|(?P<str>"(?:[^"\\\n]|\\.|\\\n)*"|'(?:[^'\\\n]|\\.|\\\n)*')
                        |(?P<num>-?(?:0x[0-9A-Fa-f]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?))
                        |(?P<name>[A-Za-z_]\w*)|(?P<punct>[{}\[\]=,;])""", re.X | re.S)
_LITERALS = ("true", "false", "nil")
_KEYWORDS = ("and break do else elseif end false for function if in local nil not or repeat return then true until while"
             .split())


def lua_is_data(text: str, names: tuple) -> bool:
    """Whether ``text`` is nothing but ``Name = literal`` for the given names: loading it can set them and do no more."""
    tokens, at = [], 0
    while at < len(text):
        m = _TOKEN.match(text, at)
        if not m:
            return False
        at = m.end()
        if m.lastgroup:
            tokens.append((m.lastgroup, m.group(m.lastgroup)))
    tokens.append(("end", ""))
    i = 0

    def take(punct):
        nonlocal i
        if tokens[i] == ("punct", punct):
            i += 1
            return True
        return False

    def value(depth):
        nonlocal i
        kind, word = tokens[i]
        if kind in ("str", "num") or (kind == "name" and word in _LITERALS):
            i += 1
            return True
        if depth > 40 or not take("{"):
            return False
        while not take("}"):
            kind, word = tokens[i]
            if take("["):
                if tokens[i][0] not in ("str", "num") and tokens[i][1] not in ("true", "false"):
                    return False
                i += 1
                if not (take("]") and take("=")):
                    return False
            elif kind == "name" and word not in _KEYWORDS and tokens[i + 1] == ("punct", "="):
                i += 2
            if not value(depth + 1):
                return False
            if not (take(",") or take(";")):
                return take("}")
        return True

    while tokens[i][0] != "end":
        kind, word = tokens[i]
        if kind != "name" or word not in names:
            return False
        i += 1
        if not (take("=") and value(0)):
            return False
    return True


def _blocks(text: str) -> dict:
    """The top-level assignments of a SavedVariables file, as the game writes it: each starts at the left edge."""
    out = {}
    for part in re.split(r"(?m)^(?=[A-Za-z_]\w* = )", text):
        m = re.match(r"([A-Za-z_]\w*) = ", part)
        if m:
            out[m[1]] = part.rstrip() + "\n"
    return out


def valid(kind: str, level: str, text: str) -> bool:
    if len(text.encode("utf-8")) > MAX_FILE:
        return False
    if kind == "caw":
        return lua_is_data(text, (CAW_ACCOUNT if level == "account" else CAW_CHARACTER,))
    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line.strip()]
    if not all(line.replace("\t", "").isprintable() and len(line) <= 300 for line in lines):
        return False
    if kind == "bindings":
        return all(re.fullmatch(r"bind \S+( [^ ].*)?", line) for line in lines)
    return bool(lines) and lines[0].startswith("VERSION")


def _pack(text: str) -> str:
    return base64.b64encode(zlib.compress(text.encode("utf-8"), 9)).decode("ascii")


def _unpack(packed) -> str | None:
    """The text of a stored file, or None: not ours, or larger than any real one (a small upload can unpack to gigabytes)."""
    if not isinstance(packed, str) or len(packed) > MAX_FILE * 2:
        return None
    try:
        d = zlib.decompressobj()
        raw = d.decompress(base64.b64decode(packed, validate=True), MAX_FILE + 1)
        return raw.decode("utf-8") if d.eof and len(raw) <= MAX_FILE else None
    except (ValueError, zlib.error):
        return None


def _text(path: str, limit: int = MAX_FILE) -> str | None:
    try:
        if os.path.getsize(path) > limit:
            return None
        with open(path, "rb") as f:
            return f.read().decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None


def _read_one(folder: str, kind: str, level: str) -> str | None:
    path = os.path.join(folder, *_FILES[kind])
    if kind == "caw" and level == "account":
        text = _blocks(_text(path, 64 * 1024 * 1024) or "").get(CAW_ACCOUNT)
    else:
        text = _text(path)
    return text if text and text.strip() and valid(kind, level, text) else None


def _dirs(folder: str) -> list:
    try:
        return sorted(n for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n)))
    except OSError:
        return []


def _used(folder: str) -> float:
    """When the game last saved this character."""
    times = [os.path.getmtime(p) for p in (folder, os.path.join(folder, "SavedVariables"), os.path.join(folder, "chat-cache.txt"))
             if os.path.exists(p)]
    return max(times, default=0)


def characters(wtf: str) -> list:
    """The characters this computer has, as ``ACCOUNT/Realm/Name``, the one played last first."""
    root, found = os.path.join(wtf, "Account"), []
    for account in _dirs(root):
        for realm in _dirs(os.path.join(root, account)):
            if realm != "SavedVariables":
                found += [(_used(os.path.join(root, account, realm, n)), f"{account}/{realm}/{n}") for n in _dirs(os.path.join(root, account, realm))]
    return [who for _t, who in sorted(found, reverse=True)]


def source(who: str) -> str:
    """``who`` without the account: what the copy and the preview may say."""
    return who.partition("/")[2]


def _folder(wtf: str, who: str, level: str) -> str:
    parts = who.split("/")
    return os.path.join(wtf, "Account", *(parts[:1] if level == "account" else parts))


def read(wtf: str, who: str) -> dict:
    """The chosen character's files, and its account's, as the manifest's ``game`` section."""
    out = {"from": source(who)}
    for level, kinds in LEVEL_KINDS.items():
        out[level] = {k: _pack(t) for k in kinds if (t := _read_one(_folder(wtf, who, level), k, level))}
    return out


def checked(section) -> dict:
    """A downloaded ``game`` section with only the files that pass: {kind: {level: text}}."""
    out = {k: {} for k in KINDS}
    for level, kinds in LEVEL_KINDS.items():
        files = section.get(level) if isinstance(section, dict) else None
        for kind in kinds if isinstance(files, dict) else ():
            text = _unpack(files.get(kind))
            if text is not None and valid(kind, level, text):
                out[kind][level] = text
    return out


def differing(wtf: str, who: str, kind: str, files: dict) -> dict:
    """Of the stored files of one kind, those the chosen character does not already have: {level: text}."""
    return {level: text for level, text in files.items() if _read_one(_folder(wtf, who, level), kind, level) != text}


def write(wtf: str, who: str, kind: str, files: dict):
    """Write the files to the chosen character and its account, each old one copied to the backups folder first."""
    if who not in characters(wtf):
        raise OSError("that character is not on this computer")
    for level, text in files.items():
        path = os.path.join(_folder(wtf, who, level), *_FILES[kind])
        if os.path.isfile(path):
            where = os.path.relpath(os.path.dirname(path), wtf)
            if not config.backup_file(path, os.path.join("cloud-restore-game", where)):
                raise OSError(f"could not keep a copy of {path}")
        if kind == "caw" and level == "account":
            old = _text(path, 64 * 1024 * 1024) if os.path.isfile(path) else ""
            if old is None:
                raise OSError(f"could not read {path}")
            text = "".join({**_blocks(old), CAW_ACCOUNT: text}.values())
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".equ-new", "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)
        os.replace(path + ".equ-new", path)
