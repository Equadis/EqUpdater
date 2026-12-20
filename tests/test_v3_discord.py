"""Share Discord Status: the IPC client against a fake Discord, what is shown and when, the background process, and the
Settings switch. No real Discord, game, account or network: the game is a function and Discord is an object."""

import json
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock

from equpdater.core import discord_presence as DP
from equpdater.core import discord_rpc as R
from equpdater.core import gamewatch
from equpdater.core import presence_daemon as D
from equpdater.core.gamewatch import IN_GAME, LAUNCHER, Activity
from equpdater.core.single import SingleInstance
from tests.social_harness import Settings
from tests.test_v3_beta2_ui import SKIN_IDS, UI, rect
from tests.test_v3_qt import HAVE_QT, pump
from tests.test_v3_social_qt import find


def frame(op, body):
    data = json.dumps(body).encode()
    return struct.pack("<II", op, len(data)) + data


class FakeDiscord:
    """The Discord side of the pipe: answers what the real one answers."""

    def __init__(self, ready=True, reject=False):
        self.ready, self.reject, self.alive, self.closed = ready, reject, True, False
        self.out, self.received = b"", []

    def send(self, data):
        if not self.alive:
            raise OSError("broken pipe")
        op, size = struct.unpack("<II", data[:8])
        body = json.loads(data[8:8 + size] or b"{}")
        self.received.append((op, body))
        if op == R.HANDSHAKE:
            self.out += frame(R.FRAME, {"evt": "READY"}) if self.ready else frame(R.CLOSE, {"message": "Invalid Client ID"})
        elif op == R.PING:
            self.out += frame(R.PONG, body)
        elif op == R.FRAME:
            self.out += frame(R.FRAME, {"nonce": body["nonce"], "evt": "ERROR" if self.reject else None, "data": {}})

    def recv(self, size, timeout=1.0):
        if not self.alive or len(self.out) < size:
            raise R.DiscordError("Discord did not answer")
        part, self.out = self.out[:size], self.out[size:]
        return part

    def close(self):
        self.closed = True

    def activities(self):
        return [b["args"].get("activity") for op, b in self.received if op == R.FRAME]


class TestRpc(unittest.TestCase):
    def test_handshake_set_clear_and_ping(self):
        d = FakeDiscord()
        c = R.Connection(DP.CLIENT_ID, d, pid=42)
        self.assertEqual(d.received[0], (R.HANDSHAKE, {"v": 1, "client_id": "1578368333818892288"}))
        c.set_activity({"details": "x"})
        c.ping()
        c.set_activity(None)
        self.assertEqual(d.activities(), [{"details": "x"}, None])
        self.assertEqual(d.received[1][1]["args"]["pid"], 42)

    def test_refusals_and_a_dead_discord_are_errors(self):
        d = FakeDiscord(ready=False)
        with self.assertRaises(R.DiscordError):
            R.Connection("1", d)
        self.assertTrue(d.closed)
        with self.assertRaises(R.DiscordError):
            R.Connection("1", FakeDiscord(reject=True)).set_activity({})
        d = FakeDiscord()
        c = R.Connection("1", d)
        d.alive = False
        with self.assertRaises((OSError, R.DiscordError)):
            c.ping()

    def test_discord_not_installed_is_an_error_not_a_crash(self):
        with self.assertRaises(R.DiscordError):
            R.open_transport([os.path.join(tempfile.gettempdir(), "no-such-discord", "discord-ipc-0")])

    def test_offline_runs_never_reach_a_real_discord(self):
        with mock.patch.dict(os.environ, {"EQUPDATER_OFFLINE": "1"}), mock.patch.object(R, "open_transport") as opened:
            with self.assertRaises(R.DiscordError):
                R.connect(DP.CLIENT_ID)
        opened.assert_not_called()

    def test_endpoints_cover_windows_native_flatpak_and_snap(self):
        self.assertEqual(R.endpoints("win32")[0], r"\\.\pipe\discord-ipc-0")
        paths = R.endpoints("linux", {"XDG_RUNTIME_DIR": "/run/user/1000"})
        for sub in ("", "app/com.discordapp.Discord/", "snap.discord/"):
            self.assertIn(f"/run/user/1000/{sub}discord-ipc-0", paths)

    @unittest.skipUnless(hasattr(socket, "AF_UNIX") and sys.platform != "win32", "Unix sockets")
    def test_a_real_unix_socket_round_trip(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "discord-ipc-0")
        server = socket.socket(socket.AF_UNIX)
        server.bind(path)
        server.listen(1)
        self.addCleanup(server.close)

        def serve():
            conn, _ = server.accept()
            conn.recv(4096)
            conn.sendall(frame(R.FRAME, {"evt": "READY"}))
            conn.close()
        t = threading.Thread(target=serve, daemon=True)
        t.start()
        c = R.Connection("1", R.open_transport([path]))
        t.join(5)
        with self.assertRaises((OSError, R.DiscordError)):
            c.ping()
        c.close()

    @unittest.skipUnless(sys.platform == "win32", "named pipes")
    def test_a_real_named_pipe_round_trip(self):
        from multiprocessing.connection import Listener
        path = rf"\\.\pipe\equ-test-discord-{os.getpid()}"
        server = Listener(path, "AF_PIPE")
        self.addCleanup(server.close)
        got = []

        def serve():
            conn = server.accept()
            got.append(conn.recv_bytes())
            conn.send_bytes(frame(R.FRAME, {"evt": "READY"}))
            try:
                conn.recv_bytes() if conn.poll(5) else None
            except (OSError, EOFError):
                pass                                                     # the client closed: expected
        t = threading.Thread(target=serve, daemon=True)
        t.start()
        pipe = R.PipeTransport(path)
        c = R.Connection("1", pipe)
        with self.assertRaises(R.DiscordError):
            pipe.recv(8, timeout=0.2)                                    # nothing more to read: it does not hang
        c.close()
        t.join(5)
        self.assertEqual(struct.unpack("<II", got[0][:8])[0], R.HANDSHAKE)


class Source:
    def __init__(self, kind=IN_GAME, realm="cthun"):
        self.value = Activity(kind, realm)

    def read(self):
        return self.value


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="equ-discord-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.settings = Settings({"discord_share": True, "own_status": "online", "game_dir": "C:/g"})
        self.source = Source()
        self.discords, self.up, self.time = [], True, 0.0

    def connect(self, client_id):
        if not self.up:
            raise R.DiscordError("Discord is not running")
        self.discords.append(FakeDiscord())
        return R.Connection(client_id, self.discords[-1])

    def presence(self, started=1000.0):
        p = DP.DiscordPresence(self.dir, self.settings, self.source, connect=self.connect,
                               started_at=lambda g: started, clock=lambda: self.time, now=lambda: 5000.0)
        self.addCleanup(p.clear)
        return p

    def shown(self):
        return self.discords[-1].activities()[-1] if self.discords else None


class TestWhyItDoesNotShow(Base):
    """The state Settings and the support report show: what is wrong, in the player's words."""

    def test_each_state_and_every_change_is_announced_once(self):
        p = self.presence()
        seen = []
        p.on_state = lambda: seen.append(p.state)
        self.settings["discord_share"] = False
        p.tick()
        self.assertEqual(p.state, "off")
        self.settings["discord_share"] = True
        self.source.value = Activity(LAUNCHER)
        p.tick()
        p.tick()
        self.assertEqual(p.state, "waiting")
        self.source.value = Activity(IN_GAME, "cthun")
        p.tick()
        p.tick()
        self.assertEqual(p.state, "sharing")
        self.settings.update(own_status="invisible", account_username="me")
        p.tick()
        self.assertEqual(p.state, "invisible")
        self.assertEqual(seen, ["waiting", "sharing", "invisible"])                # not again while it stays the same

    def test_discord_not_running_not_answering_and_anything_else_are_told_apart(self):
        p = self.presence()
        for message, state in (("Discord is not running", "no_discord"), ("Discord did not answer", "no_answer"),
                               ("Discord refused the connection: 4000", "error")):
            def connect(client_id, message=message):
                raise R.DiscordError(message)
            p.connect, p.retry_at = connect, 0.0
            p.tick()
            self.assertEqual(p.state, state, message)
            self.assertIn(state, DP.PROBLEMS)
        p.connect, p.retry_at = self.connect, 0.0
        p.tick()
        self.assertEqual(p.state, "sharing")

    def test_every_state_has_words_and_the_problems_are_the_ones_that_need_the_player(self):
        self.assertEqual(set(DP.STATES), {"off", "invisible", "waiting", "sharing", "no_discord", "no_answer", "error", "elsewhere"})
        self.assertTrue(all(DP.STATES[s] for s in DP.STATES if s != "off"))
        self.assertEqual(DP.PROBLEMS, {"no_discord", "no_answer", "error"})

    def test_another_process_holding_the_connection_is_said(self):
        other = SingleInstance(self.dir, DP.LOCK_NAME)
        self.assertTrue(other.acquire(wait=0.0))
        self.addCleanup(other.release)
        p = self.presence()
        p.tick()
        self.assertEqual(p.state, "elsewhere")
        self.assertEqual(self.discords, [])

    def test_the_launcher_and_the_background_process_log_to_the_same_file(self):
        class Realms:
            pass
        for who in ("launcher", "background"):
            p = DP.create(self.dir, self.settings, lambda: [], who=who, connect=self.connect,
                          started_at=lambda g: 1.0)
            p.source = self.source
            self.source.value = Activity(LAUNCHER)
            p.tick()
            self.addCleanup(p.clear)
        with open(os.path.join(self.dir, "logs", DP.LOG_NAME), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("launcher: Discord status: waiting", text)
        self.assertIn("background: Discord status: waiting", text)

    def test_a_failure_is_in_the_file_once(self):
        p = DP.create(self.dir, self.settings, lambda: [], connect=self.connect, started_at=lambda g: 1.0)
        p.source = self.source
        self.addCleanup(p.clear)
        self.up = False
        p.tick()
        p.retry_at = 0.0
        p.tick()
        with open(os.path.join(self.dir, "logs", DP.LOG_NAME), encoding="utf-8") as f:
            self.assertEqual(f.read().count("Discord: Discord is not running"), 1)


class TestEndpoints(unittest.TestCase):
    def test_one_that_does_not_answer_as_discord_does_not_hide_the_next(self):
        bad, good = FakeDiscord(ready=False), FakeDiscord()
        with mock.patch.object(R, "open_transports", lambda paths=None: iter([bad, good])), \
                mock.patch.dict(os.environ, {"EQUPDATER_OFFLINE": "", "EQU3_OFFLINE": ""}):
            c = R.connect("1")
        self.assertIs(c.t, good)
        self.assertTrue(bad.closed)

    def test_when_none_answers_the_last_reason_is_raised(self):
        with mock.patch.object(R, "open_transports", lambda paths=None: iter([FakeDiscord(ready=False)])), \
                mock.patch.dict(os.environ, {"EQUPDATER_OFFLINE": "", "EQU3_OFFLINE": ""}):
            with self.assertRaises(R.DiscordError) as e:
                R.connect("1")
        self.assertIn("refused", str(e.exception))
        with mock.patch.object(R, "open_transports", lambda paths=None: iter([])), \
                mock.patch.dict(os.environ, {"EQUPDATER_OFFLINE": "", "EQU3_OFFLINE": ""}):
            with self.assertRaises(R.DiscordError) as e:
                R.connect("1")
        self.assertIn("not running", str(e.exception))

    def test_present_lists_names_only(self):
        self.assertEqual(R.present("win32", listing=["discord-ipc-1", "discord-ipc-0", "other"]), ["discord-ipc-0", "discord-ipc-1"])
        self.assertEqual(R.present("linux", {"XDG_RUNTIME_DIR": os.path.join(tempfile.gettempdir(), "no-such-run-dir")}), [])


class TestSupportReport(Base):
    def test_the_report_says_why_and_holds_no_account_or_token(self):
        from equpdater import diagnostics
        DP.STATUS.update(state="no_discord", detail="Discord is not running")
        DP.write_log(self.dir, "launcher: Discord: Discord is not running")
        with mock.patch("equpdater.core.settings.data_dir", return_value=self.dir), \
                mock.patch("equpdater.core.settings.open_settings", return_value=self.settings):
            text = diagnostics.discord_report("")
        self.assertIn("Share Discord Status: on", text)
        self.assertIn("State: no_discord (Discord is not running)", text)
        self.assertIn("Shown in Settings: Discord is not running. Start the Discord app.", text)
        self.assertIn("launcher: Discord: Discord is not running", text)
        self.assertNotIn("token", text.lower())

    def test_the_report_is_a_member_of_the_zip(self):
        from equpdater import diagnostics
        include, _omitted = diagnostics.plan_bundle({"id": "x"}, None, mock.Mock(attempt_dir=lambda i: self.dir))
        self.assertIn("discord.txt", [name for name, _why in include])


class TestWhatIsShown(Base):
    def test_off_by_default_and_nothing_is_read_or_connected(self):
        from equpdater.core.settings import DEFAULTS
        self.assertIs(DEFAULTS["discord_share"], False)
        self.settings["discord_share"] = False
        self.source.read = lambda: self.fail("looked at the game while off")
        self.presence().tick()
        self.assertEqual(self.discords, [])

    def test_the_three_realms_and_an_unknown_one(self):
        p = self.presence()
        for realm, text in (("cthun", "Hardcore · C'Thun"), ("nzoth", "PvE · N'Zoth"), ("yshaarj", "PvP · Y'Shaarj")):
            self.source.value = Activity(IN_GAME, realm)
            p.tick()
            self.assertEqual(self.shown()["details"], text)
            self.assertEqual(self.shown()["timestamps"], {"start": 1000})
            self.assertEqual(self.shown()["assets"], {"large_image": "octowow_rtp_logo", "large_text": "OctoWoW"})
        for unknown in ("", "someplace"):
            self.source.value = Activity(IN_GAME, unknown)
            p.tick()
            self.assertEqual(set(self.shown()), {"timestamps", "assets"})
        self.assertEqual(len(self.discords), 1)                          # one connection throughout

    def test_nothing_personal_is_sent(self):
        self.settings["account_username"] = "SecretName"
        self.presence().tick()
        self.assertNotIn("SecretName", json.dumps(self.discords[0].received))

    def test_unchanged_activity_is_only_pinged(self):
        p = self.presence()
        for _ in range(4):
            p.tick()
        self.assertEqual(len(self.discords[0].activities()), 1)

    def test_game_closed_and_switch_off_clear_at_once(self):
        for change in (lambda: setattr(self.source, "value", Activity(LAUNCHER)),
                       lambda: self.settings.__setitem__("discord_share", False)):
            self.source.value, self.settings["discord_share"] = Activity(IN_GAME, "cthun"), True
            p = self.presence()
            p.tick()
            change()
            p.tick()
            self.assertIsNone(self.shown())
            self.assertTrue(self.discords[-1].closed)

    def test_invisible_never_connects_and_leaving_it_restores(self):
        self.settings.update(own_status="invisible", account_username="me")
        p = self.presence()
        p.tick()
        self.assertEqual(self.discords, [])
        self.settings["own_status"] = "online"
        p.tick()
        self.assertEqual(self.shown()["details"], "Hardcore · C'Thun")
        self.settings["own_status"] = "invisible"
        p.tick()
        self.assertIsNone(self.shown())

    def test_invisible_chosen_while_connecting_shows_nothing(self):
        real = self.connect

        def connect(client_id):
            self.settings.update(own_status="invisible", account_username="me")
            return real(client_id)
        p = self.presence()
        p.connect = connect
        p.tick()
        self.assertEqual(self.discords[0].activities(), [])

    def test_a_saved_invisible_without_an_account_does_not_apply(self):
        self.settings["own_status"] = "invisible"
        self.presence().tick()
        self.assertEqual(len(self.discords), 1)

    def test_discord_closed_backs_off_then_restores_the_same_start_time(self):
        p = self.presence()
        p.tick()
        self.discords[0].alive = False
        self.up = False
        p.tick()                                   # noticed
        p.tick()                                   # inside the back-off: no new attempt
        self.assertEqual(p.failures, 1)
        self.time = 6.0
        p.tick()
        self.assertEqual((p.failures, p.retry_at), (2, 16.0))
        self.up, self.time = True, 17.0
        p.tick()
        self.assertEqual(self.shown()["timestamps"]["start"], 1000)
        self.assertEqual(p.failures, 0)

    def test_only_one_owner_at_a_time(self):
        first, second = self.presence(), self.presence()
        first.tick()
        second.tick()
        self.assertEqual(len(self.discords), 1)
        first.clear()
        second.tick()
        self.assertEqual(len(self.discords), 2)

    def test_a_system_that_cannot_say_when_the_game_started_counts_from_first_sight(self):
        p = self.presence(started=None)
        p.tick()
        self.assertEqual(self.shown()["timestamps"]["start"], 5000)

    def test_a_failing_detector_is_harmless(self):
        self.source.read = mock.Mock(side_effect=OSError("denied"))
        self.presence().tick()
        self.assertEqual(self.discords, [])

    def test_the_thread_starts_acts_on_a_poke_and_clears_on_stop(self):
        p = self.presence()
        p.start()
        p.start()
        p.stop()
        self.assertTrue(self.discords[0].closed)
        self.assertEqual(len(self.discords), 1)
        self.assertFalse(any(t.name == "discord-presence" for t in threading.enumerate()))

    def test_the_realm_comes_from_the_login_mods_log(self):
        game = os.path.join(self.dir, "game")
        os.makedirs(os.path.join(game, "mods"))
        with open(os.path.join(game, "mods", "OctoLogin.log"), "w") as f:
            f.write("world C'Thun: using 203.0.113.5:8095 (direct)\n")
        from equpdater.core import realms
        listed = [realms.Realm(*r) for r in realms.FALLBACK]
        watcher = gamewatch.GameWatcher(lambda: game, lambda: listed, running=lambda g: True)
        with mock.patch.object(gamewatch, "game_connections", lambda g: [("203.0.113.5", 8095)]):
            self.source = watcher
            self.presence().tick()
        self.assertEqual(self.shown()["details"], "Hardcore · C'Thun")


class TestBackground(Base):
    def signed_out(self):
        return mock.Mock(state="signed_out")

    def test_the_closing_launcher_starts_it_without_an_account_only_while_sharing(self):
        started = []
        spawn = lambda d: started.append(d) or True                                   # noqa: E731
        for share, running, want in ((True, True, True), (True, False, False), (False, True, False)):
            self.settings["discord_share"] = share
            got = D.handoff(self.dir, self.settings, self.signed_out(), game_running=lambda g: running, spawner=spawn)
            self.assertEqual(got, want, (share, running))

    def test_the_daemon_shares_without_an_account_until_the_game_closes(self):
        p = self.presence()
        stack = (self.settings, self.signed_out(), mock.Mock(), mock.Mock(), [])
        games = iter([True, True, True, False])
        D.run(self.dir, stack=stack, discord=p, handoff=True, sleep=lambda s: None,
              game_running=lambda g: next(games), launcher_open=lambda d: False)
        self.assertEqual([a and a["details"] for a in self.discords[0].activities()], ["Hardcore · C'Thun", None])
        stack[3].publish.assert_not_called()
        self.assertFalse(D.daemon_running(self.dir))

    def test_the_daemon_waits_for_the_launcher_to_leave_and_gives_way_when_it_returns(self):
        p = self.presence()
        open_now = iter([True, True, False, False, False, True])
        log = []
        stack = (self.settings, self.signed_out(), mock.Mock(), mock.Mock(), [])

        def launcher(d):
            value = next(open_now)
            log.append((value, len(self.discords)))
            return value
        D.run(self.dir, stack=stack, discord=p, handoff=True, sleep=lambda s: None, game_running=lambda g: True,
              launcher_open=launcher)
        self.assertEqual([n for value, n in log[:3]], [0, 0, 0])          # no connection while the launcher had it
        self.assertTrue(self.discords[0].closed)
        owner = SingleInstance(self.dir, DP.LOCK_NAME)
        self.assertTrue(owner.acquire(wait=0.0))                          # the launcher can take over
        owner.release()


class TestStartTime(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows process times")
    def test_a_process_start_time_is_read_and_stays_the_same(self):
        import time
        first = gamewatch._windows_started(os.getpid())
        self.assertLess(abs(time.time() - first[1]), 3600 * 6)
        self.assertEqual(first, gamewatch._windows_started(os.getpid()))
        with mock.patch.object(gamewatch, "_windows_game_pids", lambda: [os.getpid()]):
            self.assertEqual(gamewatch.game_started_at(os.path.dirname(first[0])), first[1])

    def test_no_game_no_start_time(self):
        with mock.patch.object(gamewatch, "_windows_game_pids", lambda: []):
            if sys.platform == "win32":
                self.assertIsNone(gamewatch.game_started_at("C:/g"))


class TestTranslations(unittest.TestCase):
    def test_every_language_has_both_strings(self):
        import importlib
        for code in ("de", "es", "pt_br", "ru", "zh_cn"):
            with open(os.path.join(os.path.dirname(DP.__file__), "..", "locales", code + ".py"), encoding="utf-8") as f:
                text = f.read()
            for key in ("Share Discord Status", "Display your OctoWoW activity on your Discord profile while playing."):
                self.assertIn(f'"{key}":', text, code)


@unittest.skipUnless(HAVE_QT, "PySide6 is not installed")
class TestSettingsSwitch(UI):
    def test_the_switch_is_off_persists_and_acts_at_once_in_every_skin(self):
        poked = []
        parts = self.start()
        parts["setup"].close()
        general = parts["general"]
        general.discordShare = False                                              # an install that had it off
        general.on_discord_changed = lambda: poked.append(True)
        self.assertFalse(general.discordShare)
        self.open_settings()
        box = find(self.win, "discordShareBox")
        for skin_id in SKIN_IDS:
            parts["settings_bridge"].setSkin(skin_id)
            pump(150)
            self.assertTrue(box.property("visible"), skin_id)
            r = rect(box)
            self.assertGreater(r[2] - r[0], 0, skin_id)
            n = rect(find(self.win, "discordShareNote"))
            self.assertGreater(n[3] - n[1], 0, skin_id)
        general.discordShare = True
        self.assertEqual(poked, [True])
        self.assertTrue(parts["settings"].get("discord_share"))

    def test_the_line_under_the_switch_says_why_in_every_skin(self):
        parts = self.start()
        parts["setup"].close()
        general = parts["general"]
        general.discordShare = False
        self.assertEqual(general.discordStatus, "")                               # off: nothing to say
        self.open_settings()
        line = find(self.win, "discordStatusLine")
        self.assertFalse(line.property("visible"))
        general.discordShare = True
        self.assertEqual(general.discordStatus, "Waiting for the game to start.")      # the first look is a moment away
        self.assertEqual(general.discordStatusKind, "text.dim")
        parts["discord"].state = "no_discord"
        parts["discord"].on_state()                                                  # as the sharing thread does it
        pump(150)
        self.assertEqual(general.discordStatus, "Discord is not running. Start the Discord app.")
        self.assertEqual(general.discordStatusKind, "text.error")
        parts["discord"].state = "sharing"
        parts["discord"].on_state()
        pump(150)
        self.assertEqual(general.discordStatusKind, "text.ok")
        for skin_id in SKIN_IDS:
            parts["settings_bridge"].setSkin(skin_id)
            pump(150)
            self.assertTrue(line.property("visible"), skin_id)
            r = rect(line)
            self.assertGreater(r[3] - r[1], 0, skin_id)
        general.discordShare = False
        self.assertEqual(general.discordStatus, "")


if __name__ == "__main__":
    unittest.main()
