"""Picture every window, page and menu of the launcher, and list text that is cut off or runs out of its window.

    python tools/qa/window_shots.py --out DIR [--client classic|forever] [--lang deDE] [--width 1000] [--height 700]
                                    [--skins bubbles,turtle-wow] [--only setup,settings] [--check] [--root FOLDER]

Offscreen, in a throwaway data folder with pretend installs, a pretend account and pretend friends; no network. ``--check``
prints one line per problem and exits 1 when there is one. ``--root`` pictures another copy of the source (before and after).
"""

import argparse
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def arguments():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--root", default=HERE)
    ap.add_argument("--client", default="classic")
    ap.add_argument("--lang", default="enUS")
    ap.add_argument("--width", default="1000", help="one or more, comma separated")
    ap.add_argument("--height", type=int, default=700)
    ap.add_argument("--skins", default="bubbles")
    ap.add_argument("--only", default="")
    ap.add_argument("--font", default="", help="a font choice (arial, friz, opendyslexic)")
    ap.add_argument("--check", action="store_true")
    return ap.parse_args()


def world(client, lang, font):
    data = tempfile.mkdtemp(prefix="equ-shots-")

    def put(path, content=b"x"):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
    exe = b"MZ" + b"\0" * 1_100_000
    top = os.path.join(data, "Games", "WoW Forever")
    forever = os.path.join(top, "_forever_")
    put(os.path.join(top, ".octo-forever"), b"")
    put(os.path.join(top, "_piece", "svptr-install.exe"))
    put(os.path.join(forever, "Wow.exe"), exe)
    classic = os.path.join(data, "Games", "OctoWoW")
    put(os.path.join(classic, "WoW.exe"), exe)
    for n in ("base.MPQ", "patch.MPQ", "dbc.MPQ", "patch-T.mpq"):
        put(os.path.join(classic, "Data", n))
    for game in (forever, classic):
        for n in ("pfUI", "Questie"):
            put(os.path.join(game, "Interface", "AddOns", n, n + ".toc"), f"## Interface: 11200\n## Title: {n}\n## Notes: A demo addon\n".encode())
    put(os.path.join(data, "config.json"), json.dumps({"out_dir": classic, "tweaks": {"locale": lang}}).encode())
    put(os.path.join(data, "clients", "forever", "config.json"), json.dumps({"out_dir": forever, "found_offered_for": forever}).encode())
    put(os.path.join(data, "settings.json"), json.dumps({"_schema": 1, "imported_from_2x": True, "active_client": client, "ui_locale": lang,
                                                         "game_dir": classic, "font_override": font}).encode())
    presence = os.path.join(data, "presence.json")
    put(presence, json.dumps({"thrall": {"game": "in_game", "launcher": "online", "realm": "nzoth"}, "jaina": {"launcher": "away"},
                              "sylvanas": {"launcher": "online"}}).encode())
    os.environ.update(EQU3_DATA_DIR=data, EQU3_NO_SETUP="1", EQUPDATER_NO_LANGUAGE_PROMPT="1", EQUPDATER_OFFLINE="1", EQU3_OFFLINE="1",
                      EQU3_CREDSTORE="memory", QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", EQU3_ALLOW_MULTI="1", EQU3_PRESENCE_FIXTURE=presence,
                      EQUPDATER_NO_DEFENDER_PROMPT="1", EQUPDATER_NO_MIGRATION_PROMPT="1", APPDATA=data, QT_QUICK_CONTROLS_STYLE="Basic")
    os.environ.pop("EQU3_ACCOUNTS_URL", None)
    return data, classic, forever


def posts():
    """Pretend forum posts."""
    day = 86400
    titles = {"announcements": ["Realm maintenance on Thursday morning", "Summer festival: what is new this year, where to find it and how long it stays",
                                "Welcome, new players", "Changes to the auction house", "Forum rules"],
              "changelog": ["Changes of 12 July", "Changes of 5 July", "Changes of 28 June", "Changes of 21 June"]}
    body = ("The realm is down for about two hours.\n\n- Raid lockouts are not affected.\n- Mail sent before the restart arrives as usual."
            "\n\nThank you for your patience.")
    return {"page_size": 10, "sections": {key: [
        {"id": str(100 * k + 50 - i), "title": t, "author": "Dorothea", "url": "https://octowow.st/forum/", "body": body, "links": [],
         "date": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - (i * 9 + 1) * day))}
        for i, t in enumerate(names)] for k, (key, names) in enumerate(titles.items())}}


def main():
    a = arguments()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root = os.path.abspath(a.root)
    sys.path.insert(0, root)
    os.chdir(root)
    data, classic, forever = world(a.client, a.lang, a.font)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
    from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QPointF, QUrl, qInstallMessageHandler
    from PySide6.QtQuick import QQuickItem
    complaints = []
    qInstallMessageHandler(lambda _m, _c, msg: complaints.append(msg) if ("Error" in msg or "Unable" in msg or "Cannot" in msg)
                           and "font directory" not in msg else None)
    from equpdater.core import account as A
    from equpdater.qtui import main as m
    from equpdater.qtui.testing import FixtureFetcher
    from PySide6.QtGui import QFontDatabase, QGuiApplication        # the offscreen platform knows no system fonts; a player's window does
    app = QGuiApplication([])
    for n in ("arial", "arialbd", "ariali", "segoeui", "segoeuib", "seguisb", "segoeuisl", "seguisym", "msyh", "msyhbd", "consola"):
        for ext in (".ttf", ".ttc"):
            path = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", n + ext)
            if os.path.isfile(path):
                QFontDatabase.addApplicationFont(path)
    _app, engine, p = m.build([])
    p["news"].service.fetch = FixtureFetcher(posts())
    engine.warnings.connect(lambda ws: complaints.extend(w.toString() for w in ws if w.toString() not in complaints))
    engine.load(QUrl.fromLocalFile(os.path.join(m.QML_DIR, "Main.qml")))
    if not engine.rootObjects():
        sys.exit("the window did not load:\n" + "\n".join(complaints))
    win = engine.rootObjects()[0]
    top = win.contentItem()

    def pump(ms):
        end = time.time() + ms / 1000
        while time.time() < end:
            QCoreApplication.processEvents()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)      # a real event loop does this by itself
            time.sleep(0.002)

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    def named(name):
        return next((i for i in walk(top) if i.objectName() == name), None)

    class Pretend(A.AuthProvider):
        id, name, available = "pretend", "Pretend", True

        def start(self, open_browser, cancel, timeout=180.0):
            return A.Tokens("a", "r", time.time() + 3600)

        def profile(self, tokens):
            return A.Profile("Thrallfan", "1", "")
    p["account_service"].provider = Pretend()
    p["account"].changed.emit()
    p["account"].signIn()
    pump(500)
    for n in ("Thrall", "Jaina", "Sylvanas", "Malfurion"):
        p["social_service"].add_friend(n)
    p["social"].start()
    p["launch"].refresh()
    p["news"].start()
    pump(400)

    def rows(folder, state, source="octolauncher", evidence=("Wow.exe found",)):
        return {"path": folder, "source": source, "state": state, "usable": state == "complete", "evidence": list(evidence)}

    def setup(found, status, **kw):
        def go():
            s = p["setup_service"]
            s.scan = lambda: True
            p["setup"].open()
            s.scanning, s.extracting, s.progress = kw.get("scanning", False), kw.get("extracting", False), kw.get("progress", 0.0)
            s.candidates, s.status = found, status
            p["setup"]._archive = kw.get("archive", "")
            s.plan = object() if kw.get("archive") else None
            p["setup"].changed.emit()
        return go

    def setup_off():
        p["setup_service"].extracting = False
        p["setup"].close()

    def ask(kind, title, body, action=""):
        d = p["dialog"]

        def go():
            d._kind, d._title, d._body, d._open = kind, title, body, True
            if hasattr(d, "_action"):
                d._action = action
            d.changed.emit()
        return go

    def switch():                                                   # the real question, answered "no" at once and left on screen
        bridge = p["game_client"]
        bridge.confirm = lambda title, body, action: bool(ask("ok_cancel", title, body, action)())
        bridge.choose("forever" if a.client == "classic" else "classic")

    def ask_off():
        p["dialog"]._open = False
        p["dialog"].changed.emit()

    def client_update(state, message, files=None, progress=0.0):
        def go():
            from equpdater.core import clientupdate as cu
            s = p["client_update"].service
            s.state, s.message, s.progress, s.report = state, message, progress, cu.Report("v", files or {})
            p["client_update"].open()
            p["client_update"].changed.emit()
        return go

    def from_launcher():
        client_update("available", "1 file is missing or out of date.", {"Data/patch.MPQ": "outdated"})()
        p["client_update"]._launcher = "C:\\Games\\OctoLauncher\\client"
        p["client_update"].openChanged.emit()

    def update_off():
        p["client_update"].service.state = "unknown"
        p["client_update"].service.report = None
        p["client_update"].close()
        p["client_update"].changed.emit()

    def custom(kind, status, choices=()):
        def go():
            p["custom"].open(kind)
            s = p["custom_service"]
            s.status, s.choices, s.src = status, list(choices), {"x": 1} if choices else None
            p["custom"].changed.emit()
        return go

    def cloud(finished=False):
        def go():
            from equpdater.core import cloudsync as S
            s = p["cloud_service"]
            def make(section, name, action, detail="", note=""):
                return S.Item(f"{section}:{name}".lower(), section, name, action, detail, note)
            s.items = [make("addons", "pfUI", "install", "https://github.com/shagu/pfUI", "Not in EqUpdater's list. Check the link before you tick it."),
                       make("addons", "Handmade", S.SKIP, "", "You added this one by hand, so there is nothing to fetch it from."),
                       make("mods", "DXVK", "install", "https://github.com/doitsujin/dxvk"), make("prefs", "Time format", "set", "12-hour")]
            s.chosen, s.finished, s.open = {"mods:dxvk", "prefs:time format"}, finished, True
            s.results = {"mods:dxvk": "", "prefs:time format": "Could not be changed."} if finished else {}
            s.message, s.tone = ("Restored, with 1 problem.", "err") if finished else ("Saved 2 days ago.", "dim")
            s.on_change()
        return go

    def cloud_off():
        p["cloud_service"].open = False
        p["cloud_service"].items = []
        p["cloud_service"].on_change()

    def settings(where):
        def go():
            p["cloud_sync"].enabled = True
            p["app"].debugAction.emit("settings")
            pump(250)
            flick = next(i for i in walk(named("settingsOverlay")) if i.metaObject().className().startswith("QQuickFlickable") and i.property("contentHeight") > 300)
            flick.setProperty("contentY", max(0.0, (flick.property("contentHeight") - flick.height()) * where))
        return go

    def settings_tip():                                             # the keyboard on the first small i
        settings(0)()
        from PySide6.QtCore import Qt
        mark = next((i for i in walk(named("settingsOverlay")) if i.metaObject().className().startswith("SkinInfo_") and i.isVisible()), None)
        if mark is not None:
            mark.forceActiveFocus(Qt.FocusReason.TabFocusReason)

    def settings_off():
        QMetaObject.invokeMethod(named("settingsOverlay"), "close")

    def trouble(view):
        return lambda: p["diag"].openView(view)

    def page(tab):
        def go():
            p["app"].tab = tab
        return go

    def busy(on):
        p["app"].setBusy(on)
        p["app"].setProgress(3 if on else 0, 5 if on else 0, "pfUI" if on else "")

    def voice(**state):
        def go():
            v = p["voice_service"]
            v.installed, v.installing, v.update, v.error, v.managed = (state.get(k, d) for k, d in (
                ("installed", False), ("installing", False), ("update", False), ("error", ""), ("managed", True)))
            v.missing = state.get("missing", [])
            v.on_change()
        return go

    def outdated(state="available", updates=2):
        def go():
            client_update(state, "3 files are missing or out of date.", {"Data/patch.MPQ": "outdated"})()
            p["client_update"].close()
            voice(installed=True)()
            p["app"].setModUpdates(updates)
        return go

    def footer_off():
        update_off()
        voice()()
        p["app"].setModUpdates(0)

    def language():
        p["general"]._lang_open = True
        p["general"].languageChanged.emit()

    def language_off():
        p["general"]._lang_open = False
        p["general"].languageChanged.emit()

    long_path = os.path.join("D:\\", "Games", "World of Warcraft", "Private servers", "OctoWoW Forever", "_forever_")
    nothing = lambda: None                                                                                  # noqa: E731
    both, classic_only = ("classic", "forever"), ("classic",)
    scenes = [
        ("page-news", both, page("news"), nothing), ("page-addons", both, page("addons"), nothing),
        ("page-tweaks", classic_only, page("tweaks"), nothing), ("page-mods", classic_only, page("mods"), nothing),
        ("page-mpq", classic_only, page("mpq"), nothing),
        ("footer-busy", both, lambda: busy(True), lambda: busy(False)),
        ("footer-voice-absent", classic_only, voice(missing=["VanillaFixes", "nampower", "ClassicAPI"]), nothing),
        ("footer-voice-installing", classic_only, lambda: (voice(installing=True)(), busy(True)), lambda: (busy(False), footer_off())),
        ("footer-voice-installed", classic_only, voice(installed=True), footer_off),
        ("footer-voice-failed", classic_only, voice(error="Close the game first: it is using this mod's files."), footer_off),
        ("footer-voice-menu", classic_only, lambda: (voice(installed=True, update=True)(), named("voiceButton").menuRequested.emit()),
         lambda: (named("voiceButton").menuRequested.emit(), footer_off())),
        ("footer-update", classic_only, outdated(), footer_off), ("footer-updating", classic_only, outdated("installing", 0), footer_off),
        ("setup-found", both, setup([rows("D:\\OctoWoW Forever\\_forever_", "complete")], ("Found 1 game folder(s).", "ok")), setup_off),
        ("setup-several", both, setup([rows(long_path, "complete"), rows("C:\\Games\\OctoWoW", "complete", "common"),
                                       rows("E:\\Old\\OctoWoW", "incomplete", "common")], ("Found 2 game folder(s).", "ok")), setup_off),
        ("setup-none", both, setup([], ("No game was found.", "warn")), setup_off),
        ("setup-scanning", both, setup([], ("Looking for the game on this computer…", "dim"), scanning=True), setup_off),
        ("setup-extract", classic_only, setup([rows("C:\\Games\\OctoWoW", "complete", "common")], ("Extracting…", "dim"), archive="C:\\Users\\Me\\Downloads\\OctoWoW.zip",
                                              extracting=True, progress=0.64), setup_off),
        ("ask-yesno", both, ask("yes_no", "Update available", "EqUpdater v3.2.0 is available. You have v3.1.0.\n\nDownload it now? Your settings and account are kept."), ask_off),
        ("ask-three", both, ask("yes_no_cancel", "Replace changed files?", "These files are not an earlier official copy."), ask_off),
        ("ask-info", both, ask("info", "Uninstall EqUpdater", "EqUpdater is still working in the background. Try again in a few seconds."), ask_off),
        ("ask-error", both, ask("error", "Could not start the game", "The game folder is missing."), ask_off),
        ("ask-switch", both, switch, ask_off),
        ("client-update", classic_only, client_update("available", "3 files are missing or out of date.", {"Data/patch.MPQ": "outdated", "WoW.exe": "suspect", "Data/patch-9.mpq": "missing"}), update_off),
        ("client-update-launcher", classic_only, from_launcher, update_off),
        ("client-update-working", classic_only, client_update("installing", "Verifying Data/patch.MPQ…", progress=0.64), update_off),
        ("client-update-error", classic_only, client_update("error", "That archive does not hold the files this client needs."), update_off),
        ("custom-mod", classic_only, custom("mod", ("Found v1.2 with 2 files. Choose one.", "ok"), ("Alpha.dll", "Beta.dll")), lambda: p["custom"].close()),
        ("custom-addon", both, custom("addon", ("", "dim")), lambda: p["custom"].close()),
        ("cloud-restore", classic_only, cloud(), cloud_off), ("cloud-finished", classic_only, cloud(True), cloud_off),
        ("language", both, language, language_off),
        ("login", both, lambda: p["account"].openLogin(), lambda: p["account"].closeLogin()),
        ("add-friend", both, lambda: p["social"].openAdd(), lambda: p["social"].closeAdd()),
        ("rename-friend", both, lambda: p["social"].openRename(p["friend_book"].all()[0].id), lambda: p["social"].closeRename()),
        ("settings-top", both, settings(0), settings_off), ("settings-middle", both, settings(0.5), settings_off), ("settings-end", both, settings(1), settings_off),
        ("settings-tip", both, settings_tip, settings_off),
        ("trouble-overview", both, trouble("overview"), lambda: p["diag"].close()), ("trouble-doctor", classic_only, trouble("doctor"), lambda: p["diag"].close()),
        ("trouble-scan", classic_only, trouble("scan"), lambda: p["diag"].close()), ("trouble-attempt", classic_only, trouble("attempt"), lambda: p["diag"].close()),
        ("trouble-session", both, trouble("session"), lambda: p["diag"].close()),
        ("mpq-add", classic_only, lambda: (page("mpq")(), pump(200), p["mpq"].openAdd()), lambda: p["mpq"].closeAdd()),
        ("mpq-link", classic_only, lambda: (page("mpq")(), pump(200), p["mpq"].openLink("patch-T.mpq")), lambda: p["mpq"].closeLink()),
        ("chat", both, lambda: p["chat"].openChat(p["friend_book"].all()[0].id), lambda: p["chat"].close()),
        ("play-menu", both, lambda: p["app"].debugAction.emit("menu"), lambda: p["app"].debugAction.emit("menu")),
        ("server", both, lambda: p["app"].debugAction.emit("server"), lambda: p["app"].debugAction.emit("server")),
    ]
    only = [s for s in a.only.split(",") if s]

    def box(item):
        a_, b_ = item.mapToItem(top, QPointF(0, 0)), item.mapToItem(top, QPointF(item.width(), item.height()))
        return a_.x(), a_.y(), b_.x(), b_.y()

    def clipped(where):
        """Text cut with an ellipsis that the player cannot see whole, and text or buttons past the edge of what holds them."""
        out = []

        def look(item, bounds, scrolls):
            if not item.isVisible() or item.property("opacity") == 0:
                return
            kind = item.metaObject().className()
            text = item.property("text")
            b = box(item)
            if isinstance(text, str) and text.strip() and kind.startswith(("QQuickText", "SkinText")):
                painted = item.property("paintedWidth") or 0
                if item.property("truncated") and not item.property("mayElide"):
                    out.append(f"{where}: cut short: {text[:60]!r}")
                if painted > item.width() + 1.5 or b[0] < bounds[0] - 1.5 or b[0] + painted > bounds[2] + 1.5:
                    out.append(f"{where}: runs out sideways: {text[:60]!r} {[round(v) for v in b]} in {[round(v) for v in bounds]}")
                elif not scrolls and (b[3] > bounds[3] + 1.5 or b[1] < bounds[1] - 1.5):
                    out.append(f"{where}: runs out below or above: {text[:60]!r} {[round(v) for v in b]} in {[round(v) for v in bounds]}")
            if kind.startswith(("SkinButton", "SkinPanel", "SkinSelect", "SkinWindow")):
                if b[0] < bounds[0] - 1.5 or b[2] > bounds[2] + 1.5 or (not scrolls and (b[3] > bounds[3] + 1.5 or b[1] < bounds[1] - 1.5)):
                    out.append(f"{where}: {kind.split('_')[0]} outside: {text!r} {[round(v) for v in b]} in {[round(v) for v in bounds]}")
                bounds = (max(b[0], bounds[0]), max(b[1], bounds[1]) if not scrolls else b[1], min(b[2], bounds[2]), min(b[3], bounds[3]) if not scrolls else b[3])
            if kind.startswith(("QQuickFlickable", "QQuickListView", "DiagText")):
                if item.height() < 1:
                    return
                scrolls = True
                bounds = (max(b[0], bounds[0]), bounds[1], min(b[2], bounds[2]), bounds[3])
            for child in item.childItems():
                look(child, bounds, scrolls)
        look(top, (0, 0, top.width(), top.height()), False)
        return out

    problems = []
    for skin in (sorted(p["manager"].skins) if a.skins == "all" else a.skins.split(",")):
        p["settings_bridge"].setSkin(skin)
        for width in (int(w) for w in a.width.split(",")):
            win.setProperty("width", width)
            win.setProperty("height", a.height)
            p["app"].tab = "news"
            pump(300)
            for name, clients, show, hide in scenes:
                if a.client not in clients or (only and not any(name.startswith(o) for o in only)):
                    continue
                try:
                    show()
                    pump(350)
                    if a.check:
                        problems += clipped(f"{skin} {width} {a.lang} {name}")
                    if a.out:
                        p["presence_service"].poll()
                        pump(250)
                        win.grabWindow().save(os.path.join(a.out, f"{name}-{skin}-{width}-{a.lang}.png"))
                    hide()
                except Exception as e:                                                                      # noqa: BLE001 - the other scenes still count
                    problems.append(f"{skin} {width} {name}: could not be shown: {type(e).__name__}: {e}")
                pump(60)
    problems += [f"Qt: {c}" for c in dict.fromkeys(complaints)]
    for line in dict.fromkeys(problems):
        print(line)
    print(f"{len(dict.fromkeys(problems))} problem(s)")
    p["tasks"].shutdown()
    sys.stdout.flush()
    os._exit(1 if problems else 0)


if __name__ == "__main__":
    main()
