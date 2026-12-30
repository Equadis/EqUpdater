# Loading-screen art

`current.json` names the season EqUpdater shows when **Tweaks > Graphics > Use Custom Load Screen Art** is on. The `classic` season rotates the two continent pictures on
the world screens.

New season:

1. Put the pictures in `splash/<season>/`, for example `splash/lunar-2027/1.jpg`.
2. `python tools/build_splash.py lunar-2027`
3. Commit and push to `main`.

Pictures for single dungeons, raids and battlegrounds. Only places whose picture differs from the game's own are packed
(originals are from [warcraft.wiki.gg](https://warcraft.wiki.gg/wiki/Category:World_of_Warcraft_loading_screens), listed in `art.json`):

1. Put the pictures in a folder outside the repository. Name each file after its screen in
   [LOADING_SCREENS.md](../docs/v3/LOADING_SCREENS.md), for example `zulgurub.jpg`.
2. `python tools/build_locations.py <pictures folder> <game folder>`. Only the pictures marked `approved` in
   `equpdater/data/loadingscreens/art.json` are packed, and every one of them must be in the folder.
3. Commit `splash/locations/pack.zip` and `splash/current.json`, and push to `main`.

To withdraw them, remove `locations` from `current.json`. Those screens go back to the game's own pictures.

The pictures are third-party artwork. They are not covered by this repository's licence and belong to their owners.
