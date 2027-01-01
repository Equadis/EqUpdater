"""Cloud sync in the real window: the Settings section and the restore preview, driven by their own buttons."""

import os
import shutil
import tempfile

from tests.cloudsync_devices import CloudServer
from tests.test_loadingscreens import season
from tests.test_v3_qt import Base, fake_pe, pump, walk

MANIFEST = {"format": 1, "addons": [{"folder": "pfUI", "managed": True, "git": "https://github.com/shagu/pfUI"}, {"folder": "HandMade", "managed": False}],
            "mods": [{"id": "dxvk", "managed": True}],
            "prefs": {"time_format": "12", "clear_wdb_on_launch": True, "pause_when_unfocused": True, "after_game_start": "close", "font_override": "arial",
                      "animated_background": False, "discord_share": False, "ignore_speech": True, "skin": "no-such-skin"},
            "tweaks": {"farClip": 777, "locale": "enUS"}}


class TestCloudSyncWindow(Base):
    def start(self, **kw):
        from equpdater import config
        from equpdater.core import account as A
        for name in ("CONFIG_FILE", "BACKUP_DIR"):
            self.addCleanup(setattr, config, name, getattr(config, name))
        config.BACKUP_DIR = tempfile.mkdtemp(prefix="equ-cloud-backups-")
        self.addCleanup(shutil.rmtree, config.BACKUP_DIR, True)
        p = super().start(offline=True, **kw)
        game = os.path.join(self.data, "game")
        os.makedirs(os.path.join(game, "Interface", "AddOns"))
        with open(os.path.join(game, "WoW.exe"), "wb") as f:
            f.write(fake_pe())
        p["settings"].set("game_dir", game)
        self.cloud = CloudServer()
        service = p["cloud_service"]
        service.call, service.poll_s = self.cloud.call, 0.01
        p["account_service"].state, p["account_service"].valid_access = A.SIGNED_IN, lambda: "tok"
        p["account"].changed.emit()
        p["tweaks"].service._patch = lambda *_a: None
        self.questions = []
        p["dialog"].auto = lambda kind, title, body: self.questions.append(title) or True
        return p

    def idle(self):
        self.assertTrue(pump(until=lambda: not self.p["cloud_service"].busy and self.p["tasks"].active_count() == 0, limit=20000))
        pump(50)

    def click(self, name):
        item = self.lst(name)
        self.assertTrue(item.isVisible() and item.isEnabled(), name)
        item.clicked.emit()
        pump(30)

    def open_settings(self):
        from PySide6.QtCore import QMetaObject
        QMetaObject.invokeMethod(self.win, "openSettings")
        pump(150)

    def test_the_chosen_character_is_uploaded_and_a_download_goes_into_it(self):
        p = self.start()
        wtf = os.path.join(p["settings"].get("game_dir"), "WTF", "Account")

        def put(who, text, age=0):
            path = os.path.join(wtf, *who.split("/"), "chat-cache.txt")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\r\n") as f:
                f.write(text)
            for each in (path, os.path.dirname(path)):
                os.utime(each, (os.path.getmtime(each) - age,) * 2)
            return path
        main = put("SIGNIN/Nzoth/Murasaki", "VERSION 2\n\nmine\n", age=1000)
        other = put("SECOND/Yshaarj/Nue", "VERSION 2\n\nother\n")
        service = p["cloud_service"]
        self.open_settings()
        service.set_enabled(True)
        pump(50)
        self.assertEqual(service.character, "SECOND/Yshaarj/Nue")                  # the one played last, until chosen
        self.lst("cloudCharacterSelect").chosen.emit("SIGNIN/Nzoth/Murasaki")
        pump(30)
        self.assertEqual(self.lst("cloudCharacterSelect").property("current"), "SIGNIN/Nzoth/Murasaki")
        self.click("cloudBackUpButton")
        self.idle()
        self.assertIn("Nzoth · Murasaki", service.message)
        self.lst("cloudCharacterSelect").chosen.emit("SECOND/Yshaarj/Nue")
        pump(30)
        self.click("cloudRestoreButton")
        self.idle()
        self.assertIn("game:chat", service.chosen)
        service.restore()
        self.idle()
        for path in (main, other):
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "VERSION 2\n\nmine\n")

    def test_the_section_is_off_and_backs_up_only_when_the_button_is_pressed(self):
        self.start()
        self.open_settings()
        self.assertFalse(self.lst("cloudSyncToggle").property("checked"))
        self.assertFalse(self.lst("cloudBackUpButton").isVisible())
        self.lst("cloudSyncToggle").toggled.emit()
        pump(50)
        self.assertEqual(self.cloud.calls, [])
        self.click("cloudBackUpButton")
        self.idle()
        self.assertIn("Uploaded", self.lst("cloudSyncMessage").property("text"))
        self.assertEqual(self.cloud.copies["tok"]["manifest"]["prefs"]["time_format"], "24")
        self.assertEqual(self.qml_errors(), [])

    def test_the_preview_shows_every_item_and_restores_the_ticked_ones(self):
        p = self.start()
        self.cloud.copies["tok"] = {"revision": 7, "updated": 1767000000000, "manifest": MANIFEST}
        p["cloud_sync"].enabled = True
        self.open_settings()
        self.click("cloudRestoreButton")
        self.idle()
        self.assertTrue(self.lst("cloudSyncOverlay").isVisible())
        rows = {i["key"]: i for i in p["cloud_sync"].lm._items}
        self.assertTrue(rows["mods:dxvk"]["can"] and rows["mods:dxvk"]["chosen"])
        self.assertTrue(rows["addons:pfui"]["can"] and not rows["addons:pfui"]["chosen"])     # not the repository in EqUpdater's list
        self.assertFalse(rows["addons:handmade"]["can"] or rows["prefs:badskin"]["can"])
        shown = {i.objectName() for i in walk(self.win.contentItem()) if i.objectName().startswith("cloudItem:") and i.isVisible()}
        self.assertIn("cloudItem:addons:pfui", shown)
        self.assertNotIn("cloudItem:addons:handmade", shown)
        self.lst("cloudItem:mods:dxvk").toggled.emit()
        self.click("cloudConfirmButton")
        self.idle()
        self.assertEqual({k: v for k, v in p["cloud_service"].results.items() if v}, {})
        s = p["settings"]
        self.assertEqual([s.get(k) for k in ("time_format", "pause_when_unfocused", "font_override", "animated_background", "discord_share")],
                         ["12", True, "arial", False, False])
        self.assertTrue(p["general"].clearWdb and p["mpq"].ignoreSpeech)
        self.assertEqual((p["general"].afterLaunch, p["tweaks"].service.values["farClip"]), ("close", 777))
        self.assertEqual(os.listdir(os.path.join(s.get("game_dir"), "Interface", "AddOns")), [])
        self.assertFalse(self.lst("cloudConfirmButton").isVisible())
        self.click("cloudCloseButton")
        self.assertFalse(p["cloud_sync"].isOpen)
        self.assertEqual(self.qml_errors(), [])

    def test_load_screen_art_is_restored_only_when_it_is_set_up(self):
        from equpdater.core import loadingscreens
        p = self.start()
        game = p["settings"].get("game_dir")
        os.makedirs(os.path.join(game, "Data"))
        with open(os.path.join(game, "dlls.txt"), "wb") as f:
            f.write(b"VfPatcher.dll\r\n")
        self.cloud.copies["tok"] = {"revision": 7, "updated": 1, "manifest": {"format": 1, "prefs": {"custom_splash": True}}}

        def offline(_name):
            raise OSError("offline")
        for fetch, works in ((offline, False), (season(), True)):
            p["settings"].set("custom_splash", False)
            self.engine.rootContext().contextProperty("splash").fetch = fetch
            p["cloud_service"].preview()
            self.idle()
            p["cloud_service"].restore()
            self.idle()
            self.assertEqual(p["cloud_service"].results["prefs:custom_splash"] == "", works)
            self.assertEqual(bool(loadingscreens.installed(game)), works)
            p["cloud_service"].close()

    def test_every_preference_can_be_set(self):
        from equpdater import config
        from equpdater.core import cloudsync
        p = self.start()
        values = {"skin": "minimal-dark", "font_override": "opendyslexic", "time_format": "12", "after_game_start": "minimize"}
        for key in cloudsync.PREFS:
            value = values.get(key, True)
            p["cloud_service"].set_pref(key, value)
            pump(until=lambda: p["tasks"].active_count() == 0, limit=3000)
            self.assertEqual(cloudsync.read_prefs(config.load_config(), p["settings"].data)[key], value, key)

    def test_signed_out_the_buttons_are_off_and_say_why(self):
        from equpdater.core import account as A
        p = self.start()
        p["cloud_sync"].enabled = True
        p["account_service"].state = A.SIGNED_OUT
        p["account"].changed.emit()
        self.open_settings()
        self.assertFalse(self.lst("cloudBackUpButton").isEnabled())
        self.assertIn("Sign in", self.lst("cloudSyncMessage").property("text"))


del Base
