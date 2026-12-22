import hashlib
import io
import json
import os
import struct
import tempfile
import unittest
import zipfile
from unittest import mock

from equpdater.core import fillart, loadingscreens as L


def season(names=("splash1", "splash2"), name="winter"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n in names:
            zf.writestr(n + ".blp", b"BLP2" + n.encode() + name.encode())
    pack = buf.getvalue()
    info = {"season": name, "pack": name + "/pack.zip", "sha256": hashlib.sha256(pack).hexdigest(),
            "variants": [{"name": n, "left": "000000", "right": "FFFFFF"} for n in names]}
    files = {"current.json": json.dumps(info).encode(), name + "/pack.zip": pack}
    return files.__getitem__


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

    def test_a_fill_runs_from_the_edge_colour_to_a_darker_far_edge(self):
        data = fillart.texture("804020", "204080")
        self.assertEqual(data[:4], b"BLP2")
        width, height = struct.unpack_from("<II", data, 12)
        offset = struct.unpack_from("<I", data, 20)[0]
        row = data[offset:offset + width]
        palette = data[148:148 + 1024]

        def rgb(x):
            b, g, r, _ = palette[row[x] * 4:row[x] * 4 + 4]
            return r, g, b
        self.assertEqual((width, height), (fillart.WIDTH, fillart.HEIGHT))
        self.assertEqual(rgb(int(width * 0.3125) - 1), (0x80, 0x40, 0x20))      # beside the picture, on the left
        self.assertEqual(rgb(int(width * 0.6875)), (0x20, 0x40, 0x80))          # and on the right
        self.assertEqual(rgb(0), (round(0x80 * 0.45), round(0x40 * 0.45), round(0x20 * 0.45)))

    def test_off_on_a_game_that_never_had_it_writes_nothing(self):
        L.apply(self.game, False)
        self.assertFalse(os.path.exists(os.path.join(self.game, "EqLoadingScreens")))


if __name__ == "__main__":
    unittest.main()
