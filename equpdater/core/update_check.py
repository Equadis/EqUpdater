"""Is there a newer EqUpdater? Asked of this project's own GitHub releases, at most once a day (the answer is cached),
through the shared GitHub rate-limit gate. Nothing is downloaded or installed here: the player is shown a link.

Only a higher VERSION counts. Files replaced under the same version are not an update."""

from __future__ import annotations

import os

from .. import branding, platforms
from ..i18n import N_
from ..version3 import APP_VERSION_V3
from . import mods as M

N_("Update available: v{version}")      # the footer link (Main.qml), listed here so it is translated

RECHECK_MS = 6 * 3600 * 1000        # a launcher left open looks again; the day-long cache decides whether to ask GitHub


def newer_version(current: str = APP_VERSION_V3, fetch=None) -> str:
    """The newer released version ("3.0.1"), or "". Never raises; offline runs ask nobody."""
    if os.environ.get("EQU3_OFFLINE") == "1" or os.environ.get("EQUPDATER_OFFLINE"):
        return ""
    try:
        tag = (fetch or M.fetch_updater_latest_tag)()
    except Exception:                                                    # noqa: BLE001 - an optional convenience
        return ""
    version = (tag or "").strip().lstrip("vV")
    if not version or not all(part.isdigit() for part in version.split(".")):
        return ""

    def key(text):
        base, pre, _tail = text.partition("-")
        parts = [int(p) for p in base.split(".")]
        return parts + [0] * (4 - len(parts)), 0 if pre else 1        # a beta comes before its final release
    return version if key(version) > key(current) else ""


def download_url(windows: bool | None = None) -> str:
    """The newest release's file for this system, under its unchanging name."""
    windows = platforms.WINDOWS if windows is None else windows
    name = "EqUpdater-Windows-Installer.exe" if windows else "EqUpdater-Linux-x86_64.AppImage"
    return f"{branding.PROJECT_URL}/releases/latest/download/{name}"
