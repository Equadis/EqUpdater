"""Key bindings, chat settings and CAW's settings in cloud sync: what leaves this computer, and what a restore writes."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from equpdater import config
from equpdater.core import cloudsync_game as G

CHAT = "VERSION 2\n\nCHANNELS\nLFT\nEND\n"
BINDS = "bind W MOVEFORWARD\nbind SHIFT-R MULTIACTIONBAR1BUTTON3\n"
CAWDB = 'CawDPSMeterDB = {\n\t["height"] = 120,\n\t["on"] = true, -- [1]\n\t{\n\t\t"a}b",\n\t}, -- [2]\n}\n'
CAWCHAR = 'CawDPSMeterCharDB = {\n\t["x"] = -1.5,\n}\n'


class Wtf(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.here, self.there = os.path.join(self.root, "a"), os.path.join(self.root, "b")
        backups = mock.patch.object(config, "BACKUP_DIR", os.path.join(self.root, "backups"))
        backups.start()
        self.addCleanup(backups.stop)
        self.put(self.here, "SIGNIN/bindings-cache.wtf", BINDS)
        self.put(self.here, "SIGNIN/SavedVariables/CawDPSMeter.lua", CAWDB + "CawDPSMeterLog = {\n\t\"private\",\n}\n")
        self.put(self.here, "SIGNIN/Nzoth/Murasaki/chat-cache.txt", CHAT)
        self.put(self.here, "SIGNIN/Nzoth/Murasaki/SavedVariables/CawDPSMeter.lua", CAWCHAR)
        self.put(self.here, "SECOND/Nzoth/Murasaki/chat-cache.txt", "VERSION 2\n\nother account\n")

    def put(self, wtf, path, text):
        full = os.path.join(wtf, "Account", *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)

    def get(self, wtf, path):
        with open(os.path.join(wtf, "Account", *path.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_every_account_and_character_can_be_chosen(self):
        self.assertEqual(sorted(G.characters(self.here)), ["SECOND/Nzoth/Murasaki", "SIGNIN/Nzoth/Murasaki"])

    def test_the_chosen_character_travels_without_the_sign_in_name_or_caws_logs(self):
        section = G.read(self.here, "SIGNIN/Nzoth/Murasaki")
        self.assertEqual(section["from"], "Nzoth/Murasaki")
        files = G.checked(json.loads(json.dumps(section)))
        self.assertNotIn("SIGNIN", json.dumps(section) + json.dumps(files))
        self.assertEqual(files["bindings"], {"account": BINDS})
        self.assertEqual(files["caw"], {"account": CAWDB, "character": CAWCHAR})
        self.assertEqual(files["chat"], {"character": CHAT})

    def test_a_restore_writes_to_the_chosen_character_only_and_keeps_the_rest_and_a_copy(self):
        to = "OTHER/Yshaarj/Nue"
        self.put(self.there, "OTHER/SavedVariables/CawDPSMeter.lua",
                 "CawDPSMeterDB = {\n}\nCawDPSMeterLog = {\n\t\"mine\",\n}\n")
        self.put(self.there, "OTHER/bindings-cache.wtf", "bind W JUMP\n")
        self.put(self.there, "OTHER/Yshaarj/Nue/chat-cache.txt", "VERSION 2\n")
        self.put(self.there, "OTHER/Yshaarj/Alt/chat-cache.txt", "VERSION 2\n")
        files = G.checked(G.read(self.here, "SIGNIN/Nzoth/Murasaki"))
        for kind in G.KINDS:
            G.write(self.there, to, kind, G.differing(self.there, to, kind, files[kind]))
            self.assertEqual(G.differing(self.there, to, kind, files[kind]), {}, kind)   # a second look finds nothing to do
        self.assertEqual(self.get(self.there, "OTHER/bindings-cache.wtf"), BINDS)
        self.assertEqual(self.get(self.there, "OTHER/Yshaarj/Nue/chat-cache.txt"), CHAT)
        self.assertEqual(self.get(self.there, "OTHER/Yshaarj/Alt/chat-cache.txt"), "VERSION 2\n")
        merged = self.get(self.there, "OTHER/SavedVariables/CawDPSMeter.lua")
        self.assertIn('["height"] = 120', merged)
        self.assertIn('"mine"', merged)
        kept = [f for _r, _d, names in os.walk(config.BACKUP_DIR) for f in names]
        self.assertEqual(sorted(kept), ["CawDPSMeter.lua", "bindings-cache.wtf", "chat-cache.txt"])
        with self.assertRaises(OSError):
            G.write(self.there, "../x/y", "chat", files["chat"])

    def test_nothing_that_could_run_or_leave_the_folder_is_accepted(self):
        for evil in ('CawDPSMeterDB = { os.exit() }\n', 'CawDPSMeterDB = 1\nRunScript("x")\n', 'Other = {}\n',
                     'CawDPSMeterDB = { a = function() end }\n', 'CawDPSMeterDB = { [f()] = 1 }\n',
                     'CawDPSMeterDB = [[x]]\n', 'CawDPSMeterDB = x\n'):
            self.assertFalse(G.valid("caw", "account", evil), evil)
        self.assertFalse(G.valid("bindings", "account", "bind W JUMP\nrun evil\n"))
        self.assertIsNone(G._unpack(G._pack("x" * (G.MAX_FILE + 1))))


if __name__ == "__main__":
    unittest.main()
