import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from equpdater.core import fillart, loadingscreens as L

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_locations                                   # noqa: E402


def packed(textures):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in textures.items():
            zf.writestr(zipfile.ZipInfo(name + ".blp"), data)          # ZipInfo: no clock in the checksum
    return buf.getvalue()


def season(names=("splash1", "splash2"), name="winter", locations=None):
    pack = packed({n: b"BLP2" + n.encode() + name.encode() for n in names})
    info = {"season": name, "pack": name + "/pack.zip", "sha256": hashlib.sha256(pack).hexdigest(),
            "variants": [{"name": n, "left": "000000", "right": "FFFFFF"} for n in names]}
    files = {name + "/pack.zip": pack}
    if locations:
        files["locations/pack.zip"] = extra = packed({stem: b"BLP2 picture " + stem.encode() for stem in set(locations.values())})
        info["locations"] = {"pack": "locations/pack.zip", "sha256": hashlib.sha256(extra).hexdigest(), "screens": locations}
    files["current.json"] = json.dumps(info).encode()
    return files.__getitem__


LOCATIONS = {"loadscreenblackrockdepths": "loc1", "loadscreenblackwinglair": "loc1", "loadscreenzulgurub": "loc2"}


class TestLoadingScreens(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = tmp.name
        os.makedirs(os.path.join(self.game, "Data"))
        self.put("dlls.txt", "nampower.dll\r\n")

    def put(self, rel, text):
        path = os.path.join(self.game, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="") as f:
            f.write(text)

    def get(self, rel):
        with open(os.path.join(self.game, rel), "rb") as f:
            return f.read()

    def listed(self):
        return self.get("EqLoadingScreens/runtime_assets.txt").decode().split()

    def test_no_published_season_is_said_as_such(self):
        import urllib.error

        def gone(name):
            raise urllib.error.HTTPError(name, 404, "Not Found", None, None)
        with self.assertRaises(L.NoArt):
            L.update(self.game, gone)

    def test_on_installs_the_season_and_off_lists_the_players_own(self):
        self.put("EqLoadingScreens/loading_screens.ini", "[variants]\nvariant=1.png,000000,000000\n")
        self.put("EqLoadingScreens/generated/1.blp", "x")
        L.update(self.game, season())
        L.apply(self.game, True)
        self.assertEqual(self.listed(), ["splash1", "splash2"])
        self.assertEqual(self.get("Data/patch-E.mpq")[:4], b"MPQ\x1a")
        self.assertEqual(self.get("dlls.txt"), b"nampower.dll\r\nEqLoadingScreens.dll\r\n")
        self.assertEqual(self.get("EqLoadingScreens.dll")[:2], b"MZ")
        L.apply(self.game, False)
        self.assertEqual(self.listed(), ["1"])

    def test_an_older_mod_is_replaced(self):
        self.put("EqLoadingScreens.dll", "old build")
        L.update(self.game, season())
        L.apply(self.game, True)
        self.assertEqual(self.get("EqLoadingScreens.dll")[:2], b"MZ")

    def test_a_new_season_replaces_the_old_one_in_the_same_archive(self):
        L.update(self.game, season())
        self.assertEqual(L.update(self.game, season(("splash1",), "spring")), "spring")
        L.apply(self.game, True)
        self.assertEqual(self.listed(), ["splash1"])
        self.assertNotIn(b"splash2", self.get("EqLoadingScreens/loading_screens.ini"))
        self.assertEqual(sorted(os.listdir(os.path.join(self.game, "Data"))), ["patch-E.mpq"])

    def test_someone_elses_patch_archive_is_left_alone(self):
        self.put("Data/patch-E.mpq", "theirs")
        L.update(self.game, season())
        self.assertEqual(self.get("Data/patch-E.mpq"), b"theirs")
        self.assertEqual(L.installed(self.game)["archive"], "patch-F.mpq")

    def test_a_bad_download_changes_nothing(self):
        good = season()
        with self.assertRaises(L.SplashError):
            L.update(self.game, lambda n: good(n) if n == "current.json" else b"junk")
        self.assertEqual(os.listdir(os.path.join(self.game, "Data")), [])
        self.assertFalse(os.path.exists(os.path.join(self.game, "EqLoadingScreens")))

    def test_the_games_screens_get_side_fills_only_while_the_art_is_on(self):
        L.update(self.game, season())
        L.apply(self.game, True)
        names = self.get("EqLoadingScreens/fills.txt").decode().split()
        self.assertEqual(names, sorted(fillart.colours()))
        for name in ("loading", "loadscreendeadmines", "loadscreenwarsonggulch", "loadscreenmoltencore"):
            self.assertIn(name, names)
        L.apply(self.game, False)
        self.assertFalse(os.path.exists(os.path.join(self.game, "EqLoadingScreens", "fills.txt")))

    def test_an_install_from_before_the_fills_is_rebuilt(self):
        pack = season()                                           # one zip: its checksum changes with the clock
        L.update(self.game, pack)
        path = "EqLoadingScreens/splash/installed.json"
        old = json.loads(self.get(path))
        del old["fills"]
        self.put(path, json.dumps(old))
        L.apply(self.game, True)                                  # the game still holds the old archive: no names yet
        self.assertEqual(self.get("EqLoadingScreens/fills.txt") if os.path.exists(
            os.path.join(self.game, "EqLoadingScreens", "fills.txt")) else b"", b"")
        with mock.patch.object(L.mpqwrite, "build", wraps=L.mpqwrite.build) as build:
            L.update(self.game, pack)
            L.update(self.game, pack)
        self.assertEqual(build.call_count, 1)
        self.assertIn(L._TEXTURES + "fill_loadscreendeadmines_g.blp", build.call_args[0][0])

    def location_list(self):
        path = "EqLoadingScreens/locations.txt"
        return self.get(path).decode().splitlines() if os.path.exists(os.path.join(self.game, path)) else None

    def test_locations_get_their_pictures_only_while_the_art_is_on(self):
        L.update(self.game, season(locations=LOCATIONS))
        L.apply(self.game, True)
        self.assertEqual(self.location_list(), [f"{screen} {stem}" for screen, stem in LOCATIONS.items()])
        archive = self.get("Data/patch-E.mpq")
        self.assertEqual((archive.count(b"BLP2 picture loc1"), archive.count(b"BLP2 picture loc2")), (1, 1))
        L.apply(self.game, False)
        self.assertIsNone(self.location_list())
        self.assertEqual(self.listed(), [])

    def test_locations_can_be_published_and_withdrawn_later(self):
        def fetch(name):
            fetched.append(name)
            return source(name)
        for locations, downloads in ((None, ["current.json", "winter/pack.zip"]), (None, ["current.json"]),
                                     (LOCATIONS, ["current.json", "locations/pack.zip"]), (LOCATIONS, ["current.json"]),
                                     (None, ["current.json"])):
            source, fetched = season(locations=locations), []
            L.update(self.game, fetch)
            L.apply(self.game, True)
            self.assertEqual(fetched, downloads)
            self.assertEqual(self.location_list() is not None, bool(locations))
            self.assertEqual(self.get("Data/patch-E.mpq").count(b"BLP2 picture"), 2 if locations else 0)

    def test_a_bad_location_pack_changes_nothing(self):
        L.update(self.game, season())
        L.apply(self.game, True)
        before = self.get("Data/patch-E.mpq")
        good = season(("splash1",), "spring", LOCATIONS)
        for fetch in (lambda n: b"junk" if n.startswith("locations") else good(n), season(locations={"loadscreennowhere": "loc1"}),
                      season(locations={"loadscreenzulgurub": "..\\WoW"})):
            with self.assertRaises(L.SplashError):
                L.update(self.game, fetch)
            L.apply(self.game, True)
            self.assertEqual(self.get("Data/patch-E.mpq"), before)
            self.assertEqual(self.listed(), ["splash1", "splash2"])
            self.assertIsNone(self.location_list())

    def test_a_fill_runs_from_the_edge_colour_to_a_darker_far_edge(self):
        from PIL import Image
        data = fillart.texture("804020", "204080")
        self.assertEqual(struct.unpack_from("<4sIBBBB", data), (b"BLP2", 1, 2, 0, 0, 1))   # DXT1, as the game's screens
        image = Image.open(io.BytesIO(data)).convert("RGB")
        width = fillart.WIDTH
        self.assertEqual(image.size, (width, fillart.HEIGHT))

        def near(x, colour):
            got = image.getpixel((x, fillart.HEIGHT // 2))
            self.assertTrue(all(abs(a - b) <= 6 for a, b in zip(got, colour)), (x, got, colour))
        near(int(width * 0.3125) - 1, (0x80, 0x40, 0x20))           # beside the picture, on the left
        near(int(width * 0.6875), (0x20, 0x40, 0x80))               # and on the right
        near(0, (round(0x80 * 0.45), round(0x40 * 0.45), round(0x20 * 0.45)))

    def test_a_new_season_is_installed_once_the_game_has_closed(self):
        try:
            from equpdater.qtui import bridge
        except ImportError:
            self.skipTest("no Qt")
        L.update(self.game, season())
        running, due = [True], []

        class Now:
            def submit(self, _name, work, on_done=None, on_error=None):
                work()
                on_done(None)
        art = bridge.SplashBridge({"game_dir": self.game, "custom_splash": True}, Now(), lambda folder: running[0],
                                  fetch=season(("splash1",), "spring"))
        with mock.patch.object(bridge.QTimer, "singleShot", lambda ms, call: due.append(call)):
            art.sync()
            self.assertEqual(L.installed(self.game)["season"], "winter")
            self.assertEqual(len(due), 1)
            running[0] = False
            due.pop()()
        self.assertEqual(L.installed(self.game)["season"], "spring")
        self.assertEqual(due, [])

    def test_off_on_a_game_that_never_had_it_writes_nothing(self):
        L.apply(self.game, False)
        self.assertFalse(os.path.exists(os.path.join(self.game, "EqLoadingScreens")))


def client(maps):
    """``read`` for a client whose maps, by name, show the given screens."""
    def dbc(rows, fields):
        strings, body = b"\0", b""
        for row in rows:
            for value in row:
                if isinstance(value, str):
                    value, strings = len(strings), strings + value.encode() + b"\0"
                body += struct.pack("<I", value)
        return struct.pack("<4s4I", b"WDBC", len(rows), fields, fields * 4, len(strings)) + body + strings
    folder, names = "Interface\\Glues\\LoadingScreens\\", sorted(set(maps.values()))
    files = {folder + n + ".blp": b"BLP2" for n in names}
    files["DBFilesClient\\LoadingScreens.dbc"] = dbc([(i, 0, folder + n + ".blp") for i, n in enumerate(names)], 3)
    files["DBFilesClient\\Map.dbc"] = dbc([(i, 0, 0, 0, name, names.index(screen), 0, 0, 0) for i, (name, screen) in enumerate(maps.items())], 9)
    return files.get


class TestLocationPackTool(unittest.TestCase):
    def test_only_approved_pictures_of_used_screens_are_packed_once(self):
        art = {key: {"approved": key != "deadmines", "source": "s", "title": "one" if key.startswith("blackrock") else key}
               for key in ("blackrockdepths", "blackrockspire", "deadmines", "kalimdor", "naxxramas", "sunwell5man", "zulgurub")}
        read = client({"Depths": "LoadScreenBlackrockDepths", "Spire": "LoadScreenBlackrockSpire", "Deadmines": "LoadScreenDeadmines",
                       "Kalimdor": "LoadScreenKalimdor", "Naxxramas": "LoadScreenNaxxramas", "Zul'Gurub": "LoadScreenZulGurub",
                       "Uldaman": "LoadScreenUldaman"})
        self.assertEqual(build_locations.wanted(read, art), [["blackrockdepths", "blackrockspire"], ["zulgurub"]])


if __name__ == "__main__":
    unittest.main()
