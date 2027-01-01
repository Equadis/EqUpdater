"""The Tweaks page for WoW: Forever. Qt-free.

This client is changed only through its own settings file, ``WTF/Config.wtf``: its program is never patched, and it loads no
mods or MPQ patches. A row writes a setting only after the player has changed it. What the file said before the first write
is kept, so Reset puts the player's own settings back. The game rewrites the file when it closes, so nothing is written while
it runs.
"""

from __future__ import annotations

import os
import re
import shutil

from .. import config, gamepaths
from ..i18n import N_
from . import forever
from .tweaks_service import TweaksService

RECORD = "forever_tweaks"                    # in this client's config.json: {setting: what the file said before, or None}
LINE = re.compile(r'^\s*SET\s+(\S+)\s+"(.*)"\s*$', re.I)

NOT_CREATED = N_("Start the game once first, so it can create its settings file.")
RUNNING = N_("Close the game first: it rewrites its settings when it closes.")

# (id, label, kind, tip, lowest, highest, step, the game's default)
ITEMS = (
    (None, N_("GRAPHICS")),
    ("maxFPS", N_("Frame Rate Limit"), "number", N_("The most frames a second the game draws; 0 is no limit. [0–240]"),
     0, 240, 5, 0),
    ("maxFPSBk", N_("Background Frame Rate Limit"), "number",
     N_("The same while the game is not the window in front; 0 is no limit. [0–240]"), 0, 240, 5, 30),
    ("groundEffectDist", N_("Ground Clutter Distance"), "number", N_("How far grass and small rocks are drawn. [40–320]"),
     40, 320, 10, 100),
    ("groundEffectDensity", N_("Ground Clutter Density"), "number", N_("How thick grass and small rocks are. [16–128]"),
     16, 128, 8, 48),
    ("ffxGlow", N_("Full Screen Glow"), "checkbox", N_("The soft glow over the whole picture."), None, None, 1, True),
    ("ffxDeath", N_("Death Effect"), "checkbox", N_("The grey picture while you are dead."), None, None, 1, True),
    (None, N_("CAMERA")),
    ("farCamera", N_("Farthest Camera"), "checkbox", N_("Lets the camera zoom out as far as the game allows."),
     None, None, 1, False),
    (None, N_("SOUND")),
    ("soundInBackground", N_("Sound in Background"), "checkbox", N_("The game keeps its sound while another window is in front."),
     None, None, 1, False),
)
ROWS = {i[0]: i for i in ITEMS if i[0]}
DEFAULTS = {tid: i[7] for tid, i in ROWS.items()}

# the settings behind each row
CVARS = {"maxFPS": ("useMaxFPS", "maxFPS"), "maxFPSBk": ("useMaxFPSBk", "maxFPSBk"),
         "groundEffectDist": ("groundEffectDist",), "groundEffectDensity": ("groundEffectDensity",),
         "ffxGlow": ("ffxGlow",), "ffxDeath": ("ffxDeath",),
         "farCamera": ("cameraDistanceMaxZoomFactor",), "soundInBackground": ("Sound_EnableSoundWhenGameIsInBG",)}


def path_of(game_dir: str) -> str:
    return gamepaths.game_path(game_dir, "WTF", "Config.wtf")


def _lines(path: str) -> list:
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read().splitlines(keepends=True)


def read_cvars(path: str) -> dict:
    """{setting in lower case: its text} as Config.wtf has it; {} when there is no file."""
    try:
        return {m.group(1).lower(): m.group(2) for m in map(LINE.match, _lines(path)) if m}
    except OSError:
        return {}


def write_cvars(path: str, changes: dict):
    """Set each setting of ``changes`` in Config.wtf, or take its line out (None). Every other line stays as it was."""
    lines = _lines(path)
    newline = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    left = {k.lower(): (k, v) for k, v in changes.items()}
    out = []
    for line in lines:
        m = LINE.match(line)
        if not m or m.group(1).lower() not in left:
            out.append(line if line.endswith(("\n", "\r")) else line + newline)
            continue
        name, value = left.pop(m.group(1).lower())
        if value is not None:
            out.append(f'SET {name} "{value}"{newline}')
    out += [f'SET {name} "{value}"{newline}' for name, value in left.values() if value is not None]
    temp = path + ".equpdater"
    with open(temp, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write("".join(out))
    os.replace(temp, path)


def _number(text, default: int) -> int:
    try:
        return int(float(text))
    except (TypeError, ValueError, OverflowError):
        return default


def values_from(cvars: dict) -> dict:
    out = dict(DEFAULTS)
    for tid, names in CVARS.items():
        found = cvars.get(names[-1].lower())
        if tid in ("maxFPS", "maxFPSBk"):
            if cvars.get(names[0].lower()) == "0":
                out[tid] = 0
            elif found is not None:
                out[tid] = _number(found, DEFAULTS[tid])
        elif found is None:
            continue
        elif tid == "farCamera":
            out[tid] = _number(float(found) * 10 if found.replace(".", "", 1).isdigit() else None, 0) >= 26
        elif ROWS[tid][2] == "checkbox":
            out[tid] = found != "0"
        else:
            out[tid] = _number(found, DEFAULTS[tid])
    return out


def cvars_for(tid: str, value) -> dict:
    if tid in ("maxFPS", "maxFPSBk"):
        use, limit = CVARS[tid]
        return {use: "1", limit: str(value)} if value else {use: "0"}
    if tid == "farCamera":
        return {CVARS[tid][0]: "2.6" if value else "1.9"}
    return {CVARS[tid][0]: str(int(value))}


class ForeverTweaksService(TweaksService):
    missing_text = NOT_CREATED

    def __init__(self, settings, tasks):
        super().__init__(settings, tasks, load=self._read)
        self.saved, self.values = dict(DEFAULTS), dict(DEFAULTS)

    def rows(self) -> list:
        out = []
        for item in ITEMS:
            if item[0] is None:
                out.append({"id": "", "label": item[1], "kind": "section"})
                continue
            tid, label, kind, tip, low, high, step, default = item
            out.append({"id": tid, "label": label, "kind": kind, "tip": tip, "value": self.values.get(tid), "min": low,
                        "max": high, "step": step, "default": default, "changed": self.values.get(tid) != self.saved.get(tid)})
        return out

    def _read(self) -> dict:
        game = self.game_dir()
        return values_from(read_cvars(path_of(game)) if game else {})

    def has_game(self) -> bool:
        game = self.game_dir()
        return bool(game) and os.path.isfile(path_of(game))

    def set_value(self, tid: str, raw):
        if tid not in ROWS:
            return None
        _tid, _label, kind, _tip, low, high, _step, default = ROWS[tid]
        self.values[tid] = bool(raw) if kind == "checkbox" else max(low, min(high, _number(raw, default)))
        return self.values[tid]

    def apply(self, on_done=None):
        changes = {}
        for tid, value in self.values.items():
            if value != self.saved.get(tid):
                changes.update(cvars_for(tid, value))
        return self._write(changes, "apply", on_done)

    def reset(self, on_done=None):
        return self._write(None, "reset", on_done)

    def change(self, changes: dict, why: str, on_done=None):
        return False                                    # cloud sync is not offered for this client

    def _write(self, changes, why: str, on_done):
        """``changes`` for Config.wtf, or None to put back what was there before EqUpdater."""
        if self.busy:
            return False
        self.busy, self.message, self.message_error = True, "", False
        game = self.game_dir()

        def work():
            if not game:
                return "Game folder not set.", None
            path = path_of(game)
            if not os.path.isfile(path):
                return NOT_CREATED, None
            if forever.in_use(game):
                return RUNNING, None
            before = dict(config.load_config().get(RECORD) or {})
            if changes is None:
                if before:
                    write_cvars(path, before)
                config.update_config(lambda c: c.pop(RECORD, None))
            elif changes:
                backup = os.path.join(config.BACKUP_DIR, "Config.wtf")
                if not os.path.exists(backup):
                    os.makedirs(config.BACKUP_DIR, exist_ok=True)
                    shutil.copy2(path, backup)
                have = read_cvars(path)
                for name in changes:
                    before.setdefault(name, have.get(name.lower()))
                config.update_config(lambda c: c.__setitem__(RECORD, before))         # first: a failed write loses nothing
                write_cvars(path, changes)
            return "", self._read()

        def done(result):
            problem, values = result
            self.busy = False
            if problem:
                self.message, self.message_error = problem, True
            else:
                self.saved, self.values = dict(values), dict(values)
                self.message = "Tweaks applied."
            if on_done:
                on_done()

        def failed(exc):
            self.busy = False
            self.message, self.message_error = f"Tweaks failed – {exc}", True
            if on_done:
                on_done()
        return self.tasks.submit(f"tweaks:{why}", work, on_done=done, on_error=failed)
