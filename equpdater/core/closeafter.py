"""Close launcher after starting game: when is the game really running? Qt-free.

A launch command that returned says only that a program was started. VanillaFixes.exe, for one, starts WoW.exe and exits
at once; a Wine or Proton runner can take seconds to bring the game up or fail without a trace. So the window is closed
only when the *game itself* is seen running (``gamewatch.game_running``: WoW.exe in this game folder is locked / in the
process list), twice in a row a moment apart so a process that dies on start does not count.

A launcher that quits with an error before the game appears is a failed launch: the window stays open and says why.
A launcher that quits cleanly (VanillaFixes handing over) is waited past. No game by ``timeout`` seconds: the window
stays open and says so. Nothing here ends or touches the game process.
"""

from __future__ import annotations

import time

from . import gamewatch

TIMEOUT_S = 60.0           # a slow disk, a Wine prefix building itself or an antivirus scan can take this long
POLL_S = 0.5
STABLE_S = 2.0             # the game must still be running this long after it was first seen

STARTED, FAILED, NOT_SEEN = "started", "failed", "not_seen"


def wait_for_game(game_dir: str, proc=None, *, running=gamewatch.game_running, sleep=time.sleep,
                  clock=time.monotonic, timeout=TIMEOUT_S, poll=POLL_S, stable=STABLE_S) -> tuple:
    """Wait for the game. Returns (STARTED | FAILED | NOT_SEEN, message). ``proc``: the launch command's process
    (anything with ``poll()``), or None."""
    start = clock()
    seen = None
    while True:
        now = clock()
        if running(game_dir):
            if seen is None:
                seen = now
            elif now - seen >= stable:
                return STARTED, "The game is running."
        else:
            seen = None                                         # it came and went: start counting again
            code = proc.poll() if proc is not None else None
            if code not in (None, 0):
                return FAILED, f"The game launcher stopped with exit code {code} before the game started."
        if now - start >= timeout:
            return NOT_SEEN, f"The game was not running {int(timeout)} seconds after PLAY."
        sleep(poll)
