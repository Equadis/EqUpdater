"""EqVoice, the voice chat with its own button beside PLAY. Qt-free.

It is installed, updated and removed by the same code as a mod (its entry in ``mods.MODS_REGISTRY``, ``program_mod``), and its record
stays among the mods' in the config, so a copy installed when it was a row on the Mods page keeps working. This is only what the
button knows and does. A click always has something to show for itself: progress, then EqVoice itself, or why not.
"""

from __future__ import annotations

import os
import threading

from .. import config, platforms
from ..i18n import N_, tr
from . import gamewatch, mods as M, program_mod

MOD_ID = "EqVoice"
FOREVER_MUTEX = "Local\\EqVoice-forever"     # held by the copy that serves the Forever game (eqvoice_client/launcher.py)


def _forever_game(client: str) -> int:
    """The process id of the Forever game of this folder, or 0."""
    for folder in (client, os.path.join(client, "_forever_")):
        pid = gamewatch.windows_pid_in(folder, "Wow.exe")
        if pid:
            return pid
    return 0


def _running_for_forever() -> bool:
    import ctypes
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenMutexW.restype = ctypes.c_void_p
    k32.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.OpenMutexW(0x00100000, 0, os.environ.get("EQVOICE_MUTEX") or FOREVER_MUTEX)      # SYNCHRONIZE
    if handle:
        k32.CloseHandle(handle)
    return bool(handle)


STARTS_WITH_GAME = N_("It starts with the game while EqUpdater is open.")


class EqVoice:
    def __init__(self, host, forever: bool = False):
        """``forever``: the Forever client, which has no mods and loads no DLL: its setup is run from here, and it is
        this launcher that starts EqVoice after the game (``watch``). For 1.12 the game starts it itself."""
        self.forever = forever
        self.host = host
        self.on_change = lambda: None
        self.installing = False
        self.installed, self.managed, self.update, self.error, self.missing = False, False, False, "", []
        self.latest = ""                                        # Forever only: the newest release, once ``check`` has asked
        self._served = 0                                        # Forever only: the game process already seen to

    @property
    def mod(self) -> dict | None:
        """Its registry entry; None where it cannot run (it is a Windows program)."""
        mod = next((m for m in M.MODS_REGISTRY if m["id"] == MOD_ID), None)
        if mod and self.forever:
            own = mod["forever"]
            return {**mod, "installed_files": own["installed_files"], "needs": [], "register_dll": None,
                    "source": {**mod["source"], "min_version": own["min_version"]}}
        return mod

    def _client(self) -> str:
        return self.host._game_path.get().strip()

    def refresh(self):
        """Look again at what is installed for this game folder."""
        mod, client = self.mod, self._client()
        if self.forever:
            self.installed = bool(mod and client and M.mod_files_on_disk(mod, client) and program_mod.installed(mod, client))
            found = program_mod.installed(mod, client) if self.installed else None
            self.update = bool(found and found["version"] and self.latest
                               and program_mod.version_key(self.latest) > program_mod.version_key(found["version"]))
            self.managed, self.missing = self.installed, []
            self.on_change()
            return
        record = config.load_config().get("mods", {}).get(MOD_ID) or {}
        self.installed = bool(mod and client and M.mod_files_on_disk(mod, client) and program_mod.installed(mod, client))
        self.managed = bool(record.get("managed"))
        self.error = record.get("update_error" if self.installed else "error") or ""
        live = next((m for m in self.host._mods_state if m["id"] == MOD_ID), None)
        self.update = self.installed and M.mod_plan(mod, record, live, client).will_update
        self.missing = [m["name"] for m in self.host._mods_needed_by(mod)] if mod and client else []
        self.on_change()

    def check(self, force: bool = False):
        """Forever has no Mods page that looks for new releases, so ask here. For 1.12 the mods' own check does it."""
        if not self.forever:
            return
        self.refresh()
        if not self.installed:
            return
        mod = self.mod

        def work():
            try:
                latest = M.fetch_mod_latest_version_cached(mod, force=force, max_age=M._MOD_VERSION_STARTUP_MAX_AGE)
            except Exception as e:                              # noqa: BLE001 - offline or rate-limited: no arrow
                self.host.after(0, lambda why=str(e): self.host._log_line(f"EqVoice update check failed: {why}\n", "info"))
                return

            def done():
                self.latest = latest or ""
                self.refresh()
            self.host.after(0, done)
        threading.Thread(target=work, name="eqvoice-check", daemon=True).start()

    # -- what a click does ----------------------------------------------------------------------------------------
    def click(self):
        self.refresh()
        if not self.installed:
            self.install()

    def install(self):
        """Install it with what it needs, then start it (``finished``)."""
        host, mod = self.host, self.mod
        if host._btn_mode == "busy":
            host._show_info(mod["name"], tr("Another installation is running. Wait for it to finish."))
            return
        client = self._client()
        if self.forever:
            self._install_forever(mod, client)
            return
        if client and M.mod_files_on_disk(mod, client):         # its game file without its program: asks, and keeps a copy
            host._mod_force_replace(MOD_ID)
        else:
            host._mod_install(MOD_ID)
        self.installing = host._btn_mode == "busy"
        self.on_change()

    def finished(self):
        """A batch of mod changes has ended. When it was the one started here: say it is there, or why not."""
        mine, self.installing = self.installing, False
        self.refresh()
        if not mine:
            return
        if self.installed:
            self.host._status_var.set(tr("{name} is installed. It starts and stops with the game.", name=self.mod["name"]))
        else:
            early = program_mod.waiting_for_release(self.mod)
            self.host._show_error(self.mod["name"], tr(self.error) if self.error
                                  else tr("{name} cannot be installed yet: {reason}.", name=self.mod["name"], reason=early) if early
                                  else tr("Not installed. See the session log."))

    def _install_forever(self, mod: dict, client: str):
        if self.installing:
            return
        self.installing, self.error = True, ""
        self.on_change()

        def work():
            try:
                program_mod.install(mod, client)
                why = ""
            except Exception as e:                              # noqa: BLE001 - whatever stopped it is shown
                why = str(e) or type(e).__name__
            self.host.after(0, lambda: done(why))

        def done(why):
            self.installing, self.error = False, why
            self.refresh()
            if why:
                self.host._show_error(mod["name"], tr(why))
            elif self.installed:
                self.host._status_var.set(tr("{name} is installed. It starts and stops with the game.", name=mod["name"]))
                self._served = 0                                # a game already open gets it at the next look
        threading.Thread(target=work, name="eqvoice-install", daemon=True).start()

    def watch(self):
        """Forever, looked at every few seconds: a game that has appeared gets EqVoice, however it was started. Each game
        once, so one the player closed from its tray icon stays closed. It ends with its game by itself."""
        pid = _forever_game(self._client()) if self.forever and self._client() else 0
        if pid == self._served:
            return
        self._served = pid
        if not pid:
            return
        self.refresh()
        if self.installed and not _running_for_forever():
            self.run(pid)

    def run(self, pid: int):
        """Start the program for the Forever game ``pid``."""
        found = program_mod.installed(self.mod, self._client())
        try:
            if not found:
                raise OSError(tr("It is not installed for this game folder."))
            platforms.spawn_detached([found["exe"], "--game-pid", str(pid)], cwd=found["dir"], env=platforms.child_env())
            self.host._log_line(f"Started {found['exe']}\n", "ok")
        except OSError as e:
            self.host._show_error(self.mod["name"], tr("{program} could not be started: {error}", program=self.mod["name"], error=e.strerror or e))

    # -- its menu --------------------------------------------------------------------------------------------------
    def choose(self, action: str):
        if action == "install":
            self.click()
        elif action == "update" and self.forever:
            self._install_forever(self.mod, self._client())
        elif action == "uninstall" and self.forever:
            try:
                program_mod.uninstall(self.mod, self._client())
            except (OSError, RuntimeError) as e:
                self.host._show_error(self.mod["name"], str(e))
        elif action == "update":
            self.host._update_mod(MOD_ID)
        elif action == "manage":
            self.host._adopt_mod(MOD_ID)
        elif action == "uninstall":
            self.host._mod_uninstall(MOD_ID)
        self.refresh()
