"""Windows Defender exclusion for the game folder, and the Linux game launcher
settings, Qt-free.

Defender: some mods are flagged by antivirus by mistake and stop being
downloaded or installed. 2.x asked once per game folder whether to add the
folder to Defender's exclusions (``Add-MpPreference``, which Windows confirms
with its own UAC prompt) and recorded the answer; so does this, but it now checks the result: the exclusion is
reported as applied only when Defender's own list contains the folder afterwards (``core/defender.py``). The request
goes through ``_defender_apply`` so a test never touches Defender.

Launcher (Linux): how PLAY starts the Windows client. Stored in the shared
``game_launcher`` record, exactly as 2.x wrote it (launch command, Wine prefix,
environment variables, "saved as typed").
"""

from __future__ import annotations

import os
import threading

from .. import platforms
from . import defender
from ..config import load_config, update_config
from ..i18n import tr
from .launch_funcs import env_problem_text

LAUNCHER_KEYS = ("launch_command", "wine_prefix", "env_vars")


class AntivirusOps:
    _av_excluded = False
    _defender_sync = False                           # tests run the exclusion in the caller's thread
    _defender_apply = staticmethod(defender.apply)   # replaced in tests: nothing real is ever excluded by a test

    def _allow_through_antivirus(self):
        """Ask Windows to exclude the game folder (the standard Windows prompt), then SAY WHAT HAPPENED: the folder is
        reported as excluded only when Defender's own list contained it afterwards."""
        client_dir = os.path.normpath(self._game_path.get().strip())
        if not client_dir or client_dir == ".":
            return
        if self._defender_sync:
            self._exclude_folder(client_dir)
        else:
            threading.Thread(target=self._exclude_folder, args=(client_dir,), daemon=True).start()

    def _exclude_folder(self, client_dir: str):
        self._log_line(f"Asking Windows to exclude {client_dir} from Defender...\n", "dim")
        res = self._defender_apply([client_dir])
        detail = "Defender exclusion for %s: ok=%s cancelled=%s unconfirmed=%s present=%s error=%s (%s)" % (
            client_dir, res.get("ok"), res.get("cancelled"), res.get("unconfirmed"), res.get("present"),
            res.get("error") or "-", res.get("detail") or "-")
        if res.get("ok"):
            self._av_excluded = True
            update_config(lambda c: c.__setitem__("defender_offered_for", client_dir))
            self._log_line(f"Defender now excludes {client_dir} (confirmed in Defender's own list).\n", "ok")
            self._log_line(detail + "\n", "dim")
        elif res.get("cancelled"):
            self._log_line("The Windows prompt was declined: nothing was excluded.\n", "err")
        elif res.get("unconfirmed"):
            # The prompt was accepted but nothing proves the result either way: say exactly that, and where to look.
            self._log_line(f"Could not confirm the Defender exclusion for {client_dir}.\n", "err")
            self._log_line(detail + "\n", "dim")
            self._av_error_dialog(tr("Defender exclusion not confirmed"),
                                  tr("Windows did not confirm the exclusion for {folder}. It may or may not have been added.\n\nCheck Windows Security → Virus & threat protection → Manage settings → Exclusions.",
                                     folder=client_dir))
        else:
            self._log_line(f"The folder was NOT excluded: {res.get('error') or 'unknown reason'}\n", "err")
            self._log_line(detail + "\n", "dim")
            self._av_error_dialog(tr("Defender exclusion not applied"),
                                  tr("Windows refused the exclusion for {folder}.\n\nAnother antivirus, Tamper Protection or a policy may control Defender here.",
                                     folder=client_dir))

    def _av_error_dialog(self, title: str, body: str) -> None:
        try:
            self.dialogs.error(title, body)
        except Exception:                                                     # noqa: BLE001
            pass

    def _prompt_av_exclusion(self, title: str | None = None):
        """Ask once for this folder; the answer, yes or no, is recorded."""
        client = os.path.normpath(self._game_path.get().strip())
        update_config(lambda c: c.__setitem__("defender_offered_for", client))
        yes = self._ask_yes_no(
            title or tr("Game folder changed"),
            tr("It is highly recommended to add the game folder to your "
               "antivirus exclusions. Antivirus software may incorrectly "
               "detect some mods as threats and prevent them from being "
               "downloaded or installed properly.\n\n"
               "Do you want to add the game folder to Defender exclusions?"))
        if yes:
            self._allow_through_antivirus()

    def _offer_av_exclusion(self):
        """Offer the exclusion once per game folder (not on Linux, not for a
        folder already asked about or excluded)."""
        if not platforms.WINDOWS or os.environ.get("EQUPDATER_NO_DEFENDER_PROMPT"):
            return
        client = self._game_path.get().strip()
        if not client or self._av_excluded or not os.path.isdir(client):
            return
        if load_config().get("defender_offered_for") == os.path.normpath(client):
            return
        self._prompt_av_exclusion(tr("Add the game folder to Defender exclusions?"))


class LauncherSettings:
    """The Linux "Game launcher" fields, over the shared record."""

    @staticmethod
    def available() -> bool:
        return not platforms.WINDOWS

    @staticmethod
    def values() -> dict:
        saved = load_config().get("game_launcher") or {}
        return {k: saved.get(k, "") for k in LAUNCHER_KEYS}

    @staticmethod
    def set(key: str, value: str):
        if key not in LAUNCHER_KEYS:
            raise KeyError(key)
        value = value if key == "env_vars" else (value or "").strip()

        def merge(c):
            c.setdefault("game_launcher", {})[key] = value
        update_config(merge)

    @staticmethod
    def runner_text() -> str:
        launcher = load_config().get("game_launcher") or {}
        if (launcher.get("launch_command") or "").strip():
            return tr("Using your launch command.")
        name, path = platforms.detect_runner()
        return (tr("Automatic: {runner}", runner=f"{name} ({path})") if name else
                tr("Automatic: nothing found. Install Wine, or set a launch command."))

    @staticmethod
    def env_problems(text: str) -> str:
        _vars, problems = platforms.parse_env_lines(text)
        return env_problem_text(problems) if problems else ""
