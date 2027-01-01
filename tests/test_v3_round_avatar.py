"""Profile pictures are round. A square picture used to show in the corners of the avatar frame (QML `clip` only cuts to a box)."""
import os
import tempfile
import unittest

from tests.test_v3_beta2_ui import SKIN_IDS, UI
from tests.test_v3_qt import HAVE_QT, pump

if HAVE_QT:
    from PySide6.QtCore import QPointF, QUrl
    from PySide6.QtQml import QQmlComponent
    from PySide6.QtQuick import QQuickItem


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class TestRoundAvatar(UI):
    def picture(self):
        from PIL import Image
        d = tempfile.mkdtemp(prefix="equ-av-")
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, "red.png")
        Image.new("RGB", (64, 64), (230, 20, 20)).save(p)
        return QUrl.fromLocalFile(p).toString()

    def make(self, source):
        comp = QQmlComponent(self.engine)
        self.__dict__.setdefault("comps", []).append(comp)                  # (a component's items die with it)
        comp.setData(('import QtQuick\nimport EqUi\nSkinAvatar { objectName: "probe"; x: 20; y: 20; width: 64; height: 64; letter: "T"; source: "%s" }'
                      % source).encode(), QUrl("probe.qml"))
        item = comp.create()
        self.assertIsNotNone(item, comp.errorString())
        item.setParentItem(self.win.property("contentItem"))
        item.setProperty("z", 100000)
        return item

    def test_a_friends_picture_is_fetched_once_and_then_comes_from_disk(self):
        import http.server
        import threading
        from PySide6.QtCore import QObject
        from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
        with open(QUrl(self.picture()).toLocalFile(), "rb") as f:
            png = f.read()
        hits = []

        class Service(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.send_header("content-type", "image/png")
                self.send_header("content-length", str(len(png)))
                self.send_header("cache-control", "public, max-age=31536000, immutable")       # as accounts.js avatarImage
                self.end_headers()
                self.wfile.write(png)

            def log_message(self, *a):
                pass
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Service)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:%d/v1/avatar/abcdefgh/3" % server.server_port
        self.start()
        item = self.make(url)
        pump(until=lambda: item.property("ready"), limit=5000)
        self.assertTrue(item.property("ready"))
        owner = QObject()
        reply = self.p["pictures"].create(owner).get(QNetworkRequest(QUrl(url)))               # what the next start of EqUpdater does
        pump(until=reply.isFinished, limit=5000)
        self.assertEqual(reply.error(), QNetworkReply.NetworkError.NoError)
        self.assertEqual((bytes(reply.readAll()), len(hits)), (png, 1))

    def test_the_picture_is_cut_to_a_circle_in_every_skin(self):
        for sid in SKIN_IDS:
            self.start(skin=sid)
            src = self.picture()                                                         # (a new file per engine: Qt caches pictures per address)
            item = self.make(src)
            twin = self.make(src)                                                        # the same picture twice (chip and friends list)
            twin.setProperty("x", 400)
            pump(until=lambda: item.property("ready"), limit=5000)
            pump(150)
            self.assertTrue(item.property("ready"), sid)
            self.assertTrue(twin.property("ready"), sid)
            img = self.win.grabWindow()
            pt = item.mapToScene(QPointF(0, 0))
            x0, y0 = int(pt.x()), int(pt.y())
            centre = img.pixelColor(x0 + 32, y0 + 32)
            self.assertGreater(centre.red(), 200, sid)                                  # the picture
            self.assertLess(centre.green(), 80, sid)
            for dx, dy in ((2, 2), (61, 2), (2, 61), (61, 61)):                          # the corners of the frame show the picture NOT
                c = img.pixelColor(x0 + dx, y0 + dy)
                self.assertFalse(c.red() > 200 and c.green() < 80, "%s: picture visible in the corner at %s" % (sid, (dx, dy)))
            edge = img.pixelColor(x0 + 32, y0 + 4)                                       # but the circle reaches the middle of each side
            self.assertTrue(edge.red() > 150 and edge.green() < 120, sid)
            self.stop()
            for k in ("win", "engine", "p", "app"):
                self.__dict__.pop(k, None)

    def test_the_letter_shows_until_a_picture_has_loaded(self):
        self.start()
        item = self.make("")
        pump(150)
        self.assertFalse(item.property("ready"))


if __name__ == "__main__":
    unittest.main()
