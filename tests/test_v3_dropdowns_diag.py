"""Dropdown behaviour, the Classic still background, and the one Troubleshooting window with its Game Diagnostics.
Automated (offscreen Qt, real mouse and key events through QTest); no game, no network."""

import os
import shutil
import tempfile
import unittest
import zipfile

from tests.test_v3_beta2_ui import ROOT, SKIN_IDS, UI, item_with_text, rect
from tests.test_v3_qt import HAVE_QT, pump, walk
from tests.test_v3_social_qt import find

if HAVE_QT:
    from PySide6.QtCore import QMetaObject, QPoint, QPointF, Qt, QUrl
    from PySide6.QtTest import QTest

SELECTS = ("skinSelect", "fontSelect", "languageSelect")


class D(UI):
    def open_lists(self):
        return [i for i in walk(self.win.property("contentItem"))
                if i.objectName() == "selectList" and i.isVisible() and i.parentItem() is not None and i.height() > 0]

    def opened(self, name):
        return bool(find(self.win, name).property("opened"))

    def tap(self, item, dx=None, dy=None):
        pt = item.mapToScene(QPointF(item.width() / 2 if dx is None else dx, item.height() / 2 if dy is None else dy))
        QTest.mouseClick(self.win, Qt.LeftButton, Qt.NoModifier, QPoint(int(pt.x()), int(pt.y())))
        pump(300)

    def key(self, key):
        QTest.keyClick(self.win, key)
        pump(250)

    def scroll_to(self, name, where):
        """Put a select at the top, middle or bottom of Settings' visible area."""
        sel = find(self.win, name)
        y = sel.mapToItem(self.flick.property("contentItem"), QPointF(0, 0)).y()
        vh = self.flick.property("height")
        target = {"top": y - 20, "middle": y - vh / 2, "bottom": y - vh + 60}[where]
        top = max(0.0, self.flick.property("contentHeight") - vh)
        self.flick.setProperty("contentY", min(max(0.0, target), top))
        pump(150)


class TestToggle(D):
    def test_first_click_opens_second_closes_for_every_selector(self):
        self.start()
        self.open_settings()
        for name in SELECTS:
            self.scroll_to(name, "middle")
            sel = find(self.win, name)
            self.tap(sel)
            self.assertTrue(self.opened(name), name)
            self.assertEqual(len(self.open_lists()), 1, name)
            self.tap(sel)                                                     # the second click closes: it does not reopen
            self.assertFalse(self.opened(name), name)
            self.assertEqual(self.open_lists(), [], name)
            self.tap(sel)                                                     # and a third opens again
            self.assertTrue(self.opened(name), name)
            self.tap(sel)
            self.assertFalse(self.opened(name), name)
        self.assertTrue(self.overlay.property("visible"))

    def test_a_click_elsewhere_closes_it_and_settings_stays_open(self):
        self.start()
        self.open_settings()
        self.scroll_to("skinSelect", "middle")
        self.tap(find(self.win, "skinSelect"))
        self.assertTrue(self.opened("skinSelect"))
        self.tap(item_with_text(self.overlay, "Skin"))                        # the row's label: outside the drop-down
        self.assertFalse(self.opened("skinSelect"))
        self.assertTrue(self.overlay.property("visible"))

    def test_escape_closes_the_dropdown_first_then_settings(self):
        self.start()
        self.open_settings()
        self.scroll_to("fontSelect", "middle")
        self.tap(find(self.win, "fontSelect"))
        self.assertTrue(self.opened("fontSelect"))
        self.key(Qt.Key_Escape)
        self.assertFalse(self.opened("fontSelect"))
        self.assertTrue(self.overlay.property("visible"))                     # only the dropdown closed
        self.key(Qt.Key_Escape)
        self.assertFalse(self.overlay.property("visible"))

    def test_choosing_an_option_applies_it_and_closes(self):
        p = self.start()
        self.open_settings()
        self.scroll_to("skinSelect", "middle")
        self.choose("skinSelect", "minimal-light")
        self.assertFalse(self.opened("skinSelect"))
        self.assertEqual(p["settings_bridge"].currentSkin, "minimal-light")
        self.assertTrue(self.overlay.property("visible"))

    def test_opening_another_dropdown_closes_the_first(self):
        self.start()
        self.win.setProperty("height", 1200)                                  # room below the last selector: its list opens downwards
        pump(250)
        self.open_settings()
        self.scroll_to("languageSelect", "bottom")
        self.tap(find(self.win, "languageSelect"))
        self.assertTrue(self.opened("languageSelect"))
        lr = rect(self.open_lists()[0])
        for other in ("skinSelect", "fontSelect"):                            # both lie above that list, uncovered
            r = rect(find(self.win, other))
            self.assertLess(r[3], lr[1], other)
            self.tap(find(self.win, other))                                   # one click on another selector
            self.assertFalse(self.opened("languageSelect"), other)
            self.assertTrue(self.opened(other), other)
            self.assertEqual(len(self.open_lists()), 1, other)
            self.key(Qt.Key_Escape)
            self.assertFalse(self.opened(other), other)
            self.tap(find(self.win, "languageSelect"))                        # and the first one opens again
            self.assertTrue(self.opened("languageSelect"))
        self.key(Qt.Key_Escape)
        self.assertFalse(self.opened("languageSelect"))


class TestOverflow(D):
    def test_every_selector_in_every_skin_stays_inside_the_smallest_window_at_any_scroll_position(self):
        p = self.start()
        problems = []
        for sid in SKIN_IDS:
            p["settings_bridge"].setSkin(sid)
            self.win.setProperty("width", 860)
            self.win.setProperty("height", 600)                              # the smallest supported launcher
            pump(150)
            self.open_settings()
            for name in SELECTS:
                for where in ("top", "middle", "bottom"):
                    self.scroll_to(name, where)
                    sel = find(self.win, name)
                    sr = rect(sel)
                    if sr[1] < 0 or sr[3] > 600:
                        continue                                              # the selector itself is not on screen here
                    self.tap(sel)
                    lists = self.open_lists()
                    if len(lists) != 1:
                        problems.append(f"{sid} {name} {where}: {len(lists)} lists")
                        continue
                    r = rect(lists[0])
                    if r[1] < -0.5 or r[3] > 600.5 or r[0] < -0.5 or r[2] > 860.5:
                        problems.append(f"{sid} {name} {where}: list leaves the window {r}")
                    below = 600 - sr[3]
                    above = sr[1]
                    if r[1] >= sr[3] - 0.5 and r[3] > 600 - 6:
                        problems.append(f"{sid} {name} {where}: runs to the bottom edge")
                    if r[3] <= sr[1] + 0.5 and below > above and lists[0].property("contentHeight") <= below - 12:
                        problems.append(f"{sid} {name} {where}: opened upwards with room below")
                    self.key(Qt.Key_Escape)
            self.key(Qt.Key_Escape)
        self.assertEqual(problems, [])

    def test_it_opens_upwards_near_the_bottom_and_downwards_near_the_top(self):
        self.start()
        self.win.setProperty("height", 600)
        pump(150)
        self.open_settings()
        self.scroll_to("languageSelect", "bottom")
        sel = find(self.win, "languageSelect")
        self.tap(sel)
        lst = self.open_lists()[0]
        sr, lr = rect(sel), rect(lst)
        self.assertLessEqual(lr[3], sr[1] + 0.5)                                 # above the selector
        self.assertTrue(find(self.win, "languageSelect").property("openUp"))
        self.key(Qt.Key_Escape)
        self.key(Qt.Key_Escape)
        self.win.setProperty("height", 900)                                     # room below the skin selector
        pump(250)
        self.open_settings()
        self.scroll_to("skinSelect", "top")
        sel = find(self.win, "skinSelect")
        self.tap(sel)
        lst = self.open_lists()[0]
        self.assertGreaterEqual(rect(lst)[1], rect(sel)[3] - 0.5)                # below it
        self.assertFalse(sel.property("openUp"))

    def test_a_long_list_is_limited_to_the_room_and_scrolls_to_every_option(self):
        self.start()
        self.win.setProperty("height", 600)
        pump(150)
        self.open_settings()
        self.scroll_to("fontSelect", "middle")
        sel = find(self.win, "fontSelect")
        many = [{"id": "o%d" % i, "label": "Option %02d" % i} for i in range(60)]
        sel.setProperty("options", many)
        pump(100)
        self.tap(sel)
        lst = self.open_lists()[0]
        r = rect(lst)
        self.assertGreaterEqual(r[1], 0)
        self.assertLessEqual(r[3], 600.5)
        self.assertGreater(lst.property("contentHeight"), lst.height())          # more than fits: it scrolls
        self.assertTrue(lst.property("interactive"))
        seen = set()
        for _ in range(200):
            for it in walk(lst):
                if it.objectName() == "selectOption" and it.isVisible():
                    ir = rect(it)
                    if ir[1] >= r[1] - 0.5 and ir[3] <= r[3] + 0.5:
                        seen.add(it.property("label"))
            if lst.property("contentY") >= lst.property("contentHeight") - lst.height() - 0.5:
                break
            lst.setProperty("contentY", lst.property("contentY") + lst.height() * 0.8)
            pump(40)
        self.assertEqual(seen, {o["label"] for o in many})                        # every option can be reached

    def test_resizing_the_window_recalculates_the_position(self):
        self.start()
        self.win.setProperty("height", 760)
        pump(150)
        self.open_settings()
        self.scroll_to("languageSelect", "bottom")
        sel = find(self.win, "languageSelect")
        self.tap(sel)
        self.assertEqual(len(self.open_lists()), 1)
        for h in (700, 600):
            self.win.setProperty("height", h)
            pump(300)
            self.scroll_to("languageSelect", "middle")                       # keep the selector in view, as a user would
            pump(300)
            lists = self.open_lists()
            self.assertEqual(len(lists), 1, h)
            r = rect(lists[0])
            self.assertGreaterEqual(r[1], -0.5, h)
            self.assertLessEqual(r[3], h + 0.5, h)
        self.key(Qt.Key_Escape)

    def test_one_shared_component_serves_every_selector(self):
        base = os.path.join(ROOT, "equpdater", "qtui", "qml")
        for dirpath, _d, files in os.walk(base):
            for n in files:
                if n.endswith(".qml") and n not in ("SkinSelect.qml",):
                    with open(os.path.join(dirpath, n), encoding="utf-8") as f:
                        src = f.read()
                    self.assertNotIn("CloseOnPressOutside |", src, n)          # no private dropdown workarounds
        with open(os.path.join(base, "SettingsOverlay.qml"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("SkinSelect {"), 6)      # + Game monitor, After starting game, Message time format


class TestBackground(D):
    def bg_items(self):
        return [i for i in walk(self.win.property("contentItem")) if i.objectName() == "backgroundAnimation"]

    def test_the_setting_has_the_new_text_and_keeps_working(self):
        p = self.start()
        self.open_settings()
        texts = [i.property("text") for i in walk(self.overlay) if isinstance(i.property("text"), str)]
        self.assertIn("Pause animation on loss of focus", texts)
        self.assertNotIn("Pause animation when the window is not focused", texts)
        before = p["settings_bridge"].pauseWhenUnfocused
        self.click(item_with_text(self.overlay, "Pause animation on loss of focus"))
        self.assertNotEqual(p["settings_bridge"].pauseWhenUnfocused, before)
        self.assertTrue(self.overlay.property("visible"))

    def test_the_classic_still_is_a_frame_of_the_animation_not_another_picture(self):
        import json
        from PIL import Image, ImageChops, ImageStat
        theme = json.load(open(os.path.join(ROOT, "skins", "classic-2004", "theme.json"), encoding="utf-8"))
        bg = theme["background"]
        self.assertEqual(bg["static"], "backgrounds/login-2004-still.webp")
        self.assertEqual(bg["animation"], "backgrounds/login-2004.webp")
        still = Image.open(os.path.join(ROOT, "skins", "classic-2004", bg["static"])).convert("RGB")
        anim = Image.open(os.path.join(ROOT, "skins", "classic-2004", bg["animation"]))
        self.assertEqual(still.size, anim.size)                                   # same size, so same aspect ratio and scaling
        best = 1e9
        for i in range(0, anim.n_frames, 4):                                      # it is one of the animation's frames
            anim.seek(i)
            diff = ImageChops.difference(still, anim.convert("RGB"))
            best = min(best, sum(ImageStat.Stat(diff).mean) / 3)
        self.assertLess(best, 3.0)                                                # (lossy WebP: not bit-identical)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "skins", "classic-2004", "backgrounds", "stone-blue.webp")))

    def still_item(self):
        return next(i for i in walk(self.win.property("contentItem")) if i.objectName() == "backgroundStill")

    def test_classic_shows_the_still_when_animation_is_off_and_decodes_nothing(self):
        p = self.start()
        s = p["settings_bridge"]
        s.setSkin("classic-2004")
        s.animatedBackground = True
        pump(900)
        self.assertTrue(any(i.property("playing") for i in self.bg_items()))
        s.animatedBackground = False
        pump(500)
        self.assertFalse(any(i.property("playing") or i.isVisible() for i in self.bg_items()))   # nothing decodes or draws
        still = self.still_item()
        self.assertTrue(still.isVisible())
        self.assertTrue(still.property("source").toString().endswith("login-2004-still.webp"))
        self.assertGreater(still.property("paintedWidth"), 0)                     # loaded and drawn
        with open(os.path.join(ROOT, "equpdater", "qtui", "qml", "EqUi", "Background.qml"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("fillMode: Image.PreserveAspectCrop"), 2)   # still and animation: one crop rule
        w = self.win.property("width")
        self.assertAlmostEqual(still.width(), w, delta=1)

    def test_pause_on_focus_loss_keeps_the_frame_and_resumes_on_return(self):
        p = self.start()
        s = p["settings_bridge"]
        s.setSkin("classic-2004")
        s.animatedBackground = True
        s.pauseWhenUnfocused = True
        pump(900)
        anim = next(i for i in self.bg_items() if i.isVisible())
        self.assertTrue(anim.property("playing"))
        p["app"].setWindowState(False, False)                                     # the window loses focus
        pump(300)
        self.assertFalse(anim.property("playing"))
        self.assertTrue(anim.isVisible())                                         # the paused frame stays on screen
        frame = anim.property("currentFrame")
        pump(500)
        self.assertEqual(anim.property("currentFrame"), frame)                    # and does not move
        p["app"].setWindowState(False, True)                                      # focus returns
        pump(600)
        self.assertTrue(anim.property("playing"))
        self.assertNotEqual(anim.property("currentFrame"), frame)
        s.pauseWhenUnfocused = False                                              # not pausing: focus loss changes nothing
        p["app"].setWindowState(False, False)
        pump(300)
        self.assertTrue(anim.property("playing"))
        self.assertEqual(self.qml_errors(), [])


class Diag(D):
    def make_attempts(self, p, n=14, long_path=False):
        from equpdater import diagnostics as dg
        client = tempfile.mkdtemp(prefix="equ-diag-client-")
        self.addCleanup(shutil.rmtree, client, True)
        store = p["diag_service"].store
        made = []
        for i in range(n):
            a = dg.Attempt(store, client, "3.0", "windows")
            detail = ("Launch_Stock.bat could not be started: " + ("C:/Games/A Very Long Folder Name/" * 6 if long_path else "")
                      + "reason %d" % i)
            a.block("process_creation", detail)
            made.append(a.data["id"])
        p["diag"].openView("attempt")
        pump(300)
        return made

    def open_diag(self, p, **kw):
        made = self.make_attempts(p, **kw)
        QMetaObject.invokeMethod(self.win, "openTroubleshooting")
        pump(200)
        p["diag"].openView("attempt")
        pump(300)
        return made

    def rows(self):
        return [i for i in walk(find(self.win, "attemptsList")) if i.objectName() == "attemptRow" and i.isVisible()]


class TestGameDiagnosticsLayout(Diag):
    def test_history_rows_are_even_left_aligned_unclipped_and_scroll(self):
        p = self.start()
        self.open_diag(p, n=14)
        lst = find(self.win, "attemptsList")
        rows = sorted(self.rows(), key=lambda i: rect(i)[1])
        self.assertGreaterEqual(len(rows), 5)
        self.assertEqual(len({r.height() for r in rows}), 1)                      # one row height
        self.assertGreaterEqual(rows[0].height(), 44)
        lr = rect(lst)
        for r in rows:
            rr = rect(r)
            self.assertGreaterEqual(rr[0], lr[0] - 0.5)                           # nothing is clipped on either side
            self.assertLessEqual(rr[2], lr[2] + 0.5)
            texts = [t for t in walk(r) if isinstance(t.property("text"), str) and t.property("text")]
            self.assertEqual(len(texts), 2)                                       # a timestamp and a short outcome
            for t in texts:
                tr_ = rect(t)
                self.assertGreaterEqual(tr_[0], rr[0] + 6)                        # left-aligned with the same inset
                self.assertLessEqual(tr_[2], rr[2] + 0.5)
                self.assertGreaterEqual(tr_[1], rr[1] - 0.5)                      # and inside its own row, top and bottom
                self.assertLessEqual(tr_[3], rr[3] + 0.5)
            lefts = {round(rect(t)[0]) for t in texts}
            self.assertEqual(len(lefts), 1, lefts)
        outcome = [t.property("text") for t in walk(rows[0]) if isinstance(t.property("text"), str) and t.property("text")][1]
        self.assertEqual(outcome, "Blocked")                                      # short, not the whole message
        self.assertTrue(lst.property("contentHeight") > lst.height())             # 14 rows do not fit: it scrolls
        lst.setProperty("contentY", lst.property("contentHeight") - lst.height())
        pump(200)
        self.assertGreater(lst.property("contentY"), 50)
        self.assertEqual(self.qml_errors(), [])

    def test_the_selected_launch_is_marked_and_its_whole_message_is_in_the_detail_pane(self):
        p = self.start()
        made = self.open_diag(p, n=4, long_path=True)
        rows = sorted(self.rows(), key=lambda i: rect(i)[1])
        self.assertEqual(p["diag"].property("selectedId"), max(made))             # the newest is selected first
        self.assertTrue(rows[0].property("current"))
        self.assertFalse(any(r.property("current") for r in rows[1:]))
        self.tap(rows[2])
        rows = sorted(self.rows(), key=lambda i: rect(i)[1])
        self.assertTrue(rows[2].property("current"))
        self.assertFalse(rows[0].property("current"))
        edit = find(self.win, "diagDetailText")
        text = edit.property("text")
        self.assertIn("Launch outcome", text)
        self.assertIn("Launch_Stock.bat could not be started", text)
        self.assertIn("A Very Long Folder Name", text)                            # the complete message, not an ellipsis
        self.assertTrue(edit.property("readOnly"))
        self.assertTrue(edit.property("selectByMouse"))                           # a path can be selected and copied
        with open(os.path.join(ROOT, "equpdater", "qtui", "qml", "DiagText.qml"), encoding="utf-8") as f:
            self.assertIn("WrapAtWordBoundaryOrAnywhere", f.read())               # long paths wrap instead of overflowing
        det = find(self.win, "attemptDetail")
        self.assertLessEqual(rect(edit)[2], rect(det)[2] + 0.5)                   # the text never leaves its pane
        self.assertGreater(rect(det)[0], rect(find(self.win, "attemptsList"))[2])  # and never overlaps the history column

    def test_the_detail_pane_scrolls_by_itself_when_long(self):
        p = self.start()
        self.open_diag(p, n=2, long_path=True)
        det = find(self.win, "attemptDetail")
        self.assertGreater(det.property("contentHeight") + 0, 0)
        det_edit = find(self.win, "diagDetailText")
        det_edit.setProperty("text", "<p>" + "A very long line of diagnostic text. " * 400 + "</p>")
        pump(200)
        self.assertGreater(det.property("contentHeight"), det.height())
        det.setProperty("contentY", 80)
        pump(100)
        self.assertEqual(det.property("contentY"), 80)

    def test_the_actions_are_one_row_launch_with_a_play_icon_then_two_plain_icons(self):
        p = self.start()
        self.open_diag(p, n=3)
        exp, again, launch = (find(self.win, n) for n in ("exportZip", "recheckButton", "launchDiagButton"))
        self.assertEqual(launch.property("glyph"), "play")                        # the right-pointing triangle
        self.assertEqual(launch.property("text"), "Launch with diagnostics")
        self.assertEqual(exp.property("glyphKind"), "export")
        self.assertEqual(exp.property("tip"), "Export support ZIP")               # no text, no box: the tooltip names it
        self.assertEqual(again.property("tip"), "Check again")
        self.assertIsNone(exp.property("text"))
        self.assertTrue(exp.property("enabled"))
        rows = [rect(i) for i in (launch, again, exp)]
        self.assertEqual({round(r[1]) for r in rows}, {round(rows[0][1])})        # one row, one height
        self.assertLess(rows[0][2], rows[1][0])                                   # launch, then reload, then export
        self.assertLess(rows[1][2], rows[2][0])
        hist = find(self.win, "attemptsList")
        self.assertLess(max(r[3] for r in rows), rect(hist)[1])                   # above the history
        texts = [i.property("text") for i in walk(find(self.win, "troubleshootingOverlay")) if isinstance(i.property("text"), str)]
        self.assertFalse([t for t in texts if "Export support ZIP…" in t or t.endswith("...")])

    def test_the_export_still_asks_first_and_the_bundle_hides_credentials(self):
        p = self.start()
        made = self.open_diag(p, n=1)
        asked = []
        p["dialog"].auto = lambda kind, t, b: asked.append((kind, t)) or False
        self.tap(find(self.win, "exportZip"))
        self.assertEqual(asked[0][0], "ok_cancel")                                 # the confirmation is kept
        self.assertEqual(asked[0][1], "Export support ZIP")
        # a record that holds secrets: exported, none of them may be in the archive
        from equpdater import diagnostics as dg
        svc = p["diag_service"]
        data = svc.store.load(made[0])
        data["blocked"]["detail"] = ("Launch failed: password=SECRETPW token=SECRETTOKEN recovery code: ABCD-EFGH-9999 "
                                     "session token: SESSIONVALUE https://u:SECRETURLPW@x.io/a?auth=SECRETQ "
                                     "Authorization: Bearer SECRETBEARER eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.SECRETJWT")
        out = os.path.join(tempfile.mkdtemp(prefix="equ-zip-"), "out.zip")
        self.addCleanup(shutil.rmtree, os.path.dirname(out), True)
        dg.export_bundle(out, data, None, svc.store, ["log line recovery_code=LOGSECRET9 refresh_token=LOGREFRESH"])
        with zipfile.ZipFile(out) as z:
            blob = b"".join(z.read(n) for n in z.namelist()).decode("utf-8", "replace")
        for secret in ("SECRETPW", "SECRETTOKEN", "ABCD-EFGH-9999", "SESSIONVALUE", "SECRETURLPW", "SECRETQ",
                       "SECRETBEARER", "SECRETJWT", "LOGSECRET9", "LOGREFRESH"):
            self.assertNotIn(secret, blob, secret)

    def test_every_skin_at_the_smallest_window_keeps_diagnostics_inside_the_panel(self):
        p = self.start()
        self.make_attempts(p, n=8, long_path=True)
        problems = []
        for sid in SKIN_IDS:
            p["settings_bridge"].setSkin(sid)
            self.win.setProperty("width", 860)
            self.win.setProperty("height", 600)
            pump(150)
            QMetaObject.invokeMethod(self.win, "openTroubleshooting")
            pump(150)
            p["diag"].openView("attempt")
            pump(300)
            box = rect(find(self.win, "troubleshootingBox"))
            where = f"{sid}"
            for name in ("exportZip", "recheckButton", "launchDiagButton", "attemptsList", "attemptDetail"):
                r = rect(find(self.win, name))
                if r[0] < box[0] - 0.5 or r[2] > box[2] + 0.5 or r[1] < box[1] - 0.5 or r[3] > box[3] + 0.5:
                    problems.append(f"{where} {name} leaves the panel {r} {box}")
            lst, det = rect(find(self.win, "attemptsList")), rect(find(self.win, "attemptDetail"))
            if lst[2] > det[0]:
                problems.append(f"{where}: the history overlaps the detail")
            for t in walk(find(self.win, "attemptsList")):
                if isinstance(t.property("text"), str) and t.property("text") and t.isVisible():
                    if rect(t)[2] > lst[2] + 0.5:
                        problems.append(f"{where}: history text leaves its column")
            self.key(Qt.Key_Escape)
        self.assertEqual(problems, [])

    def test_scan_and_doctor_use_the_same_window_and_text_block(self):
        p = self.start()
        p["diag_service"]._fetch = lambda url, timeout: 200
        QMetaObject.invokeMethod(self.win, "openTroubleshooting")
        pump(200)
        for view, name in (("scan", "scanView"), ("doctor", "doctorView")):
            p["diag"].openView(view)
            pump(300)
            self.assertTrue(find(self.win, name).isVisible(), view)
            self.assertFalse(find(self.win, "attemptView").isVisible(), view)
        self.assertEqual(self.qml_errors(), [])


if __name__ == "__main__":
    unittest.main()
