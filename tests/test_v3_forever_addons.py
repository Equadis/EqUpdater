"""Addons that come as packages from GitHub releases, for the Forever client: against a pretend GitHub, in a pretend install."""

import io
import json
import os
import re
import stat
import sys
import threading
import unittest
import urllib.error
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from equpdater import config  # noqa: E402
from equpdater.core import addon_releases as R, addons as A, addons_ops, clients, fileops, mods as M  # noqa: E402
from equpdater.core.addons_service import AddonsService  # noqa: E402
from equpdater.core.custom_service import CustomSourceService  # noqa: E402
from equpdater.core.forever_addons import ADDONS  # noqa: E402
from equpdater.core.tasks import TaskManager  # noqa: E402
from tests.clients_env import tree, write  # noqa: E402
from tests.test_v3_clients import Case  # noqa: E402

TOC = "## Interface: 110200, 16001\n## Title: %s\n## Notes: Boss timers\n"


def package(*folders, links=(), **files) -> bytes:
    """A release zip: a .toc for each folder, and ``files`` {path: text}."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in folders:
            z.writestr(f"{n}/{n}.toc", TOC % n)
        for path, text in files.items():
            z.writestr(path, text)
        for path in links:
            info = zipfile.ZipInfo(path)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, "../../../WTF")
    return buf.getvalue()


class GitHub:
    """Answers the three requests: the newest tag (github.com), the newest release (the API) and a download."""

    def __init__(self):
        self.releases, self.asked, self.limited = {}, [], False

    def publish(self, repo, tag, date, name, data, **more):
        self.releases[repo] = {"tag_name": tag, "published_at": date, "assets": [
            {"name": name, "size": len(data), "browser_download_url": f"https://github.com/{repo}/releases/download/{tag}/{name}", **more}],
            "data": data}

    def __call__(self, req, timeout=None, allowed_hosts=None):
        url = req.full_url
        self.asked.append(url)
        repo = "/".join(re.search(r"github\.com/(?:repos/)?([^/]+)/([^/]+)", url).groups())
        rel = self.releases.get(repo)
        api = url.startswith("https://api.")
        if api and self.limited:
            raise urllib.error.HTTPError(url, 429, "limit", {"X-RateLimit-Reset": "1700000000"}, io.BytesIO())
        if rel is None:
            raise urllib.error.HTTPError(url, 404, "no", {}, io.BytesIO())
        body = json.dumps({k: v for k, v in rel.items() if k != "data"}).encode() if api else rel["data"] if "/download/" in url else b""
        answer = io.BytesIO(body)
        answer.headers = {}
        answer.geturl = lambda: f"https://github.com/{repo}/releases/tag/{rel['tag_name']}"
        return answer

    def count(self, part):
        return sum(part in u for u in self.asked)


class ReleaseCase(Case):
    REPO = "BigWigsMods/BigWigs"

    def setUp(self):
        super().setUp()
        self.github = GitHub()
        A.ADDON_LOOKUP_FAILURES.clear()
        for p in (mock.patch.object(M, "secure_urlopen", self.github), mock.patch.object(A, "secure_urlopen", self.github),
                  mock.patch.object(addons_ops, "fetch_addons_catalog", self.fail)):
            p.start()
            self.addCleanup(p.stop)
        self.use(clients.FOREVER)
        self.assertEqual(self.general.change_game_dir(self.root), "")
        self.home = os.path.join(self.forever, "Interface", "AddOns")
        self.service = AddonsService(self.host, TaskManager(1))
        self.publish("v432", "2026-01-01T00:00:00Z", package("BigWigs", "BigWigs_Core", "BigWigs_Old", **{"BigWigs/a.lua": "1"}))
        self.check()

    def finish(self, what=None):
        """An install ends by starting a check, on another thread: wait for the last of them."""
        while running := [t for t in threading.enumerate() if t.name.endswith("(worker)")]:
            for t in running:
                t.join(30)
                self.assertFalse(t.is_alive(), "still busy")

    def publish(self, tag, date, data, name=None, **more):
        self.github.publish(self.REPO, tag, date, name or f"BigWigs-{tag}.zip", data, **more)

    def check(self, force=True):
        self.host._addons_verify(force=force)
        self.finish()

    def rows(self):
        return {r["key"]: r for r in self.service.build_items(self.service._snapshot(), "", {})}

    def row(self, folder="BigWigs"):
        return self.rows().get("a:" + folder)

    def install(self, folder="BigWigs"):
        self.service.install(folder)
        self.finish()

    def installed(self):
        """The folders in AddOns, without the hand-made one of the pretend install."""
        return sorted(set(os.listdir(self.home)) - {"Handmade"})

    def text(self, *path):
        with open(os.path.join(self.home, *path), encoding="utf-8") as f:
            return f.read()

    def records(self):
        return config.load_config().get("addons", {})

    def backups(self):
        return sorted({os.path.basename(p) for p in tree(config.BACKUP_DIR)})


class TestTheList(ReleaseCase):
    def test_it_is_offered_for_forever_only_with_a_title_and_a_description(self):
        rows = [r for r in self.rows().values() if r.get("section") == "AVAILABLE"]
        self.assertEqual({r["id"] for r in rows}, {a.folder for a in ADDONS})
        self.assertTrue(all(r["description"] and r["primary"] == "install" and not r["recommended"] for r in rows))
        self.assertIn("Deadly Boss Mods", self.row("DBM-Core")["titleHtml"])
        self.assertEqual(clients.CLASSIC.release_addons, ())
        self.assertEqual(self.github.asked, [], "looking at the list asks nobody")

    def test_each_entry_is_one_addon(self):
        self.assertEqual(len({a.folder for a in ADDONS}), len(ADDONS))
        self.assertEqual(len({a.repo for a in ADDONS}), len(ADDONS))


class TestInstallUpdateRemove(ReleaseCase):
    def test_a_package_of_many_folders_is_one_row(self):
        self.install()
        self.assertEqual(self.installed(), ["BigWigs", "BigWigs_Core", "BigWigs_Old"])
        self.assertEqual({k for k in self.rows() if "BigWigs" in k}, {"a:BigWigs"})
        row = self.row()
        self.assertEqual((row["section"], row["description"], row["primary"], row["problem"]), ("MANAGED", "Boss timers", "", ""))
        self.assertEqual(self.dialogs.asked, [])
        self.assertFalse(os.path.exists(os.path.join(self.forever, M.STAGING_NAME)))

    def test_the_addons_folder_is_made_when_there_is_none(self):
        import shutil
        shutil.rmtree(os.path.join(self.forever, "Interface"))
        self.install()
        self.assertIn("BigWigs", self.installed())

    def test_an_update_replaces_the_whole_package_and_takes_dropped_folders_along(self):
        self.install()
        self.publish("v432.1", "2026-01-05T00:00:00Z", package("BigWigs", "BigWigs_Core", "BigWigs_New", **{"BigWigs/b.lua": "2"}))
        self.check()
        self.assertEqual((self.row()["primary"], self.row()["statusTip"]), ("update", "v432 → v432.1"))
        self.assertEqual(self.service.footer()[1], "update")
        self.service.update_all()
        self.finish()
        self.assertEqual(self.installed(), ["BigWigs", "BigWigs_Core", "BigWigs_New"])
        self.assertEqual(sorted(os.listdir(os.path.join(self.home, "BigWigs"))), ["BigWigs.toc", "b.lua"])
        self.assertEqual(self.row()["primary"], "")
        self.assertEqual(self.dialogs.asked, [])

    def test_an_earlier_release_or_one_with_lower_numbers_is_never_an_update(self):
        self.publish("4.1.12", "2026-02-01T00:00:00Z", package("BigWigs"), "BigWigs-v4.1.12.zip")
        self.check()
        self.install()
        for tag, date in (("4.1.11", "2026-01-01T00:00:00Z"), ("2.9.37", "2026-03-01T00:00:00Z")):
            self.publish(tag, date, package("BigWigs", **{"BigWigs/old.lua": "x"}), f"BigWigs-v{tag}.zip")
            self.check()
            self.assertEqual(self.host._addons_status["addons"]["BigWigs"]["status"], "localNewer", tag)
            self.service.update_all()
            self.service.install("BigWigs")                                # not even when it is asked for outright
            self.finish()
            self.assertEqual(self.records()["BigWigs"]["sha"], "4.1.12")
            self.assertFalse(os.path.exists(os.path.join(self.home, "BigWigs", "old.lua")))

    def test_remove_names_and_deletes_every_folder_of_the_package_and_no_other(self):
        self.install()
        write(os.path.join(self.home, "BigWigs_Mine", "BigWigs_Mine.toc"), "x")
        with mock.patch.object(self.dialogs, "ask_yes_no", return_value=True) as ask:
            self.service.remove("BigWigs")
        self.assertIn("BigWigs_Core, BigWigs_Old", ask.call_args[0][1])
        self.assertEqual(self.installed(), ["BigWigs_Mine"])
        self.assertNotIn("BigWigs", self.records())
        self.check()
        self.assertEqual(self.row()["section"], "AVAILABLE")

    def test_an_addon_that_left_the_list_is_still_looked_after(self):
        self.install()
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs"))
        with mock.patch.object(clients, "_active", clients.FOREVER.__class__(**{**vars(clients.FOREVER), "release_addons": ()})):
            self.check()
            self.assertEqual(self.row()["primary"], "update")


class TestOtherPeoplesFolders(ReleaseCase):
    def test_a_folder_put_there_by_hand_is_replaced_only_after_a_yes_and_a_copy_is_kept(self):
        write(os.path.join(self.home, "BigWigs_Core", "mine.lua"), "mine")
        before = tree(self.home)
        self.dialogs.yes = False
        self.install()
        self.assertEqual(self.dialogs.asked, [("yes_no", "Replace addon folders?")])
        self.assertEqual((tree(self.home), self.records()), (before, {}))
        self.dialogs.yes = True
        self.install()
        self.assertEqual(self.installed(), ["BigWigs", "BigWigs_Core", "BigWigs_Old"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "BigWigs_Core", "mine.lua")))
        self.assertEqual(self.backups(), ["mine.lua"])

    def test_nothing_is_replaced_when_the_copy_cannot_be_kept(self):
        write(os.path.join(self.home, "BigWigs_Core", "mine.lua"), "mine")
        before = tree(self.home)
        with mock.patch.object(M, "backup_component", return_value=None):
            self.install()
        self.assertEqual(tree(self.home), before)
        self.assertIn("BigWigs_Core", self.row()["problem"])

    def test_a_listed_addon_installed_by_hand_is_shown_as_the_players_until_they_hand_it_over(self):
        write(os.path.join(self.home, "BigWigs", "BigWigs.toc"), TOC % "BigWigs")
        self.check()
        self.assertEqual((self.row()["section"], self.row()["primary"]), ("INSTALLED LOCALLY", "manage"))
        self.assertEqual(self.host._found_addons(), [], "never part of the question about everything found here")
        self.service.update_all()
        self.finish()
        self.assertEqual((self.installed(), self.dialogs.asked), (["BigWigs"], []))
        self.service.click_status("BigWigs", "manage")
        self.finish()
        self.assertEqual((self.row()["section"], len(self.dialogs.asked)), ("MANAGED", 1))

    def test_a_changed_package_is_held_back_and_replace_keeps_a_copy(self):
        self.install()
        write(os.path.join(self.home, "BigWigs_Core", "edit.lua"), "mine")
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs", "BigWigs_Core"))
        self.check()
        self.assertTrue(self.row()["modified"] and self.row()["offersReplace"])
        self.service.update_all()
        self.finish()
        self.assertEqual(self.text("BigWigs_Core", "edit.lua"), "mine")
        self.service.force_replace("BigWigs")
        self.finish()
        self.assertEqual(self.dialogs.asked, [("ok_cancel", "Replace BigWigs?")])
        self.assertEqual(self.installed(), ["BigWigs", "BigWigs_Core"])
        self.assertIn("edit.lua", self.backups())

    def test_one_edited_between_the_check_and_the_update_is_asked_about(self):
        self.install()
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs", "BigWigs_Core"))
        self.check()
        write(os.path.join(self.home, "BigWigs_Core", "edit.lua"), "mine")
        self.dialogs.yes = False
        self.service.update_all()
        self.finish()
        self.assertEqual(self.dialogs.asked, [("yes_no", "Replace addon folders?")])
        self.assertEqual(self.text("BigWigs_Core", "edit.lua"), "mine")

    def test_after_stop_managing_the_files_are_the_players(self):
        self.install()
        self.service.release("BigWigs")
        self.finish()
        self.assertEqual(self.row()["section"], "INSTALLED LOCALLY")
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs"))
        before = tree(self.home)
        self.dialogs.yes = False
        self.service.click_status("BigWigs", "manage")
        self.finish()
        self.assertEqual(tree(self.home), before)


class TestGitAddonsBesideThem(ReleaseCase):
    def test_one_added_from_git_stays_a_git_addon_even_under_a_listed_name(self):
        write(os.path.join(self.home, "BigWigs", "BigWigs.toc"), TOC % "BigWigs")
        saved = config.new_addon_record(managed=True, git="https://github.com/someone/BigWigs", sha="a" * 40, custom_source=True,
                                        content_hash=R.folder_hash(os.path.join(self.home, "BigWigs")))
        config.update_config(lambda c: c.setdefault("addons", {}).__setitem__("BigWigs", saved))
        with mock.patch.object(addons_ops, "addon_remote_sha", lambda *a, **k: "a" * 40):
            self.check()
        self.assertEqual((self.row()["section"], self.row()["primary"], self.row()["switch"]), ("MANAGED", "", False))
        self.assertEqual(self.records()["BigWigs"], saved)

    def test_the_link_of_a_listed_addon_installs_its_package(self):
        self.assertEqual(CustomSourceService(self.host, TaskManager(1)).install_addon("https://github.com/bigwigsmods/bigwigs.git"), "")
        self.finish()
        self.assertEqual(self.installed(), ["BigWigs", "BigWigs_Core", "BigWigs_Old"])

    def test_a_fork_does_not_overwrite_an_installed_package(self):
        self.install()
        before = tree(self.home)
        self.assertIn("BigWigs", CustomSourceService(self.host, TaskManager(1)).install_addon("https://github.com/someone/BigWigs"))
        self.finish()
        self.assertEqual(tree(self.home), before)


class TestBadPackages(ReleaseCase):
    def test_nothing_of_an_unsafe_archive_is_unpacked(self):
        cases = {"up": {"BigWigs/../../../evil.lua": "x"}, "root": {"/evil.lua": "x"}, "drive": {"C:/evil/evil.toc": "x"},
                 "backslash": {"BigWigs\\..\\..\\evil.lua": "x"}, "stream": {"BigWigs/a.lua:evil": "x"}, "device": {"BigWigs/nul.lua": "x"},
                 "dots": {"BigWigs/evil./a.lua": "x"}}
        before = tree(self.root)
        for name, files in cases.items():
            self.publish("v1", "2026-01-01T00:00:00Z", package("BigWigs", **files))
            config.update_config(lambda c: c.pop(R.CACHE, None))
            self.install()
            self.assertEqual(tree(self.root), before, name)
            self.assertEqual(self.row()["problemSeverity"], "error", name)
        self.publish("v1", "2026-01-01T00:00:00Z", package("BigWigs", links=["BigWigs/link"]))
        self.install()
        self.assertEqual(tree(self.root), before)

    def test_only_addon_folders_are_taken(self):
        self.publish("v1", "2026-01-01T00:00:00Z", package("BigWigs", "Blizzard_AuctionUI", **{"README.md": "x", "docs/a.txt": "x"}))
        self.install()
        self.assertEqual(self.installed(), ["BigWigs"])

    def test_a_package_that_does_not_name_this_client_leaves_the_installed_one(self):
        self.install()
        before = tree(self.home)
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs_Core", **{"BigWigs/BigWigs.toc": "## Interface: 120100\n"}))
        self.check()
        self.service.update_all()
        self.finish()
        self.assertEqual((tree(self.home), self.records()["BigWigs"]["sha"]), (before, "v432"))
        self.assertIn(("yes_no", "Failed to update BigWigs"), self.dialogs.asked)

    def test_a_download_that_is_not_the_published_file_is_refused(self):
        self.publish("v1", "2026-01-01T00:00:00Z", package("BigWigs"), digest="sha256:" + "0" * 64)
        self.install()
        self.assertEqual(self.installed(), [])

    def test_a_swap_that_fails_half_way_is_undone(self):
        self.install()
        before = tree(self.home)
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs", "BigWigs_Core", **{"BigWigs/b.lua": "2"}))
        self.check()
        real = fileops.replace

        def locked(src, dst, **kw):
            if os.path.basename(os.path.dirname(src)) == "new" and src.endswith("BigWigs_Core"):
                raise PermissionError(13, "in use", dst)
            return real(src, dst, **kw)
        with mock.patch.object(fileops, "replace", locked):
            self.service.update_all()
            self.finish()
        self.assertEqual((tree(self.home), self.records()["BigWigs"]["sha"]), (before, "v432"))
        self.assertFalse(os.path.exists(os.path.join(self.forever, M.STAGING_NAME)))

    def test_a_swap_that_was_cut_off_is_put_right_by_the_next_install(self):
        self.install()
        aside = os.path.join(self.forever, M.STAGING_NAME, "addon-BigWigs", "old")
        os.makedirs(aside)
        os.rename(os.path.join(self.home, "BigWigs"), os.path.join(aside, "BigWigs"))
        self.check()
        self.install()
        self.assertEqual(self.installed(), ["BigWigs", "BigWigs_Core", "BigWigs_Old"])
        self.assertEqual(self.dialogs.asked, [])


class TestAskingGitHub(ReleaseCase):
    def test_an_unchanged_release_costs_no_api_request(self):
        self.install()
        self.assertEqual(self.github.count("api.github.com"), 1)
        self.check()
        self.check()
        self.assertEqual(self.github.count("api.github.com"), 1)

    def test_a_reached_limit_is_said_on_the_row_and_changes_nothing(self):
        self.install()
        self.publish("v433", "2026-01-05T00:00:00Z", package("BigWigs"))
        self.github.limited = True
        before = tree(self.home)
        self.check()
        self.assertEqual(self.row()["primary"], "retry")
        self.assertIn("API rate limit", self.row()["problem"])
        self.assertEqual((self.dialogs.asked, tree(self.home)), ([], before))
        self.github.limited = False
        self.check()
        self.assertEqual(self.row()["primary"], "update")

    def test_an_install_at_the_limit_says_so(self):
        self.github.limited = True
        self.install()
        self.assertIn("limiting requests", self.row()["problem"])
        self.assertFalse(os.path.exists(os.path.join(self.forever, M.STAGING_NAME)))
        self.assertEqual(self.installed(), [])

    def test_installed_packages_are_listed_before_github_answers(self):
        self.install()
        self.host._addons_status = {"state": "idle", "addons": {}, "available": []}
        shown = []

        def slow(*a, **k):
            shown.append(sorted(self.host._addons_status["addons"]))
            raise OSError("no answer")
        with mock.patch.object(M, "secure_urlopen", slow):
            self.check()
        self.assertEqual(shown[0], ["BigWigs", "Handmade"])


if __name__ == "__main__":
    unittest.main()
