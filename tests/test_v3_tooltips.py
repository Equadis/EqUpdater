"""The one tooltip (EqUi/SkinTip.qml): centred on its control, a pointer towards it, on the side with room, inside the window (the pointer keeps
aiming at the control when the tip has to shift). Real pointer hovering, offscreen Qt, in every skin."""
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS, UI, rect
from tests.test_v3_qt import HAVE_QT, pump, walk

if HAVE_QT:
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt
    from PySide6.QtTest import QTest


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestTooltips(UI):
    W, H = 900, 640

    def stop(self):
        try:
            super().stop()
        except RuntimeError:
            pass

    def targets(self):
        """Visible controls that carry a tip: icon buttons (property tip) and tooltip areas (their parent)."""
        out = []
        for it in walk(self.win.property("contentItem")):
            tip = it.property("tip")
            if isinstance(tip, str) and tip and it.isVisible() and it.width() > 4 and it.height() > 4:
                out.append(it)
        return out

    def hover(self, item):
        pt = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseMove(self.win, QPoint(5, 5))
        pump(80)
        QTest.mouseMove(self.win, QPoint(int(pt.x()), int(pt.y())))
        pump(650)

    def shown_tip(self, target):
        # A tip made inside a panel built by a Loader is not a QObject child of the window: ask the control's own loader too.
        loaded = [c.property("item") for c in target.childItems() if "Loader" in c.metaObject().className()]
        for t in [x for x in loaded if x is not None] + self.win.findChildren(QObject, "skinTip"):
            if t.property("visible"):
                return t
        return None

    def geometry(self, tip):
        tgt = tip.property("target")
        tl = tgt.mapToScene(QPointF(tip.property("x"), tip.property("y")))
        return tl.x(), tl.y(), tip.property("width"), tip.property("height"), tgt

    def test_every_tip_is_centred_pointed_and_inside_the_window_in_every_skin(self):
        problems, checked = [], 0
        for sid in SKIN_IDS:
            self.skin = sid
            try:
                self.stop()
            except Exception:
                pass
            p = self.start()
            self.win.setProperty("width", self.W)
            self.win.setProperty("height", self.H)
            pump(250)
            pages = []
            for tab in ("news", "tweaks"):                                           # a few controls per page, spread across the window
                p["app"].tab = tab
                pump(250)
                found = sorted(self.targets(), key=lambda t: rect(t)[0])
                pick = [found[0], found[len(found) // 2], found[-1]] if found else []
                pages += [(tab, t) for t in pick]
            for tab, tgt in pages:
                p["app"].tab = tab
                pump(150)
                self.hover(tgt)
                tip = self.shown_tip(tgt)
                if tip is None:
                    continue
                checked += 1
                x, y, w, h, t = self.geometry(tip)
                r = rect(t)
                centre = (r[0] + r[2]) / 2
                where = f"{sid} {t.objectName() or t.property('tip')}"
                if not (0 <= x and x + w <= self.W + 0.5 and 0 <= y and y + h <= self.H + 0.5):
                    problems.append(f"{where}: leaves the window {(x, y, w, h)}")
                shifted = x < 6.5 or x + w > self.W - 6.5
                if not shifted and abs((x + w / 2) - centre) > 1.5:
                    problems.append(f"{where}: not centred on its control ({x + w / 2:.1f} vs {centre:.1f})")
                aim = x + tip.property("pointerX")                                   # where the pointer is, in the window
                if abs(aim - centre) > 1.5 and not (aim <= x + 12.5 or aim >= x + w - 12.5):
                    problems.append(f"{where}: the pointer does not aim at its control ({aim:.1f} vs {centre:.1f})")
                above = bool(tip.property("above"))
                if above and y + h > r[1] + 3:
                    problems.append(f"{where}: claims to be above but overlaps the control")
                if not above and y < r[3] - 3:
                    problems.append(f"{where}: claims to be below but overlaps the control")
                QTest.mouseMove(self.win, QPoint(self.W - 3, self.H - 3))
                pump(120)
        self.assertGreater(checked, 18, f"too few tooltips were exercised to mean anything ({checked})")
        self.assertEqual(problems, [])

    def test_a_control_near_the_edge_keeps_the_tip_inside_and_the_pointer_on_the_control(self):
        self.start()
        self.win.setProperty("width", 700)
        self.win.setProperty("height", 600)
        pump(250)
        edge = sorted(self.targets(), key=lambda t: -rect(t)[2])[0]               # the right-most control with a tip
        self.hover(edge)
        tip = self.shown_tip(edge)
        self.assertIsNotNone(tip)
        x, y, w, h, t = self.geometry(tip)
        self.assertLessEqual(x + w, 700 + 0.5)
        self.assertLessEqual(abs((x + tip.property("pointerX")) - (rect(t)[0] + rect(t)[2]) / 2), 1.5)


if __name__ == "__main__":
    unittest.main()
