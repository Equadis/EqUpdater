"""A renamed addon folder stays managed (issue 8), and a .toc is found whatever its capital letters (issue 6)."""
import os
import tempfile
import unittest

from equpdater.core import addons as A
from equpdater.hashing import folder_hash


class Folders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def addon(self, folder, body=b"a", toc=None):
        os.makedirs(os.path.join(self.root, folder), exist_ok=True)
        with open(os.path.join(self.root, folder, toc or folder + ".toc"), "wb") as f:
            f.write(body)
        return folder_hash(os.path.join(self.root, folder))

    def rename(self, old, new):
        os.rename(os.path.join(self.root, old), os.path.join(self.root, new))

    def record(self, installed):
        return {"managed": True, "git": "https://github.com/o/r", "content_hash": installed}


class TestRenamed(Folders):
    def test_a_renamed_folder_is_recognised_by_its_files(self):
        records = {"pfUI-Octo": self.record(self.addon("pfUI-Octo", toc="pfUI.toc"))}
        self.assertEqual(A.renamed_addons(self.root, records), {})
        self.rename("pfUI-Octo", "pfUI")
        self.assertEqual(A.renamed_addons(self.root, records), {"pfUI-Octo": "pfUI"})

    def test_it_takes_over_the_record_of_what_used_to_be_there(self):
        records = {"pfUI-Octo": self.record(self.addon("pfUI-Octo", toc="pfUI.toc")),
                   "pfUI": self.record("the addon that was here before")}
        self.rename("pfUI-Octo", "pfUI")
        self.assertEqual(A.renamed_addons(self.root, records), {"pfUI-Octo": "pfUI"})

    def test_edited_copied_or_unmanaged_folders_are_left_alone(self):
        installed = self.addon("One", toc="x.toc")
        records = {"One": self.record(installed)}
        self.rename("One", "Two")
        self.addon("Two", body=b"edited", toc="x.toc")
        self.assertEqual(A.renamed_addons(self.root, records), {})
        self.addon("Two", toc="x.toc")
        self.addon("Three", toc="x.toc")                       # two identical copies: no guessing
        self.assertEqual(A.renamed_addons(self.root, records), {})
        self.assertEqual(A.renamed_addons(self.root, {"One": {**records["One"], "managed": False}}), {})


class TestToc(Folders):
    def test_capital_letters_do_not_matter(self):
        self.addon("Atlas", toc="atlas.TOC")
        found = A.find_toc(os.path.join(self.root, "Atlas"), "Atlas")
        self.assertTrue(found and os.path.isfile(found))

    def test_another_name_is_still_missing(self):
        self.addon("Atlas", toc="Other.toc")
        self.assertIsNone(A.find_toc(os.path.join(self.root, "Atlas"), "Atlas"))


if __name__ == "__main__":
    unittest.main()
