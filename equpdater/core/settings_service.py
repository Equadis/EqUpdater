"""The Settings page's logic, Qt-free.

Everything here is a 2.x setting with its 2.x key and meaning, written through
the shared config (``update_config``), except the 3.0-only ones (skin,
animation, font override) which live in 3.0's own settings file.

Changing the game folder runs the lifted ``_game_folder_changed`` (it clears
the records tied to the old folder, unless the old path was a Windows/Wine
path being moved across). "Install missing ..." after switching an auto-install
option on is deferred until Settings closes, as in 2.x.
"""

from __future__ import annotations

import os
import threading

from .. import branding, gamepaths, i18n, platforms
from ..config import load_config, update_config
from ..i18n import tr
from . import clients, logsink, shared_prefs
from .av_ops import LauncherSettings
from .ops_host import OpsHost

#: font override -> (family, size scale). "" means: the skin's own fonts.
FONT_OVERRIDES = {          # the order of the Font list in Settings
    "": ("", 1.0),
    "arial": ("Arial", 1.0),
    "arialrounded": ("Arial Rounded MT Bold", 1.0),   # the system's own (Windows, Office): offered only where it is
    "friz": ("Friz Quadrata", 1.0),                # downloaded on request (core/fontstore.py)
    "objectsans": ("Object Sans", 1.0),            # downloaded on request
    "opendyslexic": ("OpenDyslexic", 0.92),        # bundled; 2.x's footprint compromise
}


OWN_FONT = "own:"


def apply_font_override(theme: dict, choice: str) -> dict:
    """The theme with every font replaced by the chosen family (copy; the
    skin's own theme is untouched). Sizes are scaled for faces that run large."""
    if choice.startswith(OWN_FONT):                # a font the player put in the fonts folder
        family, scale = choice[len(OWN_FONT):], 1.0
    else:
        family, scale = FONT_OVERRIDES.get(choice, FONT_OVERRIDES[""])
    if not family:
        return theme
    import copy
    out = copy.deepcopy(theme)

    def patch(f):
        if isinstance(f, dict) and f:
            f["family"] = family
            f["size"] = max(6, round(f.get("size", 13) * scale))
    for f in out.get("fonts", {}).values():
        patch(f)
    for comp in out.get("components", {}).values():
        patch(comp.get("font"))
    return out


class GeneralService:
    TOGGLES = {            # name -> (config key, default)
        "clearWdb": ("clear_wdb_on_launch", False),
    }
    QUICK_KINDS = ("mods", "addons")

    def __init__(self, host: OpsHost, settings, tasks):
        self.host, self.settings, self.tasks = host, settings, tasks
        self.quick = {k: {"busy": False, "text": ""} for k in self.QUICK_KINDS}     # QUICK INSTALL: progress and last summary
        self.on_quick_changed = None                                                  # the view's refresh hook
        self.quick_poll_s = 0.5

    # -- toggles -----------------------------------------------------------
    def get(self, name: str) -> bool:
        key, default = self.TOGGLES[name]
        return bool(load_config().get(key, default))

    def set(self, name: str, value: bool) -> None:
        key, _d = self.TOGGLES[name]
        value = bool(value)

        self.host._cfg = update_config(lambda c: c.__setitem__(key, value))

    # -- after the game has started ------------------------------------------
    def after_launch(self) -> str:
        """keep | minimize | close (core/launch_behaviour.py): one choice, migrated from the two old switches."""
        return shared_prefs.after_launch(self.settings)

    def set_after_launch(self, value: str) -> None:
        shared_prefs.set_after_launch(self.settings, value)
        self.host._cfg = load_config()

    # -- QUICK INSTALL: one-off actions, never a standing setting ---------------
    def quick_state(self, kind: str) -> dict:
        return dict(self.quick[kind])

    def _quick_set(self, kind: str, busy: bool, text: str) -> None:
        self.quick[kind] = {"busy": busy, "text": text}
        if self.on_quick_changed:
            self.on_quick_changed()

    def quick_install(self, kind: str) -> str:
        """Install the missing essential mods ("mods") or recommended addons ("addons") once, when asked. Items already
        installed, a custom copy of a mod, and anything the player removed on purpose are left alone. Returns '' when it
        started (or had nothing to do: the summary says so), else why it did not."""
        if kind not in self.QUICK_KINDS:
            return "Unknown action."
        if any(v["busy"] for v in self.quick.values()) or self.host._running or self.host._addons_busy:
            return tr("Another installation is running. Wait for it to finish.")
        out = self.game_dir()
        if not out or not os.path.exists(gamepaths.game_path(out, "WoW.exe")):
            msg = tr("Choose the game folder first.")
            self._quick_set(kind, False, msg)
            return msg
        host = self.host
        if kind == "mods":
            question = (tr("Install essential mods"),
                        tr("Installs the essential mods that are missing, once. Mods you removed yourself are left out."))
        else:
            question = (tr("Install recommended addons"),
                        tr("Installs the recommended addons that are missing, once. Addons you removed yourself are left out."))
        if not host.dialogs.ask_ok_cancel(*question):
            return ""
        if kind == "mods":
            todo, removed = host._essential_mods_to_install(out)
            what, start = tr("essential mods"), host._install_missing_essential_mods
            left = lambda: host._essential_mods_to_install(out)[0]                  # noqa: E731
        else:
            recs, removed = host._recommended_addons_to_install(out)
            todo = [r["folder"] for r in recs]
            what, start = tr("recommended addons"), host._install_missing_recommended_addons
            left = lambda: [r["folder"] for r in host._recommended_addons_to_install(out)[0]]  # noqa: E731
        skipped = tr(" {n} you removed are left out.", n=len(removed)) if removed else ""
        if not todo:
            self._quick_set(kind, False, tr("Everything is already installed.") + skipped)
            return ""
        self._quick_set(kind, True, tr("Installing {n} {what}…", n=len(todo), what=what))
        if not start():
            self._quick_set(kind, False, tr("Nothing was installed."))
            return ""

        def watch():
            import time
            time.sleep(self.quick_poll_s)
            deadline = time.time() + 1800
            while time.time() < deadline and (host._running or host._addons_busy):
                time.sleep(self.quick_poll_s)
            failed = [x for x in left() if x in todo]
            done = len(todo) - len(failed)
            if not failed:
                text = tr("Installed {n} {what}.", n=done, what=what)
            else:
                text = tr("Installed {done} of {n} {what}; {failed} failed (see the session log).",
                          done=done, n=len(todo), what=what, failed=len(failed))
            self._quick_set(kind, False, text + skipped)
        threading.Thread(target=watch, name="quick-install", daemon=True).start()
        return ""
    # -- game folder -------------------------------------------------------
    def game_dir(self) -> str:
        return (self.settings.get("game_dir") or "").strip()

    @staticmethod
    def clean_game_path(text: str) -> str:
        """What a person typed, pasted or picked -> a plain folder path ('' when there is nothing usable).

        Accepts surrounding spaces and quotes (Explorer's "Copy as path"), ``file://`` URLs from the folder dialog or a
        browser (percent-escapes decoded, ``file:///C:/x`` -> ``C:\\x``, ``file:///home/x`` -> ``/home/x``, ``file://server/share``
        -> ``\\\\server\\share``), UNC paths, ``~`` and, under Wine/Linux, a ``Z:\\home\\x`` path (Z: is the root there)."""
        import re
        from urllib.parse import unquote
        p = (text or "").strip().strip('"').strip("'").strip()
        if not p:
            return ""
        if p[:5].lower() == "file:":
            rest = unquote(p[5:])
            if rest.startswith("///"):
                rest = rest[3:]
                if not re.match(r"[A-Za-z]:", rest):
                    rest = "/" + rest.lstrip("/")                  # file:///home/x -> /home/x
            elif rest.startswith("//"):
                rest = "\\\\" + rest[2:].replace("/", "\\")           # file://server/share -> \\server\share
            p = rest
        elif p.startswith("~"):
            p = os.path.expanduser(p)
        if not platforms.WINDOWS:
            m = re.match(r"^([A-Za-z]):[\\/](.*)$", p)
            if m and m.group(1).lower() == "z":
                p = "/" + m.group(2).replace("\\", "/")             # Wine's Z: is the Linux root
            elif m:
                return p                                           # another Wine drive: left as typed, rejected below
        return os.path.normpath(p) if p else ""

    def change_game_dir(self, path: str) -> str:
        """Switch to ``path`` (typed, pasted or picked). Returns '' or the reason it was refused; nothing about the old
        folder is touched unless the new one is valid and really different."""
        path = self.clean_game_path(path)
        if not path or path == ".":
            return "Choose a folder."
        if os.path.isfile(path):
            return "That is a file, not a folder."
        if not os.path.isdir(path):
            return "That folder does not exist."
        client = clients.active()
        game = client.ops.game_folder(path)
        if not game:
            return tr("That folder does not hold {game}.", game=client.label)
        theirs = clients.owner_of(game)
        if theirs:
            return tr("That folder belongs to the {game} game. Each game needs a folder of its own.", game=theirs.label)
        path = game
        if os.path.normcase(path) == os.path.normcase(os.path.normpath(self.game_dir() or "?")):
            return ""                                     # the same folder: no reset of its records
        self.host._game_folder_changed(path)          # lifted: wipes folder-scoped state
        self.settings.set("game_dir", path)
        self.host.events("game_dir_changed")
        self.host._offer_av_exclusion()               # once per folder, Windows only
        return ""

    launcher = LauncherSettings

    def exclude_from_defender(self) -> str:
        """Settings button: ask Windows to exclude the game folder. "" or why not."""
        if not platforms.WINDOWS:
            return tr("Windows Defender is not used on this system.")
        if not os.path.isdir(self.game_dir()):
            return tr("Choose the game folder first.")
        self.host._allow_through_antivirus()
        return ""

    def open_game_dir(self) -> bool:
        d = self.game_dir()
        if not d or not os.path.isdir(d):
            return False
        try:
            platforms.open_folder(d)
        except OSError:
            return False
        return True

    # -- the monitor whose resolutions the game lists (several monitors) --------------
    def monitor_choices(self) -> list:
        """Main display (automatic), each connected monitor, and Off. Empty when there is one monitor: nothing to choose."""
        from . import display_compat as dc
        opts = dc.options()
        return opts + [{"id": "off", "label": "Off (do not manage)"}] if len(opts) > 2 else []

    def monitor_current(self) -> str:
        if not self.settings.get("display_compat", True):
            return "off"
        return self.settings.get("game_monitor") or ""

    def set_monitor(self, choice: str):
        if choice == "off":
            self.settings.set("display_compat", False)
            return
        self.settings.set("display_compat", True)
        self.settings.set("game_monitor", choice or "")
        self.settings.set("game_monitor_adopted", True)               # a choice made here is never second-guessed

    # -- fonts / language -----------------------------------------------------
    def font_override(self) -> str:
        return self.settings.get("font_override") or ""

    def set_font_override(self, choice: str):
        if choice in FONT_OVERRIDES or choice.startswith(OWN_FONT):
            self.settings.set("font_override", choice)

    @staticmethod
    def data_dir() -> str:
        from . import settings as core_settings
        return os.environ.get("EQU3_DATA_DIR") or core_settings.data_dir()

    def font_choices(self) -> list:
        """Every font choice. ``download`` marks the ones EqUpdater does not ship (fontstore.DOWNLOADS);
        ``installed`` is true for those once their files are in the fonts folder (the bridge also counts a
        font the system already has)."""
        from ..i18n import SYSTEM_FONT_LANGUAGES
        from . import fontstore
        locked = i18n.language() in SYSTEM_FONT_LANGUAGES
        out = []
        for k, v in FONT_OVERRIDES.items():
            dl = k in fontstore.DOWNLOADS
            out.append({"id": k, "family": v[0], "locked": locked and bool(k), "download": dl,
                        "installed": (not dl) or fontstore.is_installed(self.data_dir(), k)})
        return out

    def download_font(self, font_id: str, opener=None) -> list:
        """Fetch a downloadable font into the fonts folder (blocking: run it on a task). Returns the files."""
        from . import fontstore
        return fontstore.download(self.data_dir(), font_id, opener)

    def language_choices(self) -> list:
        from .tweaks import LOCALES
        current = shared_prefs.locale(self.settings)
        return [{"code": c, "label": label, "current": c == current}
                for c, (_i, label) in LOCALES.items()]

    def needs_language_prompt(self) -> bool:
        """A first run (nothing imported from 2.x, never asked) or 2.x's
        support flag ``ask_language``; asked once."""
        if os.environ.get("EQUPDATER_NO_LANGUAGE_PROMPT"):
            return False
        if load_config().get("ask_language"):
            return True
        return not (self.settings.get("language_asked") or self.settings.get("imported_from_2x"))

    def choose_language(self, code: str) -> bool:
        """The first-run choice is the Language tweak (EqUpdater's text now, the
        game's at the next patch). Returns True when EqUpdater restarts to show it."""
        from .tweaks import LOCALES
        self.settings.set("language_asked", True)
        update_config(lambda c: c.pop("ask_language", None))
        if code not in LOCALES:
            return False
        self._store_language(code)
        if i18n.ui_language(code) != i18n.language():
            self.host._restart()
            return True
        return False

    def _store_language(self, code: str) -> None:
        if not shared_prefs.owns_records():
            self.settings.set(shared_prefs.LOCALE, code)
            return
        from .tweaks import DEFAULT_LOCALE, load_tweaks_config, save_tweaks_config
        shared_prefs.settled(self.settings, shared_prefs.LOCALE)
        tweaks = load_tweaks_config()
        if tweaks.get("locale", DEFAULT_LOCALE) != code:
            tweaks["locale"] = code
            save_tweaks_config(tweaks)

    def language_label(self) -> str:
        from .tweaks import LOCALES
        return LOCALES.get(i18n.language(), (0, i18n.language()))[1]

    # -- log ---------------------------------------------------------------
    def session_log(self) -> str:
        return "\n".join(f"{t}  {m}" for t, m, _tag in list(logsink.recent)[-400:])
