"""Release builds are reproducible and do not bundle Qt WebEngine (it was the 80 MB difference between Beta 1 and Beta 2)."""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_v3  # noqa: E402


class TestBuildPins(unittest.TestCase):
    def test_every_workflow_installs_exact_versions(self):
        wf = os.path.join(ROOT, ".github", "workflows")
        for name in os.listdir(wf):
            with open(os.path.join(wf, name), encoding="utf-8") as f:
                for line in f:
                    if "pip install" in line and "pyside6" in line.lower():
                        self.assertNotIn("--upgrade pillow", line, name)
                        self.assertRegex(line, r"pyside6==\d+\.\d+\.\d+", (name, line))
                        if "pyinstaller" in line:
                            self.assertRegex(line, r"pyinstaller==\d+", (name, line))

    def test_the_requirements_file_names_exact_pins(self):
        with open(os.path.join(ROOT, "requirements-build.txt"), encoding="utf-8") as f:
            lines = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
        self.assertTrue(lines)
        for ln in lines:
            self.assertRegex(ln, r"^[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*$", ln)

    def test_prune_removes_webengine_in_both_layouts(self):
        for qt_rel in ("PySide6", os.path.join("PySide6", "Qt")):
            for lib_rel in ("", "lib"):
                with tempfile.TemporaryDirectory() as d:
                    qt = os.path.join(d, qt_rel)
                    folder = os.path.join(qt, lib_rel) if lib_rel else qt
                    os.makedirs(folder)
                    for n in ("Qt6WebEngineCore.dll", "libQt6WebEngineCore.so.6", "Qt6Core.dll"):
                        open(os.path.join(folder, n), "wb").write(b"x")
                    os.makedirs(os.path.join(qt, "qml", "QtWebEngine"))
                    os.makedirs(os.path.join(qt, "libexec"))
                    open(os.path.join(qt, "libexec", "QtWebEngineProcess"), "wb").write(b"x")
                    open(os.path.join(d, "libQt6WebEngineQuick.so.6"), "wb").write(b"x")      # a copy at the top level
                    try:                                                                      # and a link, as on Linux
                        os.symlink(os.path.join(folder, "libQt6WebEngineCore.so.6"), os.path.join(d, "libQt6WebEngineCore.so.6"))
                    except (OSError, NotImplementedError):
                        pass                                                                  # Windows without symlink rights
                    build_v3.prune(d)
                    left = sorted(n for _d, _s, fs in os.walk(d) for n in fs)
                    self.assertEqual(left, ["Qt6Core.dll"], (qt_rel, lib_rel, left))


if __name__ == "__main__":
    unittest.main()
