"""Who this product is, in one place.

Every name the application answers to lives here so a rebrand is an edit to
one file rather than a hunt through six thousand lines. The previous rename
was exactly that hunt, and it left the product's own name in the user agent,
the window icon, the log heading and the config directory at four different
stages of the change.

**What is deliberately not here**: OctoWoW, octowow.st, the news feed, the
torrent, the `.octobak` shield suffix. Those name the *server and its client*,
not this updater, and renaming them would break the thing this updater
updates. `LEGACY_*` below names the product this one grew out of, and exists
only so its settings can be found and carried forward.
"""

from __future__ import annotations

import os
import sys

#: The product.
APP_NAME = "EqUpdater"
APP_TITLE = "EqUpdater"
#: A release is three numbers (2.1.0). A test build handed out before a
#: release carries a fourth, raised for every such build (2.0.6.1, 2.0.6.2,
#: ...), so a tester can tell builds apart: it shows in the window, the log
#: and the file names, and still sorts after 2.0.6 and before 2.1.0.
APP_VERSION = "2.1.4"

#: Upstream, for the About box and the attribution the licence requires.
#: EqUpdater is a substantially reworked derivative of Octo Updater; see
#: NOTICE.
UPSTREAM_NAME = "Octo Updater"
PROJECT_REPO = "Equadis/EqUpdater"
PROJECT_URL = f"https://github.com/{PROJECT_REPO}"

def user_agent(version: str = APP_VERSION,
               python=sys.version_info) -> str:
    """``EqUpdater/<version> Python-urllib/<major>.<minor>``.

    OctoWoW's DDoS protection (BlazingFast) answers a request whose
    User-Agent is ``EqUpdater/<version>`` alone with its challenge page; with
    the HTTP library named after it, the same requests get their normal
    answers (OctoWoW's admins, October 2026). They asked that EqUpdater stay
    first, so they can tell our traffic apart. ``Python-urllib/<x.y>`` is the
    exact token urllib itself sends, taken from the running interpreter."""
    return f"{APP_NAME}/{version} Python-urllib/{python[0]}.{python[1]}"


#: Every HTTP request EqUpdater makes sends this.
USER_AGENT = user_agent()
WINDOWS_APP_ID = "eqomdx.EqUpdater.2"

#: The products whose settings this one inherits, newest first. Each is a
#: directory name under the platform's application-data root.
LEGACY_APP_DIRS = ("OctoUpdater",)

#: Pre-1.3 Octo Updater kept its config beside the executable under this name.
LEGACY_LOOSE_CONFIG = "octo_updater_config.json"

#: Marker blocks this updater writes into pfUI's saved profile. The old
#: spelling is still recognised when stripping, so a profile written by Octo
#: Updater is cleaned up correctly instead of accumulating both.
PFUI_MARK_PREFIX = "EQUPDATER"
PFUI_LEGACY_MARK_PREFIXES = ("OCTO_UPDATER",)


def data_dir_override() -> str | None:
    """The folder named by ``EQU3_DATA_DIR``, or None. When it is set, **everything** this program reads or writes outside the
    program folder lives under it: 3.0's own files, the 2.x-shaped shared records (``config.json``: the game folder, the launch
    choice, the mod and addon records), locks, caches and the credential keys. An isolated instance can then never touch a real
    player's configuration (it used to write the real ``config.json``'s game folder)."""
    value = os.environ.get("EQU3_DATA_DIR", "").strip()
    return os.path.abspath(value) if value else None


def profile() -> str:
    """A name that keeps credential-manager entries apart: ``EQU3_PROFILE`` if given, else one derived from an
    ``EQU3_DATA_DIR`` override (so an isolated instance never reads or replaces a real session), else "" (a normal install)."""
    named = os.environ.get("EQU3_PROFILE", "").strip()
    if named:
        return named
    override = data_dir_override()
    if override:
        import hashlib
        return "d" + hashlib.sha1(os.path.normcase(override).encode("utf-8")).hexdigest()[:10]
    return ""


def app_data_dir(app_name: str = APP_NAME) -> str:
    """Where this product keeps its settings, per platform.

    Windows: %LOCALAPPDATA%\\EqUpdater. Linux/macOS: the XDG data directory,
    falling back to ~/.local/share. Never beside the executable: that breaks
    the moment the app lives somewhere read-only, which is most places an
    installer puts it.

    With ``EQU3_DATA_DIR`` set the whole tree moves inside that folder: ``<override>/shared`` for this product and
    ``<override>/legacy/<name>`` for a previous one, so nothing real is read or written (see ``data_dir_override``)."""
    override = data_dir_override()
    if override:
        return os.path.join(override, "shared" if app_name == APP_NAME else os.path.join("legacy", app_name))
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = (os.environ.get("XDG_DATA_HOME")
                or os.path.join(os.path.expanduser("~"), ".local", "share"))
    return os.path.join(base, app_name)


def legacy_app_data_dirs() -> list:
    """Every previous product's data directory, in inheritance order."""
    return [app_data_dir(name) for name in LEGACY_APP_DIRS]


def app_dir() -> str:
    """The folder the running application sits in -- the executable's when
    frozen, the package's parent when running from source."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_dir() -> str:
    """Where bundled read-only files (skins, fonts, icon) are: PyInstaller's
    data folder when frozen (``_internal`` beside the executable), else the
    folder the application sits in."""
    return getattr(sys, "_MEIPASS", None) or app_dir()


def icon_candidates() -> list:
    """Where the runtime window icon assets might be, best first.

    ``icon.png`` is the canonical cross-platform source used by Tk's
    ``iconphoto``. ``icon.ico`` is retained for Windows ``iconbitmap`` and
    PyInstaller's executable resource. Bundled copies are preferred over the
    source tree; a frozen executable itself is the final Windows fallback.
    """
    names = ["icon.png", "icon.ico"]
    out = []
    base = getattr(sys, "_MEIPASS", None)
    for name in names:
        if base:
            out.append(os.path.join(base, name))
        out.append(os.path.join(app_dir(), name))
    if getattr(sys, "frozen", False):
        out.append(sys.executable)
    return out


#: The window background: a still image, and the looping animation shown
#: over it when "Animated background" is on.
BACKGROUND_STATIC = "pubbles.png"
BACKGROUND_ANIMATED = "bubbles.gif"

#: The community's Discord: the invite, and the logo on the button for it.
DISCORD_URL = "https://discord.gg/QtdNpKnU72"
DISCORD_ICON = "discord.png"
#: Donations through Ko-fi, the cup in the footer beside Discord. The address is the one the
#: Settings entry it replaces opened.
KOFI_URL = "https://ko-fi.com/equadis"
COFFEE_ICON = "coffee.png"


def _asset_candidates(name: str) -> list:
    """Where a bundled (frozen) or source-tree asset may live."""
    out = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        out.append(os.path.join(base, name))
    out.append(os.path.join(app_dir(), name))
    return out


def background_candidates() -> list:
    """Where the static bubble background may live."""
    return _asset_candidates(BACKGROUND_STATIC)


def discord_icon_candidates() -> list:
    """Where the Discord logo may live."""
    return _asset_candidates(DISCORD_ICON)


def coffee_icon_candidates() -> list:
    """Where the Ko-fi cup may live."""
    return _asset_candidates(COFFEE_ICON)


def animated_background_candidates() -> list:
    """Where the looping bubble animation may live."""
    return _asset_candidates(BACKGROUND_ANIMATED)
