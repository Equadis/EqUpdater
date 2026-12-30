# Loading screens: coverage

Written by `python tools/loadscreen_coverage.py <game folder>` from the game's own `Map.dbc` and
`LoadingScreens.dbc`. Do not edit by hand. 1.12 client only.

No picture is replaced yet: this is the mapping the replacement will use. A screen with no picture keeps the
game's original.

- Approved picture: 22 maps
- Picture proposed, not approved: 11 maps
- No suitable picture: 19 maps
- Left as it is: 5 maps
- Screens in the game that no map uses: 10

## Approved picture

| Map | Location | Screen | Picture |
|---|---|---|---|
| 26 | Blood Ring | bladesedgearena | Blood of Gladiators.jpg |
| 28 | Lordaeron Arena | lordaeronarena | Battle of Lordaeron WC3 key art.jpg |
| 30 | Alterac Valley | pvpbattleground | Fractured in Alterac Valley key art.jpg |
| 33 | Shadowfang Keep | shadowfangkeep | Shadowfang Keep TCG.jpg |
| 34 | Stormwind Stockade | stormwindstockade | Hogger by Marta Nael.jpg |
| 90 | Gnomeregan | gnomeregan | Present Gnomeregan HS.jpg |
| 129 | Razorfen Downs | razorfendowns | Razorfen Downs concept 2.jpg |
| 169 | Emerald Dream | emeralddream | Ysera and the Emerald Dream by Leslie Casilli.jpg |
| 230 | Blackrock Depths | blackrockdepths | Blackwing Lair Classic key art.jpg |
| 249 | Onyxia's Lair | raid | WoW Classic Onyxia.jpg |
| 289 | Scholomance | scholomance | Potion of Illusion HS.jpg |
| 309 | Zul'Gurub | zulgurub | Zul'Gurub Classic key art.jpg |
| 329 | Stratholme | strathome | Arthas Stratholme by Tooth.jpg |
| 429 | Dire Maul | diremaul | Dire Maul WoW Classic.jpg |
| 469 | Blackwing Lair | blackwinglair | Blackwing Lair Classic key art.jpg |
| 509 | Ruins of Ahn'Qiraj | ahnqiraj20man | AhnQirajWarClassic.jpg |
| 531 | Ahn'Qiraj Temple | ahnqiraj40man | WoW Classic C'Thun.jpg |
| 532 | Lower Karazhan Halls | karazhan | Patch7.1KeyArt.jpg |
| 800 | Karazhan Crypt | karazhancrypt | Karazhan Crypts loading screen full art.jpg |
| 807 | Emerald Sanctum | emeraldsanctum | Hearthstone Into the Emerald Dream Key Art.jpg |
| 813 | Winter Veil Vale | winterveil | Holiday Sale 2023 art.jpg |
| 815 | Gilneas City | gilneascity | Gilneas City HS 2.jpg |

## Picture proposed, not approved

| Map | Location | Screen | Picture |
|---|---|---|---|
| 36 | Deadmines | deadmines | Vanessa VanCleef HS 2.jpg |
| 43 | Wailing Caverns | wailingcaverns | Wailing Caverns |
| 47 | Razorfen Kraul | razorfenkraul | Razorfen kraul environment |
| 48 | Blackfathom Deeps | blackfathomdeeps | Aku'mai the Devourer |
| 189 | Scarlet Monastery | monastery | Scarlet Monastery / Cathedral |
| 269 | Caverns of Time | cavernstime | Caverns of Time |
| 349 | Maraudon | maraudon | Maraudon |
| 409 | Molten Core | moltencore | Molten Core |
| 489 | Warsong Gulch | warsonggulch | Warsong Gulch loading screen BfA.jpg |
| 529 | Arathi Basin | arathibasin | Arathi Basin loading screen BfA.jpg |
| 821 | Thorn Gorge | thorngorge | Netherstorm (World of Warcraft). |

## No suitable picture

| Map | Location | Screen | Picture |
|---|---|---|---|
| 27 | Sunnyglade Valley | sunnyglade |  |
| 35 | Stormwind Vault | dungeon |  |
| 70 | Uldaman | uldaman |  |
| 109 | Sunken Temple | sunkentemple |  |
| 209 | Zul'Farrak | zulfarrak |  |
| 229 | Blackrock Spire | blackrockspire |  |
| 369 | Deeprun Tram | deepruntram |  |
| 389 | Ragefire Chasm | ragefirechasm |  |
| 449 | Alliance PVP Barracks | championshall |  |
| 450 | Horde PVP Barracks | halloflegends |  |
| 451 | Development Land | blizzcon09 |  |
| 801 | Moomoo | cowlevel |  |
| 802 | Crescent Grove | twistedbranchgrove |  |
| 808 | Hateforge Quarry | hateforge |  |
| 816 | Dragonmaw Retreat | dragonmaw |  |
| 817 | Sunstrider Court | sunstridercourt |  |
| 818 | Stormwrought Ruins | balor |  |
| 820 | Windhorn Canyon | windhorn |  |
| 822 | Frostmane Hollow | frostmane |  |

## Left as it is

| Map | Location | Screen | Reason |
|---|---|---|---|
| 0 | Eastern Kingdoms | easternkingdom | continent: the season's rotating picture covers it |
| 1 | Kalimdor | kalimdor | continent: the season's rotating picture covers it |
| 533 | Naxxramas | naxxramas | later than the current phase (raids up to Ahn'Qiraj) |
| 814 | Tower of Karazhan | karazhanforty | later than the current phase (raids up to Ahn'Qiraj) |
| 819 | Timbermaw Hold | timbermaw | later than the current phase (raids up to Ahn'Qiraj) |

## Screens no map uses (their pictures are not needed)

- azsharacrater
- cave
- enviroment
- hellfirecitadel5man
- northrend
- ruinedcity
- scarletcitadel
- sunwell5man (excluded from the pictures: Sunwell key art.jpg)
- torta
- _tombofsargerasdungeon (excluded from the pictures: The Tomb of Sargeras by Dmitry Vernygor.jpg)

## One picture, more than one screen (stored once)

- Blackwing Lair Classic key art.jpg: blackrockdepths, blackwinglair

## Original screen files

Every map's original screen is in the client.
