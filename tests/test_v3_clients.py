"""The two game clients (core/clients.py, core/forever.py): which is in use, what each may do, and that neither ever touches
the other's records or game folder."""
import json
import os
import re
import sys
import unittest
from unittest import mock

from equpdater import config, i18n, platforms
from equpdater.core import addons as A, addons_ops, addons_service, client_classic, clients, forever, gamewatch, shared_prefs
from equpdater.core import settings as S
from equpdater.core.launch import LaunchService
from equpdater.core.ops_host import AutoDialogs, OpsHost
from equpdater.core.settings_service import GeneralService
from equpdater.core.setup_service import SetupService
from equpdater.core.tasks import TaskManager
from equpdater.core.tweaks_service import TweaksService
from tests.clients_env import CLASSIC_CONFIG, TwoClients, addon_zip, fake_connector, forever_install, tree, write

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QML = os.path.join(ROOT, "equpdater", "qtui", "qml")
GIT = "https://github.com/someone/Bagger"


class Case(TwoClients, unittest.TestCase):
    def setUp(self):
        self.make_clients()
        self.addCleanup(i18n.set_language, "enUS")
        for p in (mock.patch.dict(os.environ, {"EQUPDATER_NO_DEFENDER_PROMPT": "1", "EQUPDATER_NO_MIGRATION_PROMPT": "1",
                                               "APPDATA": os.path.join(self.box, "appdata"),
                                               "XDG_CONFIG_HOME": os.path.join(self.box, "appdata")}),
                  mock.patch.object(forever, "_common_places", lambda: [])):
            p.start()
            self.addCleanup(p.stop)

    def use(self, client):
        """Start a "run" with this client: what qtui.main.build does, without Qt."""
        clients.activate(self.data, client.id)
        self.settings = S.open_settings(self.data)
        self.events, self.dialogs = [], AutoDialogs(yes=True)
        self.host = clients.active().ops.host_class()(
            self.settings, events=lambda n, **kw: self.events.append((n, kw)), dialogs=self.dialogs)
        self.general = GeneralService(self.host, self.settings, TaskManager(1))
        return self.host

    def finish(self, what=lambda h: not h._addons_busy):
        import time
        end = time.time() + 20
        while time.time() < end and not what(self.host):
            time.sleep(0.01)
        self.assertTrue(what(self.host), "still busy")

    def statuses(self):
        return [kw["text"] for n, kw in self.events if n == "status_error"]


class TestTheRegistry(unittest.TestCase):
    def test_every_client_answers_the_same_questions(self):
        for name in ("STATE_NAMES", "FOLDER_EXAMPLE", "find_installs", "inspect_folder", "game_folder", "recognises",
                     "claimed_folder", "launch_options", "in_use", "host_class"):
            for c in clients.ALL:
                self.assertTrue(hasattr(c.ops, name), f"{c.id} has no {name}")
        self.assertEqual({c.id for c in clients.ALL}, {"classic", "forever"})
        self.assertEqual([c.label for c in clients.ALL], ["1.12", "Forever"])

    def test_a_feature_that_does_not_exist_is_an_error_not_a_hidden_page(self):
        with self.assertRaises(KeyError):
            clients.CLASSIC.has("mod")
        with self.assertRaises(ValueError):
            clients.ClientProfile("x", "x", "x", frozenset({"modz"}), lambda: None)

    def test_a_profile_cannot_be_changed(self):
        with self.assertRaises(Exception):
            clients.CLASSIC.id = "other"

    def test_1_12_has_everything_and_forever_none_of_what_only_fits_1_12(self):
        self.assertEqual(clients.CLASSIC.features, clients.FEATURES)
        self.assertEqual(clients.FOREVER.features, frozenset({"tweaks"}))

    def test_the_interface_asks_only_for_features_that_exist(self):
        asked = set()
        for d, _dirs, files in os.walk(QML):
            for n in files:
                if n.endswith(".qml"):
                    with open(os.path.join(d, n), encoding="utf-8") as f:
                        text = f.read()
                    asked |= set(re.findall(r'gameClient\.has\("(\w+)"\)', text)) | set(re.findall(r'needs: "(\w+)"', text))
        self.assertTrue({"mods", "mpq", "tweaks", "cloud_sync", "diagnostics"} <= asked)
        self.assertEqual(asked - clients.FEATURES, set())

    def test_no_service_or_page_asks_which_client_it_is(self):
        """Capabilities, not names. The two modules that define the clients, and the one that knows whose file two shared
        preferences live in, may."""
        may = {"clients.py", "forever.py", "client_classic.py", "shared_prefs.py", "settings.py", "main.py"}
        for base in ("core", "qtui"):
            for d, _dirs, files in os.walk(os.path.join(ROOT, "equpdater", base)):
                for n in files:
                    if n.endswith((".py", ".qml")) and n not in may:
                        with open(os.path.join(d, n), encoding="utf-8") as f:
                            text = f.read()
                        self.assertNotRegex(text, r"clients\.FOREVER|clients\.CLASSIC|gameClient\.current\s*[=!]=", n)


class TestWhichClientAndWhere(Case):
    def test_an_install_from_before_the_switch_is_1_12_with_the_paths_it_always_had(self):
        before = config.BACKUP_DIR, config.STATE_DIR
        self.assertIs(clients.activate(self.data), clients.CLASSIC)
        self.assertEqual(config.CONFIG_FILE, os.path.join(self.data, "config.json"))
        self.assertEqual((config.BACKUP_DIR, config.STATE_DIR), before)

    def test_without_a_data_folder_override_1_12_keeps_configs_own_paths(self):
        config.CONFIG_FILE = os.path.join(self.box, "as-it-was.json")
        with mock.patch.object(clients.branding, "app_data_dir", lambda: os.path.join(self.box, "real")):
            clients.activate()
            self.assertEqual(config.CONFIG_FILE, os.path.join(self.box, "as-it-was.json"))
            clients.activate(client_id="forever")
        self.assertEqual(config.CONFIG_FILE, os.path.join(self.box, "real", "v3", "clients", "forever", "config.json"))
        self.assertEqual(clients.config_file(clients.CLASSIC), os.path.join(self.box, "as-it-was.json"))

    def test_the_saved_choice_decides_and_every_path_moves_together(self):
        self.use(clients.CLASSIC)
        self.settings.set(clients.SETTING, "forever")
        self.settings.flush()
        self.assertIs(clients.activate(self.data), clients.FOREVER)
        own = os.path.join(self.data, "clients", "forever")
        for path in (config.CONFIG_FILE, config.BACKUP_DIR, config.STATE_DIR):
            self.assertEqual(os.path.commonpath([own, path]), own)

    def test_a_choice_that_is_not_known_or_not_readable_is_1_12(self):
        for text in ('{"active_client": "retail"}', '{"active_client": ["forever"]}', "[]", "{half"):
            write(os.path.join(self.data, "settings.json"), text)
            self.assertIs(clients.activate(self.data), clients.CLASSIC, text)

    def test_the_background_process_reports_on_the_client_it_was_started_for(self):
        from equpdater.core import presence_daemon as D
        clients.activate(self.data, "forever")
        started = []
        with mock.patch.object(D, "daemon_running", lambda d: False):
            D.spawn(self.data, popen=lambda cmd, **kw: started.append(kw["env"]))
        self.assertEqual(started[0][clients.ENV], "forever")
        with mock.patch.dict(os.environ, {"EQU3_DATA_DIR": self.data, clients.ENV: "forever"}), \
                mock.patch.object(D, "run", lambda d: (d, clients.active().id)):
            self.assertEqual(D.main(), (self.data, "forever"))


class TestSettings(Case):
    def test_what_describes_an_install_is_kept_apart(self):
        self.use(clients.CLASSIC)
        self.settings.set("custom_splash", True)
        self.settings.set("setup_seen", True)
        self.use(clients.FOREVER)
        self.assertEqual(self.settings.get("game_dir"), "")
        self.assertFalse(self.settings.get("custom_splash"))
        self.assertFalse(self.settings.get("setup_seen"))
        self.settings.set("game_dir", self.forever)
        self.settings.set("launch_default", "x")
        self.settings.flush()
        self.assertEqual(self.settings.data["game_dir"], self.classic)          # the shared file still says 1.12's
        self.use(clients.CLASSIC)
        self.assertEqual(self.settings.get("game_dir"), self.classic)
        self.assertEqual(self.settings.get("launch_default"), "WoW.exe")

    def test_what_belongs_to_the_player_is_shared(self):
        self.use(clients.FOREVER)
        self.assertEqual(self.settings.get("skin"), "turtle-wow")
        self.settings.set("skin", "bubbles")
        self.settings.set("font_override", "arial")
        self.settings.flush()
        self.use(clients.CLASSIC)
        self.assertEqual((self.settings.get("skin"), self.settings.get("font_override")), ("bubbles", "arial"))

    def test_a_first_start_with_forever_chosen_imports_the_2x_settings_not_forevers(self):
        os.remove(os.path.join(self.data, "settings.json"))
        write(self.forever_config, json.dumps({"out_dir": self.forever}))
        self.use(clients.FOREVER)
        self.assertEqual(self.settings.data["game_dir"], self.classic)
        self.assertEqual(self.settings.get("game_dir"), self.forever)

    def test_language_and_after_play_are_one_choice_for_both_and_forever_never_writes_the_1_12_file(self):
        before = tree(self.data)["config.json"]
        self.use(clients.FOREVER)
        tweaks = TweaksService(self.settings, TaskManager(1), patch=self.fail, wtf=self.fail)
        self.assertEqual((shared_prefs.locale(self.settings), self.general.after_launch()), ("deDE", "minimize"))
        self.assertTrue(tweaks.set_language("ruRU"))
        self.general.set_after_launch("close")
        self.settings.flush()
        self.assertEqual((shared_prefs.locale(self.settings), self.general.after_launch()), ("ruRU", "close"))
        self.assertEqual(tree(self.data)["config.json"], before)
        self.assertNotIn("tweaks", config.load_config())
        self.use(clients.CLASSIC)                                         # the player sees the same choices there
        self.assertEqual((shared_prefs.locale(self.settings), self.general.after_launch()), ("ruRU", "close"))
        from equpdater.core import cloudsync, cloudsync_service           # and the cloud copy says what is shown
        read = cloudsync.read_prefs(config.load_config(), cloudsync_service._own_settings(self.settings))
        self.assertEqual(read["after_game_start"], "close")
        self.general.set_after_launch("keep")                             # chosen in 1.12: its own record holds it again
        self.general.choose_language("esES")
        self.assertEqual((self.settings.get("ui_locale"), self.settings.get("after_game_start")), ("", ""))
        self.assertEqual((config.load_config()["tweaks"]["locale"], config.load_config()["after_game_start"]), ("esES", "keep"))


class TestFindingForever(Case):
    def test_the_root_and_the_game_folder_mean_the_same_install(self):
        for picked in (self.root, self.forever, self.root + os.sep):
            self.assertEqual(forever.game_folder(picked), self.forever)
        self.assertEqual(forever.inspect_folder(self.root).as_dict()["state"], "complete")

    def test_a_folder_without_the_marker_or_the_program_is_not_one(self):
        os.remove(os.path.join(self.root, ".octo-forever"))
        self.assertEqual(forever.game_folder(self.root), "")
        self.assertEqual(forever.game_folder(self.forever), "")
        self.assertFalse(forever.inspect_folder(self.forever).usable)
        self.assertEqual(forever.game_folder(self.classic), "")
        self.assertEqual(forever.game_folder(""), "")

    def test_octolaunchers_notes_name_the_folder_and_only_a_plain_name_is_believed(self):
        named = forever_install(os.path.join(self.box, "Elsewhere"), "_other_")
        notes = os.path.join(self.box, "appdata", "octo-launcher", "forever-beta.json")
        with mock.patch.object(forever.octolauncher, "settings_path",
                               lambda: os.path.join(os.path.dirname(notes), "settings.json")):
            self.assertEqual(forever.launcher_state(), {})
            write(notes, json.dumps({"installDir": os.path.dirname(named), "gameFolder": "_other_", "secret": "not read"}))
            self.assertEqual(set(forever.launcher_state()), {"installDir", "gameFolder"})
            self.assertEqual([c.path for c in self.found()], [named])
            for bad in ("..", ".", "a/b", "a\\b", "", 7, None):
                write(notes, json.dumps({"installDir": os.path.dirname(named), "gameFolder": bad}))
                self.assertEqual(forever.launcher_state()["gameFolder"], "_forever_", bad)
            for junk in ("[]", "{half", '{"installDir": 5}'):
                write(notes, junk)
                self.assertEqual(forever.launcher_state(), {}, junk)

    def found(self, **kw):
        self.use(clients.FOREVER)
        return forever.find_installs(**kw)

    def test_the_setup_window_makes_the_game_folder_of_a_picked_root_the_folder(self):
        self.use(clients.FOREVER)
        setup = SetupService(self.host, TaskManager(1), self.general.change_game_dir)
        self.assertEqual(setup.use(self.root), "")
        self.assertEqual(self.settings.get("game_dir"), self.forever)
        self.assertNotEqual(setup.use(self.classic), "")
        self.assertEqual(self.settings.get("game_dir"), self.forever)


class TestFoldersNeverOverlap(Case):
    def test_112_does_not_take_a_forever_install_for_its_own(self):
        """Forever's program is Wow.exe, which Windows cannot tell from WoW.exe. Nothing is set up in either client."""
        root = os.path.dirname(self.forever)
        for path in (self.forever, root):
            self.assertFalse(client_classic.recognises(path), path)
            self.assertEqual(client_classic.inspect_folder(path).state, "incomplete", path)
        self.use(clients.CLASSIC)
        self.settings.set("game_dir", "")
        cfg = config.load_config()
        cfg.pop("out_dir", None)
        config.save_config(cfg)
        self.assertIs(clients.owner_of(self.forever), clients.FOREVER)

    def test_forever_refuses_1_12s_folder_and_everything_around_or_inside_it(self):
        inside = forever_install(os.path.join(self.classic, "Forever"))
        around = os.path.join(self.box, "Around")
        forever_install(around)
        config_1_12 = json.dumps({"out_dir": os.path.join(around, "OctoWoW")})
        self.use(clients.FOREVER)
        self.assertNotEqual(self.general.change_game_dir(self.classic), "")
        self.assertIn("1.12", self.general.change_game_dir(inside))
        write(os.path.join(self.data, "config.json"), config_1_12)
        os.makedirs(os.path.join(around, "OctoWoW"))
        self.assertIn("1.12", self.general.change_game_dir(around))
        self.assertEqual(self.settings.get("game_dir"), "")

    def test_1_12_refuses_forevers_folder_and_everything_around_or_inside_it(self):
        self.use(clients.FOREVER)
        self.assertEqual(self.general.change_game_dir(self.root), "")
        self.use(clients.CLASSIC)
        for path in (self.root, self.forever, os.path.join(self.root, "_piece"), os.path.join(self.box, "Games")):
            self.assertIn("Forever", self.general.change_game_dir(path), path)
        self.assertEqual(self.settings.get("game_dir"), self.classic)

    def test_1_12_refuses_a_forever_install_nobody_has_chosen_yet(self):
        self.use(clients.CLASSIC)
        for path in (self.root, self.forever, os.path.join(self.forever, "Interface")):
            self.assertIn("Forever", self.general.change_game_dir(path), path)

    def test_a_link_to_the_other_folder_is_the_other_folder(self):
        link = os.path.join(self.box, "link")
        try:
            os.symlink(self.forever, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt":
                raise
            import subprocess                                    # a junction needs no special right
            subprocess.run(["cmd", "/c", "mklink", "/J", link, self.forever], check=True, capture_output=True)
        self.use(clients.FOREVER)
        self.general.change_game_dir(self.root)
        self.use(clients.CLASSIC)
        self.assertIn("Forever", self.general.change_game_dir(link))

    def test_neighbours_with_similar_names_are_two_folders(self):
        self.assertFalse(clients.overlaps(os.path.join(self.box, "WoW"), os.path.join(self.box, "WoW2")))
        self.assertTrue(clients.overlaps(self.box, self.box + os.sep))
        self.use(clients.CLASSIC)
        other = os.path.join(self.box, "Games", "OctoWoW2")
        os.makedirs(other)
        self.assertEqual(self.general.change_game_dir(other), "")


@unittest.skipUnless(os.name == "nt", "this client is played on Windows only")
class TestPlay(Case):
    def play(self, script, **kw):
        self.use(clients.FOREVER)
        self.settings.set("game_dir", self.forever)
        self.spawn = fake_connector(script)
        shown = []
        self.dialogs.error = lambda title, body, **k: shown.append(body)
        real = forever.start
        with mock.patch.object(forever, "start", lambda game, log: real(game, log, spawn=self.spawn, **kw)), \
                mock.patch.object(OpsHost, "_after_game_starts", lambda h, proc, folder: self.events.append(("after", folder))), \
                mock.patch.object(self.host, "after", lambda ms, fn, *a: ms == 0 and fn(*a)):
            self.host._launch_game()
            self.finish(lambda h: shown or any(n == "after" for n, _ in self.events))
        return shown

    def test_play_asks_the_connector_and_never_starts_the_game_itself(self):
        self.assertEqual(self.play("import os; print('svptr: started Wow.exe (process 42)', os.getcwd())"), [])
        (argv, kw), = self.spawn.calls
        piece = os.path.join(self.root, "_piece")
        self.assertEqual(argv, [os.path.join(piece, "svptr-install.exe"), "launch", self.forever])
        self.assertEqual(kw["cwd"], piece)
        self.assertNotIn("Wow.exe", " ".join(argv))
        self.assertIn(("after", self.forever), self.events)
        with open(os.path.join(self.data, "clients", "forever", "last-launch.log")) as f:
            self.assertIn("process 42", f.read())

    def test_a_refusal_is_shown_in_the_connectors_own_words(self):
        shown = self.play("import sys; print('svptr: checking'); print('svptr: REFUSED: the client is not the one this was made for'); sys.exit(3)")
        self.assertIn("the client is not the one this was made for", shown[0])
        self.assertNotIn(("after", self.forever), self.events)

    def test_a_connector_that_fails_without_a_word_is_still_a_failure(self):
        self.assertIn("exit code 7", self.play("import sys; sys.exit(7)")[0])

    def test_a_connector_that_hangs_is_given_up_on(self):
        self.assertIn("did not answer", self.play("import time; time.sleep(60)", timeout=0.5)[0])

    def test_play_is_off_with_a_reason_until_there_is_something_to_start(self):
        self.use(clients.FOREVER)
        self.host._refresh_ready_state()
        self.assertIn("OctoLauncher installs it", self.statuses()[-1])
        os.remove(os.path.join(self.root, "_piece", "svptr-install.exe"))
        self.settings.set("game_dir", self.forever)
        self.host._refresh_ready_state()
        self.assertIn("connector is missing", self.statuses()[-1])
        self.assertEqual(LaunchService(self.settings).options(), [])
        self.assertIsNone(self.host._launch_target(self.forever))

    def test_ready_when_everything_is_there(self):
        self.use(clients.FOREVER)
        self.settings.set("game_dir", self.forever)
        self.assertEqual(LaunchService(self.settings).target(), "WoW: Forever")
        self.host._refresh_ready_state()
        self.assertEqual(self.host._btn_mode, "play")


class TestPlayElsewhere(Case):
    def test_linux_is_told_plainly(self):
        self.use(clients.FOREVER)
        self.settings.set("game_dir", self.forever)
        with mock.patch.object(platforms, "WINDOWS", False), mock.patch.object(forever, "start", self.fail):
            self.assertIn("only be played on Windows", forever.play_problem(self.forever))
            self.assertEqual(LaunchService(self.settings).options(), [])
            self.host._launch_game()
        self.assertIn(("error", "Cannot start the game"), self.dialogs.asked)


class TestIsItRunning(Case):
    def test_each_client_looks_for_its_own_program(self):
        with mock.patch.object(gamewatch, "windows_process_in", lambda folder, exe: folder == self.forever and exe == "Wow.exe"), \
                mock.patch.object(platforms, "WINDOWS", True):
            clients.activate(self.data, "forever")
            self.assertTrue(gamewatch.game_running(self.forever))
            self.assertFalse(gamewatch.game_running(self.classic))
        clients.activate(self.data, "classic")
        with mock.patch("equpdater.core.tweaks.client_exe_locked", lambda d: d == self.classic):
            self.assertTrue(gamewatch.game_running(self.classic))
            self.assertFalse(gamewatch.game_running(self.forever))

    def test_a_running_program_is_ours_only_from_our_folder(self):
        paths = {1: (os.path.join(self.box, "other", "Wow.exe"), 0.0), 2: (os.path.join(self.forever, "Wow.exe"), 0.0), 3: None}
        for pids, expected in (([1], False), ([1, 2], True), ([3], False), ([], False)):
            with mock.patch.object(gamewatch, "_windows_game_pids", lambda exe="": pids), \
                    mock.patch.object(gamewatch, "_windows_started", paths.get):
                self.assertIs(gamewatch.windows_process_in(self.forever, "Wow.exe"), expected, pids)

    def test_a_program_the_system_will_not_place_is_ours_only_while_our_file_is_held(self):
        """A 1.12 game run as administrator has no folder to read; it must not stop PLAY in Forever."""
        program = os.path.join(self.forever, "Wow.exe")
        with mock.patch.object(gamewatch, "_windows_game_pids", lambda exe="": [3]), \
                mock.patch.object(gamewatch, "_windows_started", lambda pid: None):
            self.assertFalse(gamewatch.windows_process_in(self.forever, "Wow.exe"))
            os.chmod(program, 0o444)                              # as unwritable as a running image
            self.addCleanup(os.chmod, program, 0o666)
            self.assertTrue(gamewatch.windows_process_in(self.forever, "Wow.exe"))

    def test_on_linux_the_process_list_is_asked_for_that_program(self):
        proc = os.path.join(self.box, "proc")
        write(os.path.join(proc, "7", "cmdline"), (os.path.join(self.forever, "Wow.exe").replace("\\", "/") + "\0").encode())
        if os.name != "nt":
            self.assertTrue(platforms.game_process_running(self.forever, proc, names=("wow.exe",)))
            self.assertFalse(platforms.game_process_running(self.classic, proc, names=("wow.exe",)))

    def test_the_other_clients_connections_are_not_read_as_ours(self):
        """Both programs are called Wow.exe to Windows, so a connection counts only from our folder."""
        paths = {1: (os.path.join(self.forever, "Wow.exe"), 0.0), 2: (os.path.join(self.classic, "WoW.exe"), 0.0), 3: None}
        asked = []
        with mock.patch.object(gamewatch.sys, "platform", "win32"), \
                mock.patch.object(gamewatch, "_windows_game_pids", lambda exe="": [1, 2, 3]), \
                mock.patch.object(gamewatch, "_windows_started", paths.get), \
                mock.patch.object(gamewatch, "_windows_tcp", lambda pids: asked.append(pids) or []):
            gamewatch.game_connections(self.classic)
        self.assertEqual(asked, [{2, 3}])

    def test_no_realm_is_ever_told_for_forever(self):
        clients.activate(self.data, "forever")
        watcher = gamewatch.GameWatcher(lambda: self.forever, lambda: [], running=lambda d: True, connected=self.fail, realm=self.fail)
        self.assertEqual(watcher.read(), gamewatch.Activity(gamewatch.IN_GAME))


class AddonCase(Case):
    def net(self, files, sha="b" * 40):
        """A pretend forge: one commit, one archive. The catalogue must not be asked."""
        patches = [mock.patch.object(addons_ops, "fetch_addons_catalog", self.fail),
                   mock.patch.object(addons_ops, "addon_remote_sha", lambda *a, **k: sha),
                   mock.patch.object(addons_ops, "addon_cached_sha", lambda *a, **k: sha),
                   mock.patch.object(addons_ops, "addon_lookup_reason", lambda *a, **k: None),
                   mock.patch.object(addons_ops, "addon_ancestry", lambda *a, **k: None),
                   mock.patch.object(A, "_download_archive", lambda url: addon_zip(files))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def install(self, folder="Bagger", git=GIT):
        self.host._addon_apply([{"folder": folder, "git": git, "status": "available", "custom": True}])
        self.finish()

    def forever_host(self):
        self.use(clients.FOREVER)
        self.assertEqual(self.general.change_game_dir(self.root), "")
        return self.host

    def records(self):
        with open(self.forever_config, encoding="utf-8") as f:
            return json.load(f)["addons"]


class TestAddons(AddonCase):
    def test_install_check_and_remove_in_forevers_own_folder(self):
        self.net({"Bagger_Mainline.toc": "## Interface: 110000\n## Title: Bagger\n## Dependencies: Blizzard_UIParent\n", "b.lua": ""})
        self.forever_host()
        self.install()
        home = os.path.join(self.forever, "Interface", "AddOns", "Bagger")
        self.assertTrue(os.path.isfile(os.path.join(home, "b.lua")))
        self.assertTrue(self.records()["Bagger"]["managed"])
        self.host._addons_verify(force=True)
        self.finish()
        rec = self.host._addons_status["addons"]["Bagger"]
        self.assertEqual((rec["status"], rec["error"], rec["toc"]["Title"]), ("upToDate", None, "Bagger"))
        self.assertTrue(all(a["release"] for a in self.host._addons_status["available"]), "OctoWoW's 1.12 list is not offered")
        rows = {r["key"]: r for r in addons_service.AddonsService(self.host, TaskManager(1)).build_items(
            {"addons": self.host._addons_status["addons"], "available": []}, "", {})}
        self.assertEqual(rows["a:Bagger"]["statusText"], "")             # no "made for client ..." and no missing Blizzard addon
        self.assertNotIn("h:AVAILABLE", rows)
        self.host._addon_remove("Bagger")
        self.assertFalse(os.path.exists(home))
        self.assertNotIn("Bagger", self.records())

    def test_a_copy_kept_before_a_replace_goes_to_forevers_backups(self):
        self.net({"Handmade.toc": "## Title: New\n"})
        self.forever_host()
        self.host._addon_force_replace({"folder": "Handmade", "git": "https://github.com/x/Handmade", "status": "modified"})
        self.finish()
        kept = tree(os.path.join(self.data, "clients", "forever", "backups", "addons"))
        self.assertEqual([os.path.basename(p) for p in kept], ["Handmade.toc"])

    def test_pfui_gets_its_1_12_profile_in_1_12_only(self):
        self.net({"pfUI.toc": "## Title: pfUI\n"})
        self.forever_host()
        with mock.patch.object(addons_ops, "patch_pfui_default_profile", self.fail):
            self.install("pfUI")
        self.assertTrue(self.records()["pfUI"]["managed"])

    def test_flavoured_toc_files_count_where_the_client_loads_them(self):
        d = os.path.join(self.box, "Multi")
        write(os.path.join(d, "Multi_Vanilla.toc"), "")
        write(os.path.join(d, "MultiOptions.toc"), "")
        clients.activate(self.data, "forever")
        self.assertEqual(os.path.basename(A.find_toc(d, "Multi")), "Multi_Vanilla.toc")
        self.assertIsNone(A.find_toc(d, "MultiOpt"))
        write(os.path.join(d, "Multi-Classic.toc"), "")
        write(os.path.join(d, "multi.toc"), "")
        self.assertEqual(os.path.basename(A.find_toc(d, "Multi")).lower(), "multi.toc")            # the plain one first
        os.remove(os.path.join(d, "multi.toc"))
        clients.activate(self.data, "classic")
        self.assertIsNone(A.find_toc(d, "Multi"))                         # 1.12 does not load them: still an addon error there


class TestNothingOf112IsDoneToForever(Case):
    def test_the_mods_side_of_the_host_is_empty(self):
        self.use(clients.FOREVER)
        self.assertEqual(self.general.change_game_dir(self.root), "")
        before = tree(self.root)
        self.host._new_version_installed()
        self.host._offer_av_exclusion()
        self.host._refresh_mods_badge()
        self.assertEqual((self.host._mod_plans(), self.host._found_mods(), self.host._count_mod_updates()), ({}, [], 0))
        self.assertEqual(tree(self.root), before)
        self.assertEqual(self.dialogs.asked, [])


class TestIsolation(AddonCase):
    """The promise: use one client as much as you like, and the other's records and game are byte for byte what they were."""

    def classic_side(self):
        found = {k: v for k, v in tree(self.data).items() if not k.startswith(os.path.join("clients", "forever"))}
        found.pop("settings.json", None)                                  # shared: its 1.12 values are compared below
        with open(os.path.join(self.data, "settings.json"), encoding="utf-8") as f:
            shared = json.load(f)
        return found, tree(self.classic), {k: shared.get(k, S.DEFAULTS.get(k)) for k in S.SettingsStore.PER_CLIENT}

    def test_using_forever_changes_nothing_of_1_12(self):
        self.use(clients.CLASSIC)
        self.settings.flush()
        before = self.classic_side()
        self.net({"Bagger.toc": "## Title: Bagger\n", "b.lua": "1"})
        self.forever_host()
        self.install()
        self.install("Handmade2", "https://github.com/x/Handmade2")
        self.host._addon_force_replace({"folder": "Handmade", "git": "https://github.com/x/Handmade", "status": "modified"})
        self.finish()
        self.host._addon_remove("Handmade2")
        self.host._new_version_installed()
        self.host._offer_manage_found()
        self.host._refresh_ready_state()
        self.general.set("clearWdb", False)
        self.general.set_after_launch("close")
        self.general.choose_language("frFR")
        self.general.choose_language("ruRU")
        for key in S.SettingsStore.PER_CLIENT:
            if key != "game_dir":
                self.settings.set(key, not self.settings.get(key))
        TweaksService(self.settings, TaskManager(1)).set_language("ptBR")
        LaunchService(self.settings).choose_default("WoW: Forever")
        self.host._diag_store()
        self.settings.flush()
        self.assertEqual(self.classic_side(), before)
        with open(os.path.join(self.data, "config.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {**CLASSIC_CONFIG, "out_dir": self.classic})

    def test_using_1_12_changes_nothing_of_forever(self):
        self.net({"Bagger.toc": "## Title: Bagger\n"})
        self.forever_host()
        self.install()
        before = tree(os.path.join(self.data, "clients")), tree(self.root)
        self.use(clients.CLASSIC)
        with mock.patch.object(addons_ops, "fetch_addons_catalog", lambda force=False: []):
            self.install("Other", "https://github.com/x/Other")
            self.host._addon_remove("Other")
            self.general.set("clearWdb", False)
            self.general.set_after_launch("keep")
            self.general.choose_language("ruRU")
            other = os.path.join(self.box, "Games", "Second")
            os.makedirs(other)
            self.assertEqual(self.general.change_game_dir(other), "")
            self.host._refresh_ready_state()
        self.settings.set("custom_splash", True)
        self.settings.flush()
        self.assertEqual((tree(os.path.join(self.data, "clients")), tree(self.root)), before)

    def test_an_existing_1_12_player_finds_everything_as_it_was(self):
        """Started for the first time with the switch in it: the same folder, records and choices, and the file not rewritten."""
        before = tree(self.data)["config.json"], tree(self.classic)
        clients.activate(self.data)
        settings = S.open_settings(self.data)
        host = OpsHost(settings, dialogs=AutoDialogs())
        self.assertIs(clients.active().ops.host_class(), OpsHost)
        self.assertEqual(settings.get("game_dir"), self.classic)
        self.assertEqual(host._cfg["mods"], CLASSIC_CONFIG["mods"])
        self.assertEqual(shared_prefs.locale(settings), "deDE")
        self.assertEqual(GeneralService(host, settings, None).after_launch(), "minimize")
        self.assertEqual(LaunchService(settings).target(), "WoW.exe")
        self.assertEqual(client_classic.launch_options(self.classic), platforms.launch_options(self.classic))
        settings.flush()
        self.assertEqual((tree(self.data)["config.json"], tree(self.classic)), before)


if __name__ == "__main__":
    unittest.main()
