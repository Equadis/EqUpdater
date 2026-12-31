"""The pictures of README.md, from the real interface.

    python tools/qa/readme_shots.py [--out docs] [--scale 1.5]

Offscreen and without a network: a throwaway data folder with pretend installs, and an invented account, friends, posts, messages and
server numbers. What the rows, the previews and the windows say comes from the real code. One process per game client and skin group,
because a client is fixed for the life of the program. Look at every picture before committing it.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [HERE, os.path.dirname(os.path.abspath(__file__))]
WIDTH, HEIGHT = 1120, 760

POSTS = {                                                           # about the page itself, so that nobody takes them for the server's own news
    "announcements": [
        ("Example post: the server's announcements", "Posts from the OctoWoW forum appear here, newest first."
         "\n\n- New posts carry a red mark.\n- Read more unfolds a long post.\n- The arrow beside the title opens it in your browser."
         "\n\nThis post was made up for the picture."),
        ("Example post: an older one", "Made up."), ("Example post: the oldest", "Made up.")],
    "changelog": [
        ("Example patch notes", "The game's patch notes have a column of their own."
         "\n\nReading\n\n- Hold Ctrl while scrolling to go faster.\n- Click a title to fold or unfold its post."
         "\n\nLoading\n\n- Show more loads older notes.\n- The round arrow looks for new ones."),
        ("Example patch notes: last week", "Made up."), ("Example patch notes: earlier", "Made up.")]}

FRIENDS = {"Brindlemane": {"game": "in_game", "launcher": "online", "realm": "nzoth"}, "Marrowyn": {"game": "in_game", "launcher": "online", "realm": "cthun"},
           "Tamsin": {"launcher": "online"}, "Oakhollow": {"launcher": "away"}, "Fennick": {"game": "offline", "launcher": "offline"}}

CHAT = [(False, "Molten Core tonight? We still need a healer.", 3000), (True, "Count me in. What time?", 2880),
        (False, "Eight. I backed up my addons to the cloud, so I can play from the laptop.", 2700), (True, "Nice, see you there!", 2640)]

MODS = ("VanillaFixes", "nampower", "ClassicAPI", "dxvk", "SuperWoW", "EqLogin")
VERSION = "v1.2"                                                    # made up, for every mod
ADDONS = {"pfUI": "https://github.com/shagu/pfUI", "ShaguDPS": "https://github.com/shagu/ShaguDPS", "AtlasLoot": "https://github.com/Otari98/AtlasLoot",
          "TurtleMail": "https://github.com/sica42/TurtleMail"}
NOTES = {"pfUI": "A complete replacement for the game's interface.", "ShaguDPS": "A small damage meter.", "AtlasLoot": "Shows what every boss can drop.",
         "TurtleMail": "Sends and collects mail faster."}
UPDATES = ("pfUI", "AtlasLoot")


def cloud_copy():
    """The copy another computer would have uploaded (core/cloudsync.build)."""
    def listed(*folders):
        from equpdater.core.addons import CURATED_ADDONS
        return [{"folder": f, "managed": True, "git": CURATED_ADDONS[f]} for f in folders]
    return {"format": 1, "app": "3.1.0", "addons": listed("aux-addon", "Tmog") + [
                {"folder": "MyGuildTools", "managed": True, "git": "https://github.com/example/MyGuildTools"}, {"folder": "OldNotes", "managed": False}],
            "mods": [{"id": "UnitXP_SP3", "managed": True}, {"id": "VanillaHelpers", "managed": True}],
            "mpqs": [{"file": "patch-O.mpq", "managed": True, "listed": "patch-O.mpq"}],
            "prefs": {"time_format": "12", "after_game_start": "minimize"}, "tweaks": {"cameraDistance": 80, "autoDismount": True}}


def shoot(client, skins, out, scale):
    import window_shots as W
    os.environ["QT_SCALE_FACTOR"] = str(scale)
    data, classic, forever = W.world(client, "enUS", "")
    with open(os.environ["EQU3_PRESENCE_FIXTURE"], "w", encoding="utf-8") as f:
        json.dump({k.lower(): v for k, v in FRIENDS.items()}, f)

    if client == "forever":                                         # an install that has been played, with an addon made for it
        shutil.rmtree(os.path.join(forever, "Interface", "AddOns", "pfUI"))
        with open(os.path.join(forever, "Interface", "AddOns", "Questie", "Questie.toc"), "w", encoding="utf-8") as f:
            f.write("## Interface: 16001\n## Title: Questie\n## Notes: Shows quests on the map and the minimap.\n")
        os.makedirs(os.path.join(forever, "WTF"), exist_ok=True)
        with open(os.path.join(forever, "WTF", "Config.wtf"), "w", encoding="utf-8") as f:
            f.write('SET portal "127.0.0.1"\n')

    from PySide6.QtCore import QCoreApplication, QEvent, QUrl
    from PySide6.QtGui import QFontDatabase, QGuiApplication
    from equpdater.core import account as A, mods as M, tweaks as T
    T._get_display_info_safe = lambda: {"width": 1920, "height": 1080, "refresh_rate": 60}      # not the monitor of whoever runs this
    if client == "classic":                                         # mods that EqUpdater installed: their files and their records
        records = {}
        for mod in (m for m in M.MODS_REGISTRY if m["id"] in MODS):
            for name in mod["installed_files"]:
                path = os.path.join(classic, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(b"x")
            records[mod["id"]] = {"managed": True, "enabled": True, "installed_version": VERSION, "installed_files": list(mod["installed_files"])}
        path = os.path.join(data, "config.json")
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({**config, "mods": records}, f)

    from equpdater.qtui import main as m
    from equpdater.qtui.testing import FixtureFetcher
    app = QGuiApplication([])                                       # the offscreen platform knows no system fonts; a player's window does
    for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "segoeuisl.ttf", "seguisym.ttf", "arial.ttf", "arialbd.ttf"):
        path = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", name)
        if os.path.isfile(path):
            QFontDatabase.addApplicationFont(path)
    _app, engine, p = m.build([])
    now, day = time.time(), 86400
    stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(t))                                      # noqa: E731
    p["news"].service.fetch = FixtureFetcher({"page_size": 10, "sections": {key: [
        {"id": str(100 * k + 50 - i), "title": title, "author": "Dorothea", "url": "https://octowow.st/forum/", "body": body, "links": [],
         "date": stamp(now - (7 * i + 1) * day)} for i, (title, body) in enumerate(posts)] for k, (key, posts) in enumerate(POSTS.items())}})
    engine.load(QUrl.fromLocalFile(os.path.join(m.QML_DIR, "Main.qml")))
    if not engine.rootObjects():
        sys.exit("the window did not load")
    win = engine.rootObjects()[0]
    win.setProperty("width", WIDTH)
    win.setProperty("height", HEIGHT)

    def pump(ms):
        end = time.time() + ms / 1000
        while time.time() < end:
            QCoreApplication.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            time.sleep(0.002)

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    def named(name):
        return next(i for i in walk(win.contentItem()) if i.objectName() == name)

    def save(name):
        p["presence_service"].poll()
        pump(900)
        path = os.path.join(out, name + ".png")
        win.grabWindow().save(path)
        print(path)

    class Pretend(A.AuthProvider):
        id, name, available = "pretend", "Pretend", True

        def start(self, open_browser, cancel, timeout=180.0):
            return A.Tokens("a", "r", time.time() + 3600)

        def profile(self, tokens):
            return A.Profile("Hazelwick", "1", "")
    p["account_service"].provider = Pretend()
    p["account"].signIn()
    pump(500)
    for name in FRIENDS:
        p["social_service"].add_friend(name)
    p["social"].start()
    p["launch"].refresh()
    p["news"].start()

    from equpdater.core import server as S
    p["server"].feed.snapshot = S.parse_combined({"schema": 1, "population": {"all": {"online": 1240, "timestamp": stamp(now)}}, "status": {
        "timestamp": stamp(now), "website": "available", "tcp": "reachable", "auth": "responsive", "realms": {r: "online" for r, _n in S.REALMS}}})
    p["server"].changed.emit()

    host = p["addons_service"].host

    def addons():
        """The Addons page as if EqUpdater had installed these and just checked them."""
        if client != "classic":
            return
        status = host._addons_status
        host._addons_status = {**status, "state": "done", "addons": {f: {
            "folder": f, "git": url, "toc": {"Title": f, "Notes": NOTES[f], "Interface": "11200"},
            "status": "updateAvailable" if f in UPDATES else "upToDate"} for f, url in ADDONS.items()}}
        p["app"].setAddonUpdates(len(UPDATES))
        p["addons_service"].rebuild()

    def page(tab):
        p["app"].tab = tab
        pump(700)
        if tab == "addons":
            addons()
            pump(400)

    if len(skins) > 1:                                              # the themes: one page in each
        for skin in skins:
            p["settings_bridge"].setSkin(skin)
            page("tweaks")
            save("skin-" + skin)
    elif client == "forever":
        page("tweaks")
        save("forever-tweaks")
        page("addons")
        save("forever-addons")
    else:
        page("addons")
        save("addons")
        page("news")
        save("preview")
        host._mods_state = [{"id": i, "latest_version": VERSION} for i in MODS]
        page("mods")
        p["mods_service"].rebuild()
        save("mods")
        page("tweaks")
        save("tweaks-v3")

        chat = p["chat"].chat
        chat.provider = type("Connected", (), {"chat_ready": True})()
        chat._edit(lambda a: a["chats"].update(brindlemane=[{"id": str(i), "mine": mine, "text": text, "ts": now - ago, "state": ""}
                                                             for i, (mine, text, ago) in enumerate(CHAT)]))
        chat.on_change()
        page("news")
        p["chat"].openChat(next(f.id for f in p["friend_book"].all() if f.label == "Brindlemane"))
        save("chat")
        p["chat"].close()

        cloud = p["cloud_service"]
        cloud.call = lambda method, path, body, token: (200, {"revision": 7, "updated": int((now - 2 * day) * 1000), "manifest": cloud_copy()}, {})
        p["cloud_sync"].enabled = True
        p["app"].debugAction.emit("settings")
        pump(300)
        flick = next(i for i in walk(named("settingsOverlay")) if i.metaObject().className().startswith("QQuickFlickable")
                     and i.property("contentHeight") > 300)
        flick.setProperty("contentY", max(0.0, flick.property("contentHeight") - flick.height()))
        save("cloud-sync-settings")
        from PySide6.QtCore import QMetaObject
        QMetaObject.invokeMethod(named("settingsOverlay"), "close")
        pump(300)
        if not cloud.preview():
            sys.exit("the cloud copy could not be read: " + cloud.message)
        save("cloud-sync")
        cloud.close()

        from equpdater.core import clientupdate as cu
        update = p["client_update"].service
        update.state, update.message = "available", "2 files are missing or out of date."
        update.report = cu.Report("v", {"Data/patch.MPQ": "outdated", "Data/patch-9.mpq": "missing"})
        p["client_update"].open()
        p["client_update"]._launcher = "C:\\Games\\OctoLauncher\\client"
        p["client_update"].changed.emit()
        p["client_update"].openChanged.emit()
        save("game-update")
    p["tasks"].shutdown()
    sys.stdout.flush()
    os._exit(0)


def collage(folder, skins, path):
    from PIL import Image
    pictures = [Image.open(os.path.join(folder, f"skin-{s}.png")).convert("RGB") for s in skins]
    gap, width = 12, 800
    height = round(width * HEIGHT / WIDTH)
    sheet = Image.new("RGBA", (2 * width + gap, -(-len(pictures) // 2) * (height + gap) - gap), (0, 0, 0, 0))
    for i, picture in enumerate(pictures):
        sheet.paste(picture.resize((width, height), Image.Resampling.LANCZOS), (i % 2 * (width + gap), i // 2 * (height + gap)))
    sheet.save(path, optimize=True)
    print(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "docs"))
    ap.add_argument("--scale", type=float, default=1.5)
    ap.add_argument("--client", default="", help=argparse.SUPPRESS)
    ap.add_argument("--skins", default="bubbles", help=argparse.SUPPRESS)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    os.chdir(HERE)
    if a.client:
        shoot(a.client, a.skins.split(","), out, a.scale)
        return
    others = sorted(s for s in os.listdir(os.path.join(HERE, "skins")) if s != "bubbles")
    with tempfile.TemporaryDirectory(prefix="equ-readme-") as skins_dir:
        for client, skins, folder in (("classic", "bubbles", out), ("forever", "bubbles", out), ("classic", ",".join(["bubbles", *others]), skins_dir)):
            subprocess.run([sys.executable, os.path.abspath(__file__), "--out", folder, "--scale", str(a.scale), "--client", client, "--skins", skins],
                           check=True)
        collage(skins_dir, ["bubbles", *others], os.path.join(out, "skins-collage.png"))


if __name__ == "__main__":
    main()
