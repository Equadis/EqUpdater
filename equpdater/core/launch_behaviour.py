"""What the launcher does once the game has started: stay open, minimise or close. One choice, never two. Qt-free.

2.x and the first 3.0 beta had two independent switches, ``close_on_launch`` ("minimise") and ``close_after_play`` ("close"),
and PLAY could act on both. Now one value is stored, ``after_game_start``: ``keep`` | ``minimize`` | ``close``.

* Old settings are read through ``current``: an ``after_game_start`` that is not set yet comes from the two old switches,
  and if both were on, **close** wins.
* ``store`` writes the new value and mirrors it into the two old keys, so 2.x (which reads only those) agrees with 3.0.
* Neither action happens until the game itself has been seen running (``core/closeafter.py``): a failed launch, a
  launcher that exited with an error or a game that never appeared leaves the window open and says so.
"""

from __future__ import annotations

KEEP, MINIMIZE, CLOSE = "keep", "minimize", "close"
CHOICES = (KEEP, MINIMIZE, CLOSE)


def current(cfg: dict) -> str:
    """The behaviour for a config (new key first, then the two old switches; both on means close)."""
    v = cfg.get("after_game_start")
    if v in CHOICES:
        return v
    if cfg.get("close_after_play"):
        return CLOSE
    if cfg.get("close_on_launch"):
        return MINIMIZE
    return KEEP


def store(cfg: dict, value: str) -> None:
    """Write ``value`` into the config dict (new key and the two mirrored old ones)."""
    value = value if value in CHOICES else KEEP
    cfg["after_game_start"] = value
    cfg["close_on_launch"] = value == MINIMIZE
    cfg["close_after_play"] = value == CLOSE
