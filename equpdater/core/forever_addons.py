"""The addons EqUpdater offers for WoW: Forever. A list, and nothing else: ``core/addon_releases.py`` installs them.

Each one publishes ready-made packages as GitHub releases, and its latest package names this client (``## Interface: 16001``).
``python tools/qa/forever_addons.py`` checks every entry against its real release: run it after changing the list.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from ..i18n import N_

#: The ``## Interface`` numbers of this client. A package whose main addon names none of them is not installed.
INTERFACE = re.compile(r"\b16\d{3}\b")


class ReleaseAddon(NamedTuple):
    folder: str         # the addon folder that stands for the whole package: its row and its record have this name
    title: str
    repo: str           # owner/name on GitHub
    asset: str          # the package in a release, as a file name pattern
    about: str = ""

    @property
    def url(self) -> str:
        return "https://github.com/" + self.repo


ADDONS = (
    ReleaseAddon("Questie", "Questie", "Questie/Questie", "Questie-v*.zip",
                 N_("Shows quests, objectives and turn-ins on the map.")),
    ReleaseAddon("RXPGuides", "RestedXP Guides", "RestedXP/RXPGuides", "RXPGuides-*.zip",
                 N_("Step by step levelling guides with an arrow to the next goal.")),
    ReleaseAddon("DBM-Core", "Deadly Boss Mods", "DeadlyBossMods/DeadlyBossMods", "DBM-Core-*.zip",
                 N_("Timers and warnings for boss fights. Dungeons and raids are separate packages.")),
    ReleaseAddon("DBM-Party-Vanilla", "Deadly Boss Mods: Dungeons", "DeadlyBossMods/DBM-Dungeons", "DBM-Dungeons-*.zip",
                 N_("Dungeon bosses for Deadly Boss Mods, which it needs.")),
    ReleaseAddon("DBM-Raids-Vanilla", "Deadly Boss Mods: Raids", "DeadlyBossMods/DBM-Vanilla", "DBM-Vanilla_Forever-*.zip",
                 N_("Raid and world bosses for Deadly Boss Mods, which it needs.")),
    ReleaseAddon("BigWigs", "BigWigs", "BigWigsMods/BigWigs", "BigWigs-v*.zip",
                 N_("Timers and warnings for raid bosses.")),
    ReleaseAddon("LittleWigs", "LittleWigs", "BigWigsMods/LittleWigs", "LittleWigs-v*.zip",
                 N_("Dungeon bosses for BigWigs, which it needs.")),
    ReleaseAddon("Plater", "Plater Nameplates", "Tercioo/Plater-Nameplates", "Plater-v*.zip",
                 N_("Nameplates with cast bars, threat colours and many settings.")),
    ReleaseAddon("ThreatClassic2", "ThreatClassic2", "dfherr/ThreatClassic2", "ThreatClassic2-*-forever.zip",
                 N_("Shows how much threat everyone in the group has.")),
    ReleaseAddon("Grid2", "Grid2", "michaelnpsp/Grid2", "Grid2-*-forever.zip",
                 N_("Compact party and raid frames.")),
    ReleaseAddon("TellMeWhen", "TellMeWhen", "ascott18/TellMeWhen", "TellMeWhen-*.zip",
                 N_("Icons and bars for cooldowns, buffs and procs that you set up yourself.")),
    ReleaseAddon("Quartz", "Quartz", "Nevcairiel/Quartz", "Quartz-*.zip",
                 N_("Cast bars that show latency, swing timers and more.")),
    ReleaseAddon("Bartender4", "Bartender4", "Nevcairiel/Bartender4", "Bartender4-*.zip",
                 N_("Action bars you can move, resize and hide.")),
    ReleaseAddon("Dominos", "Dominos", "tullamods/Dominos", "Dominos-*.zip",
                 N_("Action bars you can move, resize and hide. An alternative to Bartender4.")),
    ReleaseAddon("Masque", "Masque", "SFX-WoW/Masque", "Masque-*.zip",
                 N_("Changes the look of action buttons.")),
    ReleaseAddon("BetterBags", "BetterBags", "Cidan/BetterBags", "BetterBags-v*.zip",
                 N_("One bag window that sorts items into categories.")),
    ReleaseAddon("TipTac", "TipTac", "frozn/TipTac", "TipTac-*-Forever.zip",
                 N_("Tooltips with more details, and where you want them.")),
    ReleaseAddon("Prat-3.0", "Prat 3.0", "Legacy-of-Sylvanaar/prat-3-0", "Prat-3.0-*.zip",
                 N_("Chat with timestamps, player colours, copying and history.")),
    ReleaseAddon("Mapster", "Mapster", "Nevcairiel/Mapster", "Mapster-*.zip",
                 N_("A world map you can move and scale, with coordinates.")),
    ReleaseAddon("SexyMap", "SexyMap", "funkydude/SexyMap", "SexyMap-v*.zip",
                 N_("Changes the look and the buttons of the minimap.")),
    ReleaseAddon("GatherMate2", "GatherMate2", "Nevcairiel/GatherMate2", "GatherMate2-*.zip",
                 N_("Remembers where you found ore, herbs, fish and treasure.")),
    ReleaseAddon("HandyNotes", "HandyNotes", "Nevcairiel/HandyNotes", "HandyNotes-*.zip",
                 N_("Your own notes on the world map.")),
)
