"""EqUpdater 3.0 (proof of concept) entry point.

    python -m equpdater.qtui

Start-up order is deliberate: the window is created from the skin and the
*cached* news immediately; everything that can be slow (the news refresh,
launch-file detection) is queued after the first frame and runs on workers.

Test/benchmark hooks (environment, all optional):
    EQU3_DATA_DIR        use this folder instead of <app data>/v3
    EQU3_MARKS=file      write start-up timing marks to this JSON file
    EQU3_EXIT_AFTER_MS   quit after this long (benchmarks)
    EQU3_NEWS_FIXTURE    serve news from a JSON fixture (no network)
    EQU3_FAKE_SITE       same fixture, served as forum HTML to the real parsers
    EQU3_OFFLINE=1       every request fails (offline behaviour)
    EQU3_FAKE_ADDONS=N   N synthetic addons in the Addons page (no disk/network)
    EQU3_SKIN=<id>       override the saved skin for this run
"""

from __future__ import annotations

import json
import os
import sys
import time

_T0 = time.perf_counter()
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PySide6.QtCore import QTimer, QUrl                      # noqa: E402
from PySide6.QtGui import QGuiApplication, QIcon             # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine              # noqa: E402

from .. import branding, gamepaths                           # noqa: E402
from ..i18n import tr                                       # noqa: E402
from ..core import clients, settings as core_settings        # noqa: E402
from ..core.launch import LaunchService                      # noqa: E402
from ..core.skin import BUNDLED_FONT_PREFIXES                # noqa: E402
from ..core.clientupdate_service import INSTALLING, ClientUpdateService    # noqa: E402
from .client_bridge import ClientBridge                        # noqa: E402
from .fastscroll import FastScroll                             # noqa: E402
from .clientupdate_bridge import ClientUpdateBridge            # noqa: E402
from ..core.news_service import Fetcher                      # noqa: E402
from ..core.tasks import TaskManager                         # noqa: E402
from . import bridge, ops_bridge                             # noqa: E402
from ..core.mods_service import ModsService                  # noqa: E402
from ..core.addons_service import AddonsService              # noqa: E402
from ..core.mpq_service import MpqService                    # noqa: E402
from ..core.settings_service import GeneralService          # noqa: E402
from ..core.diagnostics_service import DiagnosticsService  # noqa: E402
from ..core.custom_service import CustomSourceService      # noqa: E402
from ..core.setup_service import SetupService                # noqa: E402
from ..core.server import ServerFeed                        # noqa: E402
from .. import i18n                                          # noqa: E402

QML_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qml")


class OfflineFetcher:
    requests = 0

    def listing(self, forum, start=0):
        raise OSError("offline")

    first_post = feed = lambda self, *a, **k: (_ for _ in ()).throw(OSError("offline"))


def _settle_default_font():
    """What a skin's "default" font is here (core/skin.py). Where the system has none of them (some Linux installs) the Open Sans
    that ships in the Blizzard skin is used. The faces that lack Cyrillic or Chinese letters take them from the default and from
    the system's Chinese font, not from whatever Qt finds first."""
    from PySide6.QtGui import QFont, QFontDatabase
    from ..core import skin
    have = QFontDatabase.families()
    if not set(have) & set(skin.DEFAULT_FONTS):
        folder = os.path.join(branding.resource_dir(), "skins", "battle-net", "fonts")
        for n in ("OpenSans-Regular.ttf", "OpenSans-Bold.ttf"):
            QFontDatabase.addApplicationFont(os.path.join(folder, n))
        have = QFontDatabase.families()
    family = skin.choose_default_font(have)
    chinese = [f for f in skin.CHINESE_FONTS if f in have]
    for f in (family, "Open Sans", "Arial", "Arial Rounded MT Bold", "Friz Quadrata", "Object Sans", "OpenDyslexic"):
        QFont.insertSubstitutions(f, [x for x in (family, *chinese) if x != f])


def _register_bundled_fonts():
    """Only OpenDyslexic ships in fonts/ (see fonts/README.txt); Arial is the system's. Fonts the player
    downloaded (Friz Quadrata, Object Sans: core/fontstore.py) or added by hand sit in <app data>/v3/fonts."""
    from PySide6.QtGui import QFontDatabase
    bundled = os.path.join(branding.resource_dir(), "fonts")
    own = os.path.join(os.environ.get("EQU3_DATA_DIR") or core_settings.data_dir(), "fonts")
    for d in (bundled, own):
        try:
            for n in os.listdir(d):
                if not n.lower().endswith((".ttf", ".otf")):
                    continue
                # the bundled folder is read for OpenDyslexic only: a font that is not redistributable
                # must come from the player's own folder, never from a stray file in the install
                if d == bundled and not n.lower().startswith(BUNDLED_FONT_PREFIXES):
                    continue
                QFontDatabase.addApplicationFont(os.path.join(d, n))
        except OSError:
            pass


def build(argv=None):
    """Create everything and return (app, engine, parts). No window shown yet
    beyond what the QML itself declares."""
    marks = {"process_to_main_ms": round((time.perf_counter() - _T0) * 1000)}
    data = os.environ.get("EQU3_DATA_DIR")
    # Which game client this run looks after. First of all: it decides where every record of an install is (and a test/bench
    # data dir also gets its own copy of the shared 2.x config file).
    clients.activate(data)
    client = clients.active()
    settings = core_settings.open_settings(data)
    if os.environ.get("EQU3_SKIN"):
        settings.data["skin"] = os.environ["EQU3_SKIN"]
    news_cache = core_settings.open_news_cache(data)
    server_cache = core_settings.open_server_cache(data)
    social_store = core_settings.open_social_store(data)

    if os.environ.get("EQU3_RENDERER") == "software":
        # A diagnostic switch for the launcher's own window only (it is not a setting and has no
        # effect on the game): no GPU device or swap chain, for a machine, Wine or VM without a
        # usable graphics driver. Used by the offscreen tests and screenshot tools.
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)

    app = QGuiApplication.instance() or QGuiApplication(argv or sys.argv)
    app.setApplicationName("EqUpdater")
    icon = os.path.join(branding.resource_dir(), "icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    dispatcher = bridge.Dispatcher()
    tasks = TaskManager(4, deliver=dispatcher.post)

    _register_bundled_fonts()
    _settle_default_font()
    manager = bridge.SkinManager(os.path.join(branding.resource_dir(), "skins"),
                                 core_settings.skins_dir() if not data
                                 else os.path.join(data, "skins"), settings)
    # EqUpdater's own text follows the saved Language tweak (set once, before
    # anything is drawn, as in 2.x); a change shows after a restart.
    try:
        from ..core import shared_prefs
        i18n.set_language(shared_prefs.locale(settings))
    except Exception:
        pass
    skin_bridge = bridge.SkinBridge(manager)
    skin_bridge.font_override = lambda: settings.get("font_override") or ""
    app_bridge = bridge.AppBridge(settings)
    app_bridge.follow_system_motion(app)
    settings_bridge = bridge.SettingsBridge(settings, manager, skin_bridge,
                                            app_bridge)

    fixture = os.environ.get("EQU3_NEWS_FIXTURE")
    site = os.environ.get("EQU3_FAKE_SITE")
    if site:                                   # real parsers, fake forum
        from .testing import FakeSiteOpener
        opener = FakeSiteOpener(site)
        fetcher = Fetcher(opener=lambda req, timeout: opener(req, timeout))
        fetcher.site = opener
    elif os.environ.get("EQU3_OFFLINE") == "1":
        fetcher = OfflineFetcher()
    elif fixture:
        from .testing import FixtureFetcher
        fetcher = FixtureFetcher(fixture)
    else:
        fetcher = Fetcher()
    news_bridge = bridge.NewsBridge(news_cache, tasks, fetcher, settings)
    server_fixture = os.environ.get("EQU3_SERVER_FIXTURE")
    if server_fixture:
        from .testing import server_fixture_fetch
        server_feed = ServerFeed(server_cache, fetch=server_fixture_fetch(server_fixture))
    else:
        server_feed = ServerFeed(server_cache)
    server_bridge = bridge.ServerBridge(
        server_feed, tasks, settings,
        offline=(os.environ.get("EQU3_OFFLINE") == "1" or bool(os.environ.get("EQUPDATER_OFFLINE")))
        and not server_fixture)
    app_bridge.window_hooks.append(server_bridge.window_state)
    app_bridge.restart_hook = lambda: holder.get("handler") and holder["handler"]("restart", {})

    tweaks_bridge = bridge.TweaksBridge(client.ops.tweaks_service(settings, tasks), app_bridge)
    dialog_bridge = ops_bridge.DialogBridge(dispatcher)
    # -- optional account and social sidebar (nothing here is needed to update, configure or play)
    from ..core import account as _account, credstore, presence as _presence, realms as _realms
    from ..core.friends import FriendBook
    from ..core.server import http_fetch
    from ..core.social_service import SocialService
    from .social_bridge import AccountBridge, ChatBridge, SocialBridge
    auth_cfg = None
    if os.environ.get("EQU3_AUTH_CONFIG"):
        from .testing import auth_config_from_env
        auth_cfg = auth_config_from_env(os.environ["EQU3_AUTH_CONFIG"])
    realm_list = _realms.RealmList(social_store, fetch=None if (
        os.environ.get("EQU3_OFFLINE") == "1" or os.environ.get("EQUPDATER_OFFLINE")) else http_fetch)
    friend_book = FriendBook(social_store, realms=realm_list.ids)
    auth_provider = _account.make_provider(auth_cfg)
    presence_provider = backend = None
    cred_store = credstore.open_store()
    # The temporary username login and shared test backend: only when a test backend address is configured
    # and OctoWoW's real sign-in is not (core/devsocial.py is the one module that knows about it).
    from ..core import devsocial
    from ..core import octobot_account
    accounts_url = octobot_account.accounts_url()
    test_url = devsocial.backend_url()
    if accounts_url and not _account.PROVIDER_CONFIG and not auth_cfg:
        # OctoBot accounts: sign in on OctoBot's page in the player's browser (PKCE); the session token is the
        # WebSocket's Bearer token. EqUpdater never sees a password.
        backend = devsocial.Backend(accounts_url)
        auth_provider = _account.OAuthProvider(octobot_account.provider_config(accounts_url))
        presence_provider = devsocial.DevPresenceProvider(backend, friend_book)
    elif test_url and not _account.PROVIDER_CONFIG and not auth_cfg:
        backend = devsocial.Backend(test_url)
        auth_provider = devsocial.DevAuthProvider(backend, devsocial.Vault(cred_store, branding.profile()))
        presence_provider = devsocial.DevPresenceProvider(backend, friend_book)
    if presence_provider is None and os.environ.get("EQU3_PRESENCE_FIXTURE"):
        from .testing import FixturePresenceProvider
        presence_provider = FixturePresenceProvider(os.environ["EQU3_PRESENCE_FIXTURE"])
    if presence_provider is None:
        presence_provider = _presence.UnavailablePresenceProvider()
    account_service = _account.AccountService(auth_provider, cred_store, settings)
    presence_service = _presence.PresenceService(friend_book, presence_provider, account_service)
    if getattr(presence_provider, "syncs_friends", False):
        presence_provider.on_friends = friend_book.sync_from
    if getattr(presence_provider, "push", False):
        presence_provider.attach(presence_service, account_service.valid_access)

        def signed_out_by_server(message):
            account_service.sign_out()
            account_service.message = message
            account_service.on_change()
        presence_provider.on_rejected = signed_out_by_server
    from ..core import gamewatch
    activity = gamewatch.make_source(lambda: settings.get("game_dir") or "", realm_list.all,
                                     known_path=os.path.join(data or core_settings.data_dir(), "realm_endpoints.json"))
    from ..core import chat as _chat, idle as _idle, sound as _sound
    chat_data = data or core_settings.data_dir()
    chat_service = _chat.ChatService(
        _chat.open_store(chat_data),
        lambda: account_service.username if account_service.state == _account.SIGNED_IN else "", presence_provider)
    if getattr(presence_provider, "push", False):
        presence_provider.chat = chat_service
    offline_run = os.environ.get("EQU3_OFFLINE") == "1" or bool(os.environ.get("EQUPDATER_OFFLINE"))
    social_service = SocialService(settings, friend_book, presence_service, account_service, realm_list, activity=activity,
                                   chat=chat_service, idle=None if offline_run else _idle.system_idle_seconds)
    if hasattr(presence_provider, "on_requests"):
        presence_provider.on_requests = social_service.set_requests
    if hasattr(presence_provider, "on_me"):
        presence_provider.on_me = account_service.set_avatar
    social_bridge = SocialBridge(social_service, tasks)
    account_bridge = AccountBridge(account_service, social_service, tasks, dialog_bridge, dispatcher)
    if os.environ.get("EQU3_DEV_LOGIN") and not getattr(sys, "frozen", False):
        account_bridge.dev_login = os.environ["EQU3_DEV_LOGIN"]       # development runs only: never in a packaged build
    account_bridge.changed.connect(social_bridge.kick)          # a sign-in or sign-out changes whether to ask
    chat_bridge = ChatBridge(chat_service, social_service, settings, social_bridge, play=lambda: _sound.ping(chat_data))
    social_bridge.idleChanged.connect(account_bridge.changed)   # the header's dot goes Away too
    account_bridge.changed.connect(social_bridge.refreshRequested)
    app_bridge.window_hooks.append(chat_bridge.window_state)
    app_bridge.window_hooks.append(social_bridge.window_state)
    app.installEventFilter(social_bridge)             # any input is activity, for the 15-minute Away rule
    app.installEventFilter(FastScroll(app))           # Ctrl + wheel: five times as far
    from ..core import discord_presence
    from ..core.logsink import log as _session_log
    discord = discord_presence.create(data or core_settings.data_dir(), settings, realm_list.all,
                                      log=lambda text: _session_log(text, "dim"))
    social_service.on_status = discord.poke           # Invisible takes the Discord activity down at once
    host, holder = ops_bridge.make_host(settings, dialog_bridge, app_bridge, dispatcher)
    mods_service = ModsService(host, tasks)
    mods_bridge = ops_bridge.ModsBridge(mods_service, host, app_bridge)
    mpq_service = MpqService(host, tasks)
    mpq_bridge = ops_bridge.MpqBridge(mpq_service, host, app_bridge)
    addons_service = AddonsService(host, tasks)
    addons_bridge = ops_bridge.AddonsBridge(addons_service, host, app_bridge)

    from ..core.eqvoice import EqVoice
    from .eqvoice_bridge import EqVoiceBridge
    voice_service = EqVoice(host, forever=not client.has("mods"))
    if voice_service.forever:                                   # nothing in that game can start it
        voice_watch = QTimer(app)
        voice_watch.timeout.connect(voice_service.watch)
        voice_watch.start(3000)
    voice_bridge = EqVoiceBridge(voice_service, client.has("mods"), app_bridge)

    def on_event(name, kw):
        if name in ("mods_rows", "mods_finished"):
            mods_service.rebuild()
            voice_bridge.refresh()
            if name == "mods_finished":
                host.after(0, voice_service.finished)            # after the host has settled PLAY and the status line
        elif name == "mods_badge":
            voice_bridge.refresh()
            app_bridge.setModUpdates(kw["count"], int(voice_service.update))
            mods_bridge.badgeChanged.emit()
        elif name in ("addons_rows", "addons_footer"):
            addons_service.rebuild()
        elif name == "addons_badge":
            app_bridge.setAddonUpdates(kw["count"])
            addons_bridge.badgeChanged.emit()
        elif name == "mpq_rows":
            mpq_service.rebuild()
        elif name == "mpq_badge":
            app_bridge.setMpqUpdates(kw["count"])
            mpq_bridge.badgeChanged.emit()
        elif name == "restart":
            restart_app(app_bridge, tr("EqUpdater is restarting…"))
        elif name in ("nav_badges", "game_dir_changed"):
            for feature, service in (("mods", mods_service), ("mpq", mpq_service)):
                if client.has(feature):
                    service.rebuild()
            addons_service.rebuild()
            voice_bridge.refresh()
            if name == "game_dir_changed":
                launch_bridge.refresh()
        elif name == "btn":
            launch_bridge.setMode(kw["mode"], kw.get("label", ""))
        elif name == "busy":
            app_bridge.setBusy(kw["on"] and kw.get("label") != "PLAY")
        elif name == "progress":
            app_bridge.setProgress(kw["done"], kw["total"], kw["label"])
        elif name == "update_all":
            app_bridge.busyChanged.emit()           # the footer arrow becomes a spinner
        elif name == "diag_changed":
            diag_bridge.refresh_from_disk()
        elif name == "launch_menu":
            launch_bridge.reload_options()
        elif name == "show_page":
            app_bridge.tab = kw["page"].lower()
        elif name == "minimize":
            app_bridge.minimizeRequested.emit()
        elif name == "close_window":
            voice_service.watch()            # the game is up: its last chance to get EqVoice from here
            app.quit()                       # "Close launcher after starting game": presence goes on in the background
        elif name == "status_error":
            app_bridge.setStatus(kw["text"], True, kw.get("page", ""))
    app_bridge.update_all_hook = lambda: host._update_all()
    app_bridge.update_all_state = lambda: (host._update_all_running, True)

    def check_updates():
        if client.has("mods"):
            mods_service.refresh()
        addons_service.verify(True)
        voice_service.check(force=True)

        def look():
            if tasks.running("mods:refresh") or host._addons_busy:
                return QTimer.singleShot(200, look)
            app_bridge.setChecking(False)
            if not app_bridge.updateAllCount and not app_bridge.statusIsError:
                app_bridge.setStatus(tr("Everything up to date!"), False)
        QTimer.singleShot(200, look)
    app_bridge.check_updates_hook = check_updates

    def update_all_failed():
        from ..config import load_config
        return bool(getattr(host, "_addon_errors", None)) or any(
            isinstance(r, dict) and r.get("error") for r in (load_config().get("mods") or {}).values())
    app_bridge.update_all_failed_hook = update_all_failed
    holder["handler"] = on_event
    if os.environ.get("EQU3_FAKE_ADDONS"):
        from .testing import fake_addon_status
        import time as _t
        host._addons_status = fake_addon_status(int(os.environ["EQU3_FAKE_ADDONS"]))
        host._addons_verified_ts = _t.time() + 3600      # the TTL keeps verify from rescanning
    if data and client is clients.CLASSIC:           # (any other client's are in its own folder already)
        from .. import diagnostics as _dg
        host._diag_store_obj = _dg.Store(os.path.join(data, "diagnostics"))
    general_service = GeneralService(host, settings, tasks)
    general_bridge = ops_bridge.GeneralBridge(general_service, app_bridge, skin_bridge)
    general_bridge.on_discord_changed = discord.poke
    general_bridge.discord = discord
    discord.on_state = general_bridge.discordStateChanged.emit        # (from the sharing thread: Qt queues it)
    uninstalling = {}
    _offer_uninstall(general_bridge, dialog_bridge, app, data or core_settings.data_dir(), uninstalling)
    tweaks_bridge.on_applied = lambda: host._offer_language_restart()
    setup_service = SetupService(host, tasks, general_service.change_game_dir)
    setup_bridge = ops_bridge.SetupBridge(setup_service, app_bridge)
    custom_service = CustomSourceService(host, tasks)
    custom_bridge = ops_bridge.CustomBridge(custom_service, host)
    custom_bridge.install_program = voice_service.click
    diag_service = DiagnosticsService(host, tasks)
    diag_bridge = ops_bridge.DiagnosticsBridge(diag_service, host, app_bridge)
    launch_service = LaunchService(settings)
    launch_bridge = bridge.LaunchBridge(launch_service, tasks, app_bridge, host)

    from ..core import gamewatch
    update_service = ClientUpdateService(lambda: settings.get("game_dir") or "", data or core_settings.data_dir())

    def confirm_replace(files):
        return host._ask_yes_no(tr("Replace changed files?"),
                                tr("These files are not an earlier official copy, so they may hold your own changes. They will be replaced, and a copy of each is kept.\n\n{files}",
                                   files="\n".join(files[:12])))
    update_bridge = ClientUpdateBridge(update_service, tasks, confirm_replace, gamewatch.game_running)

    splash_bridge = bridge.SplashBridge(settings, tasks, gamewatch.game_running)

    from ..core.cloudsync_service import CloudSyncService
    from .cloudsync_bridge import CloudSyncBridge, pref_setter
    cloud_service = CloudSyncService(
        host, tasks, settings, account_service,
        backend.call if accounts_url and backend and client.has("cloud_sync") else None,
        skins=lambda: manager.skins, set_pref=pref_setter(settings_bridge, general_bridge, chat_bridge, splash_bridge, mpq_bridge),
        change_tweaks=tweaks_bridge.change, app_version=bridge.APP_VERSION_V3, dialog_open=lambda: dialog_bridge.open)
    cloud_bridge = CloudSyncBridge(cloud_service)
    account_bridge.changed.connect(cloud_bridge.changed)

    def before_play():
        if client.has("splash") and splash_bridge.on:
            splash_bridge.sync()
        if client.has("client_update"):
            update_bridge.autoCheck()
    launch_bridge.before_play = before_play
    if client.has("splash") and splash_bridge.on:
        splash_bridge.sync()

    def busy():
        """Is EqUpdater writing to a game folder, or starting the game? (Looking at one is not a reason to wait.)"""
        return bool(host._running or host._addons_installing or host._btn_mode == "busy" or host._update_all_running
                    or host._mpq_busy or setup_service.extracting or splash_bridge.busy or tweaks_bridge.busy
                    or update_service.state == INSTALLING or cloud_service.busy or custom_service.busy
                    or any(v["busy"] for v in general_service.quick.values()))
    client_bridge = ClientBridge(settings, data or core_settings.data_dir(), busy,
                                 lambda title, body: dialog_bridge.ask("info", title, body),
                                 lambda title, body, action: dialog_bridge.ask("ok_cancel", title, body, action),
                                 lambda text: restart_app(app_bridge, text))

    gd = settings.get("game_dir") or ""
    if gd and os.path.isdir(gd):
        app_bridge.setStatus(gd, False)
    else:
        app_bridge.setStatus("No game folder found", True)

    engine = QQmlApplicationEngine()
    engine.addImportPath(QML_DIR)
    from .picture_cache import PictureCache
    pictures = PictureCache(data or core_settings.data_dir())
    engine.setNetworkAccessManagerFactory(pictures)
    ctx = engine.rootContext()
    for name, obj in (("app", app_bridge), ("skin", skin_bridge),
                      ("settings", settings_bridge), ("news", news_bridge),
                      ("tweaks", tweaks_bridge), ("launch", launch_bridge), ("clientUpdate", update_bridge), ("splash", splash_bridge),
                      ("mods", mods_bridge), ("addons", addons_bridge), ("mpq", mpq_bridge), ("general", general_bridge), ("diag", diag_bridge), ("server", server_bridge), ("account", account_bridge), ("social", social_bridge), ("chat", chat_bridge), ("setup", setup_bridge), ("customSrc", custom_bridge), ("cloudSync", cloud_bridge),
                      ("gameClient", client_bridge), ("dialog", dialog_bridge), ("voice", voice_bridge)):
        ctx.setContextProperty(name, obj)
    marks["client"] = client.id
    marks["objects_ready_ms"] = round((time.perf_counter() - _T0) * 1000)

    voice_bridge.refresh()
    voice_service.check()
    parts = dict(voice=voice_bridge, voice_service=voice_service, pictures=pictures, game_client=client_bridge, cloud_sync=cloud_bridge, cloud_service=cloud_service, uninstalling=uninstalling, discord=discord, social_store=social_store, server_cache=server_cache, account=account_bridge, account_service=account_service, social=social_bridge, social_service=social_service, chat=chat_bridge, chat_service=chat_service, presence_service=presence_service, friend_book=friend_book, realm_list=realm_list, server=server_bridge, server_feed=server_feed, setup=setup_bridge, setup_service=setup_service, custom=custom_bridge, custom_service=custom_service, diag=diag_bridge, diag_service=diag_service, general=general_bridge, general_service=general_service, mpq=mpq_bridge, mpq_service=mpq_service, addons=addons_bridge, addons_service=addons_service,
                 mods=mods_bridge, mods_service=mods_service, host=host,
                 dialog=dialog_bridge, tweaks=tweaks_bridge, settings=settings, tasks=tasks, news=news_bridge,
                 launch=launch_bridge, client_update=update_bridge, app=app_bridge, skin=skin_bridge,
                 settings_bridge=settings_bridge, marks=marks, fetcher=fetcher,
                 dispatcher=dispatcher, manager=manager, cache=news_cache)
    return app, engine, parts


def _offer_uninstall(general, dialog, app, data_dir, state, folder=None):
    """The bin in Settings: ask, make sure the background process has left, then remove the program once we have quit."""
    from .. import installer3 as inst
    folder = inst.installed_here() if folder is None else folder
    general.can_uninstall = bool(folder)

    def uninstall():
        if not dialog.ask("yes_no", tr("Uninstall EqUpdater"),
                          tr("Remove EqUpdater from this computer?\n\nYour settings and your game files are kept.")):
            return
        if not inst.wait_for_background(data_dir):
            dialog.ask("info", tr("Uninstall EqUpdater"),
                       tr("EqUpdater is still working in the background. Try again in a few seconds."))
            return
        try:
            inst.uninstall(folder, defer=inst.deferred_delete)
        except inst.InstallError as e:
            dialog.ask("info", tr("Uninstall EqUpdater"), str(e))
            return
        state["done"] = True                 # closing must not start the background process again
        app.quit()
    general.on_uninstall = uninstall


def first_run_setup(p):
    """First run: the language, then "find your game" (which never downloads)."""
    if p["general"].promptLanguageIfNeeded():
        p["general"].afterLanguage = lambda: first_run_setup(p)
        return
    gd = p["settings"].get("game_dir") or ""
    if (not os.path.isfile(gamepaths.game_path(gd, clients.active().exe)) and not p["settings"].get("setup_seen")
            and not os.environ.get("EQU3_NO_SETUP")):
        p["setup"].open()


def start_optional_services(p):
    """The footer chip, the friends sidebar and the account: each is optional, and none may stop
    the launcher (or the others) from starting, whatever goes wrong inside it."""
    from ..core.logsink import log
    for name, start in (("server status", p["server"].start), ("friends", p["social"].start),
                        ("account", p["account"].restore), ("Discord status", lambda: p["discord"].start())):
        try:
            start()
        except Exception as e:                                          # noqa: BLE001
            log(f"{name} could not start: {e}", "dim")


def check_for_launcher_update(p):
    """Look (on a worker) for a newer EqUpdater. The footer then shows a link; the question is asked once every time
    the launcher is opened, and never on top of the first-run windows."""
    from ..core import update_check

    def done(version):
        p["app"].setUpdateVersion(version)
        if (not version or p.get("update_asked") == version or p["setup"].isOpen
                or p["general"].promptLanguageIfNeeded()):
            return
        p["update_asked"] = version                  # in memory: asked again at the next launch, not at the 6-hour look
        if p["dialog"].ask("yes_no", tr("Update available"),
                           tr("EqUpdater v{version} is available. You have v{current}.\n\nDownload it now? Your "
                              "settings and account are kept.", version=version, current=p["app"].version)):
            p["app"].downloadUpdate()
    p["tasks"].submit("launcher:update", update_check.newer_version, on_done=done)


_restart = {"wanted": False, "text": "", "old": None}
COVER_MS = 220                      # the cover is in place before anything ends (Style.move, and a frame to draw it)
HANDOVER_S = 8                      # the longest our covered window waits for the next one


def restart_app(shell, text):
    """Close this EqUpdater and start a fresh one (asked in the new language by ``_offer_language_restart``, never forced; or
    the player chose the other game client), under a plain cover that says ``text``. ``run`` starts it once everything is saved and
    the lock is free: started before that, the new window could give up waiting for a slow goodbye and say that EqUpdater is
    already running."""
    _restart.update(wanted=True, text=text)
    shell.cover(text)
    # exit, not quit: quit closes the window, and ours stays up (covered) until the next one is there
    QTimer.singleShot(COVER_MS if shell.motion else 0, lambda: QGuiApplication.exit(0))


def start_again(note=""):
    """The fresh EqUpdater, as a process. False when the system would not start it (the player is told). ``note``: see hand_over."""
    import subprocess
    from .. import platforms
    cmd = (platforms.self_command("") if platforms.frozen()          # an AppImage is started as the AppImage
           else [sys.executable, "-m", "equpdater.qtui"])
    how = platforms.windowless_popen_kwargs()
    how.pop("startupinfo", None)                 # it says "start hidden", which Windows would apply to the new EqUpdater's own window
    env = platforms.child_env()
    if note:
        env["EQU3_HANDOVER"] = note
    try:
        home = os.path.expanduser("~") if platforms.frozen() else os.path.dirname(os.path.dirname(os.path.dirname(QML_DIR)))      # (the source: where -m finds it)
        return subprocess.Popen(cmd, cwd=home, env=env, **how)
    except OSError as exc:
        from ..core.logsink import log
        log(f"Could not restart: {exc}", "err")
        from ..core import single
        single.tell_user(tr("EqUpdater could not start again. Please open it yourself."))
        return False


def hand_over(data):
    """Start the fresh EqUpdater (everything is saved and the lock is free) and leave our covered window where it is until the new
    one is on screen, so the player never looks at a gap. A note says where the window is; the new EqUpdater deletes it with its
    first frame. We handle no events meanwhile: a timer of ours could write to files that are no longer ours."""
    old, _restart["old"] = _restart["old"], None
    note = os.path.join(data, "handover.json")
    try:
        with open(note, "w", encoding="utf-8") as f:
            json.dump(_place(old[-1]) if old else {}, f)
    except OSError:
        note = ""
    new = start_again(note)
    end = time.monotonic() + HANDOVER_S
    while new and note and os.path.exists(note) and new.poll() is None and time.monotonic() < end:
        time.sleep(0.02)
    if note:
        try:
            os.remove(note)
        except OSError:
            pass


def _place(win) -> dict:
    from PySide6.QtGui import QWindow
    return {"x": win.x(), "y": win.y(), "width": win.width(), "height": win.height(),
            "maximized": win.visibility() == QWindow.Visibility.Maximized, "text": _restart["text"]}


def arrive(engine, shell):
    """The other end of hand_over: open where the last window was, under the same cover. Returns what to do with the first frame."""
    note = os.environ.pop("EQU3_HANDOVER", "")
    if not note:
        return lambda: None
    try:
        with open(note, encoding="utf-8") as f:
            was = json.load(f)
        x, y, w, h = (int(was[k]) for k in ("x", "y", "width", "height"))
    except (OSError, ValueError, KeyError, TypeError):
        was = None
    if was:
        from PySide6.QtCore import QPoint
        from PySide6.QtGui import QWindow
        props = {"width": w, "height": h}
        if any(s.availableGeometry().contains(QPoint(x + w // 2, y + 20)) for s in QGuiApplication.screens()):
            props.update(x=x, y=y)                       # (the screen it was on may be gone)
        if was.get("maximized"):
            props = {"visibility": QWindow.Visibility.Maximized.value}
        engine.setInitialProperties(props)
        shell.cover(str(was.get("text") or ""))

    def shown():
        try:
            os.remove(note)
        except OSError:
            pass
        shell.uncover()
    return shown


def _qt_message(mode, context, message):
    """Qt's own warnings and errors go into the session log (and so into the
    support ZIP); a flood of the same line is cut short."""
    from ..core.logsink import log
    from PySide6.QtCore import QtMsgType
    if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
        if "font directory" in message or "no longer ships fonts" in message:
            return
        _qt_message.seen = getattr(_qt_message, "seen", {})
        n = _qt_message.seen[message] = _qt_message.seen.get(message, 0) + 1
        if mode == QtMsgType.QtFatalMsg and sys.stderr:    # Qt aborts next: the session log dies with us
            print("Qt: " + message.strip(), file=sys.stderr, flush=True)
        if n <= 3:
            log("Qt: " + message.strip()[:400], "err" if mode != QtMsgType.QtWarningMsg else "dim")


def run(argv=None) -> int:
    from ..core import crashlog, single
    from ..core import settings as _cs
    data = os.environ.get("EQU3_DATA_DIR") or _cs.data_dir()
    lock = single.SingleInstance(data)
    if not os.environ.get("EQU3_ALLOW_MULTI") and not lock.acquire():
        single.tell_user()
        return 3
    if os.name == "nt":
        try:                                    # taskbar grouping apart from 2.x
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("eqomdx.EqUpdater.3")
        except Exception:                       # noqa: BLE001
            pass
    from .bridge import APP_VERSION_V3
    crashlog.install(os.path.join(data, "logs"), APP_VERSION_V3)
    try:
        return _run(argv)
    finally:
        crashlog.clean_exit()
        lock.release()
        if _restart["wanted"]:
            _restart["wanted"] = False
            hand_over(data)


def _run(argv=None) -> int:
    from PySide6.QtCore import qInstallMessageHandler
    qInstallMessageHandler(_qt_message)
    app, engine, p = build(argv)
    marks = p["marks"]
    arrived = arrive(engine, p["app"])
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Main.qml")))
    if not engine.rootObjects():
        print("EqUpdater: the interface could not be loaded", file=sys.stderr)
        return 1
    win = engine.rootObjects()[0]
    marks["qml_loaded_ms"] = round((time.perf_counter() - _T0) * 1000)

    def first_frame():
        if "first_frame_ms" not in marks:
            marks["first_frame_ms"] = round((time.perf_counter() - _T0) * 1000)
            win.frameSwapped.disconnect(first_frame)
            QTimer.singleShot(0, interactive)
    win.frameSwapped.connect(first_frame)

    def interactive():
        # Cached news is already in the models (they sync in the constructor);
        # slow work starts only now, after the first frame.
        marks["interactive_ms"] = round((time.perf_counter() - _T0) * 1000)
        marks["epoch_interactive"] = time.time()    # for cross-process timing
        arrived()
        p["news"].start()
        start_optional_services(p)
        p["launch"].refresh()
        # one-time, version-gated migrations (the 1.3 re-patch for installs that
        # predate it), off the UI thread and after the first frame
        p["tasks"].submit("startup:migrations", p["host"]._new_version_installed)
        first_run_setup(p)
        check_for_launcher_update(p)
        # game client updates: now, then whenever the files change (another launcher) or the manifest is due
        client = clients.active()
        if client.has("display"):
            from ..core import display_compat
            p["tasks"].submit("startup:displays", display_compat.devices)     # PLAY then finds the monitor modes already read
        if client.has("client_update"):
            p["client_update"].autoCheck()
            watch = QTimer(app)
            watch.timeout.connect(p["client_update"].autoCheck)
            watch.start(30_000)
        from ..core import update_check
        again = QTimer(app)
        again.timeout.connect(lambda: check_for_launcher_update(p))
        again.start(update_check.RECHECK_MS)
        if os.environ.get("EQU3_OPEN"):             # QA/docs: show a panel
            QTimer.singleShot(800, lambda: p["app"].debugAction.emit(os.environ["EQU3_OPEN"]))
        out = os.environ.get("EQU3_MARKS")
        if out:
            with open(out, "w") as f:
                json.dump(marks, f)
    p["app"].on_window_shown = lambda: marks.setdefault(
        "window_shown_ms", round((time.perf_counter() - _T0) * 1000))

    shot = os.environ.get("EQU3_SCREENSHOT")
    if shot:
        # "path.png" after EQU3_SHOT_AFTER_MS (default 2500): QA and docs.
        QTimer.singleShot(int(os.environ.get("EQU3_SHOT_AFTER_MS", "2500")),
                          lambda: p["app"].screenshotRequested.emit(shot))
    if os.environ.get("EQU3_EXIT_AFTER_MS"):
        QTimer.singleShot(int(os.environ["EQU3_EXIT_AFTER_MS"]), app.quit)
    code = app.exec()
    for key in ("settings", "cache", "social_store", "server_cache"):
        p[key].flush()
    p["tasks"].shutdown()
    _hand_presence_to_the_background(p)
    if _restart["wanted"]:
        _restart["old"] = (p, engine, app, win)          # (kept alive, so the window stays on screen: hand_over)
    return code


def _hand_presence_to_the_background(p):
    """The window is closed. If the game is still running and a player is signed in or shares their Discord status, a
    small background process carries on until the game closes (core/presence_daemon.py); otherwise nothing is left."""
    try:
        if (p.get("uninstalling") or {}).get("done"):
            if p.get("discord") is not None:
                p["discord"].stop()
            return
        if p.get("discord") is not None:
            p["discord"].stop()                          # the background process opens its own once we have gone
        if _restart["wanted"]:                           # the next window is seconds away and takes the connection over itself
            if hasattr(p["presence_service"].provider, "ensure_link"):
                p["presence_service"].provider.ensure_link(False)
            return
        from ..core import presence_daemon
        data = os.environ.get("EQU3_DATA_DIR") or core_settings.data_dir()
        prov = p["presence_service"].provider
        started = presence_daemon.handoff(data, p["settings"], p["account_service"])
        if started and p["account_service"].state == "signed_in":
            presence_daemon.wait_connected(data)          # its connection replaces ours: friends see no gap
        if hasattr(prov, "ensure_link"):
            prov.ensure_link(False)                       # then this process's own connection ends (already replaced, or the daemon is slow)
    except Exception:                                     # noqa: BLE001 - closing must never fail because of presence
        pass


if __name__ == "__main__":
    sys.exit(run())
