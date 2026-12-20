import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile

from equpdater.core import loadingscreens as L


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

    def test_off_on_a_game_that_never_had_it_writes_nothing(self):
        L.apply(self.game, False)
        self.assertFalse(os.path.exists(os.path.join(self.game, "EqLoadingScreens")))


if __name__ == "__main__":
    unittest.main()
