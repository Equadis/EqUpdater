"""The short blip for a new message. Standard library only: the sound is made here, so no file ships with the app."""

from __future__ import annotations

import io
import math
import os
import shutil
import struct
import subprocess
import sys
import wave

from .. import platforms

RATE = 22050
FILE = "ping-soft.wav"          # a new name whenever the sound changes: an older file is never reused


def wav_bytes() -> bytes:
    """Two quiet, soft rising notes, about 0.19 s."""
    frames = bytearray()
    for hz, seconds in ((587.0, 0.07), (784.0, 0.12)):
        n = int(RATE * seconds)
        for i in range(n):
            fade = min(1.0, i / (RATE * 0.005), (n - i) / (RATE * 0.04))        # no click at either end
            frames += struct.pack("<h", int(6500 * fade * math.sin(2 * math.pi * hz * i / RATE)))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))
    return out.getvalue()


def ping(data_dir: str) -> bool:
    """Play it without waiting. Never raises; offline test runs stay silent."""
    if os.environ.get("EQUPDATER_OFFLINE") or os.environ.get("EQU3_OFFLINE") == "1":
        return False
    try:
        path = os.path.join(data_dir, FILE)
        if not os.path.isfile(path):
            os.makedirs(data_dir, exist_ok=True)
            with open(path, "wb") as f:
                f.write(wav_bytes())
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return True
        for player in ("pw-play", "paplay", "aplay"):
            exe = shutil.which(player)
            if exe:
                subprocess.Popen([exe, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=platforms.child_env())
                return True
    except Exception:                                                    # noqa: BLE001 - a sound is never an error
        pass
    return False
