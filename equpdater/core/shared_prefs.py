"""Two launcher preferences that live among the 1.12 client's records: EqUpdater's language and what happens after PLAY.

2.x keeps both in the 1.12 ``config.json`` (the language is that client's Language tweak), and 1.12 goes on doing exactly
that. They are the player's, though, not the client's, so the other client shows and uses the same choice. It never writes
the 1.12 file: a choice made there is kept in the shared settings file, on top of the 1.12 one, until the same thing is
chosen in 1.12 again. Qt-free.
"""

from __future__ import annotations

from ..config import load_config, update_config
from . import clients, launch_behaviour

LOCALE, AFTER_LAUNCH = "ui_locale", "after_game_start"        # keys of the shared settings file; "" = as 1.12 has it


def owns_records() -> bool:
    """Is the client in use the one whose records hold these two?"""
    return clients.active() is clients.CLASSIC


def _records(own: dict | None) -> dict:
    if owns_records():
        return load_config() if own is None else own
    return load_config(clients.config_file(clients.CLASSIC))


def _chosen(settings, key: str) -> str:
    return (settings.get(key) if settings is not None else "") or ""


def locale(settings, own: dict | None = None) -> str:
    """The language EqUpdater is shown in, as a game locale ("enUS"). ``own``: the active client's config, if already read."""
    from .tweaks import DEFAULT_LOCALE, LOCALES
    chosen = _chosen(settings, LOCALE)
    return chosen if chosen in LOCALES else (_records(own).get("tweaks") or {}).get("locale", DEFAULT_LOCALE)


def after_launch(settings, own: dict | None = None) -> str:
    chosen = _chosen(settings, AFTER_LAUNCH)
    return chosen if chosen in launch_behaviour.CHOICES else launch_behaviour.current(_records(own))


def set_after_launch(settings, value: str) -> None:
    if owns_records():
        update_config(lambda c: launch_behaviour.store(c, value))
        settled(settings, AFTER_LAUNCH)
    elif value in launch_behaviour.CHOICES:
        settings.set(AFTER_LAUNCH, value)


def settled(settings, key: str) -> None:
    """The 1.12 records hold the choice again: nothing lies on top of them any more."""
    if _chosen(settings, key):
        settings.set(key, "")
