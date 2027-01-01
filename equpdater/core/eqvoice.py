"""EqVoice, the voice chat with its own button beside PLAY. Qt-free.

It is installed, updated and removed by the same code as a mod (its entry in ``mods.MODS_REGISTRY``, ``program_mod``), and its record
stays among the mods' in the config, so a copy installed when it was a row on the Mods page keeps working. This is only what the
button knows and does. A click always has something to show for itself: progress, then EqVoice itself, or why not.
"""

from __future__ import annotations

from .. import config, platforms
from ..i18n import tr
from . import mods as M, program_mod

MOD_ID = "EqVoice"


class EqVoice:
    def __init__(self, host):
        self.host = host
        self.on_change = lambda: None
        self.installing = False
        self.installed, self.managed, self.update, self.error, self.missing = False, False, False, "", []

    @property
    def mod(self) -> dict | None:
        """Its registry entry; None where it cannot run (it is a Windows program)."""
        return next((m for m in M.MODS_REGISTRY if m["id"] == MOD_ID), None)

    def _client(self) -> str:
        return self.host._game_path.get().strip()

    def refresh(self):
        """Look again at what is installed for this game folder."""
        mod, client = self.mod, self._client()
        record = config.load_config().get("mods", {}).get(MOD_ID) or {}
        self.installed = bool(mod and client and M.mod_files_on_disk(mod, client) and program_mod.installed(mod, client))
        self.managed = bool(record.get("managed"))
        self.error = record.get("update_error" if self.installed else "error") or ""
        live = next((m for m in self.host._mods_state if m["id"] == MOD_ID), None)
        self.update = self.installed and M.mod_plan(mod, record, live, client).will_update
        self.missing = [m["name"] for m in self.host._mods_needed_by(mod)] if mod and client else []
        self.on_change()

    # -- what a click does ----------------------------------------------------------------------------------------
    def click(self):
        self.refresh()
        if self.installed:
            self.run()
        else:
            self.install()

    def install(self):
        """Install it with what it needs, then start it (``finished``)."""
        host, mod = self.host, self.mod
        if host._btn_mode == "busy":
            host._show_info(mod["name"], tr("Another installation is running. Wait for it to finish."))
            return
        client = self._client()
        if client and M.mod_files_on_disk(mod, client):         # its game file without its program: asks, and keeps a copy
            host._mod_force_replace(MOD_ID)
        else:
            host._mod_install(MOD_ID)
        self.installing = host._btn_mode == "busy"
        self.on_change()

    def finished(self):
        """A batch of mod changes has ended. When it was the one started here: start EqVoice, or say why it is not there."""
        mine, self.installing = self.installing, False
        self.refresh()
        if not mine:
            return
        if self.installed:
            self.host._status_var.set(tr("{name} is installed. It starts and stops with the game.", name=self.mod["name"]))
            self.run()
        else:
            early = program_mod.waiting_for_release(self.mod)
            self.host._show_error(self.mod["name"], tr(self.error) if self.error
                                  else tr("{name} cannot be installed yet: {reason}.", name=self.mod["name"], reason=early) if early
                                  else tr("Not installed. See the session log."))

    def run(self):
        """Start the program. It decides for itself what to show: with no game running it says that it starts with the game."""
        found = program_mod.installed(self.mod, self._client())
        try:
            if not found:
                raise OSError(tr("It is not installed for this game folder."))
            platforms.spawn_detached([found["exe"]], cwd=found["dir"], env=platforms.child_env())
            self.host._log_line(f"Started {found['exe']}\n", "ok")
        except OSError as e:
            self.host._show_error(self.mod["name"], tr("{program} could not be started: {error}", program=self.mod["name"], error=e.strerror or e))

    # -- its menu --------------------------------------------------------------------------------------------------
    def choose(self, action: str):
        if action in ("install", "start"):
            self.click()
        elif action == "update":
            self.host._update_mod(MOD_ID)
        elif action == "manage":
            self.host._adopt_mod(MOD_ID)
        elif action == "uninstall":
            self.host._mod_uninstall(MOD_ID)
        self.refresh()
