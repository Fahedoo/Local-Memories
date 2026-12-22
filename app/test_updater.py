"""python app/test_updater.py  (depuis la racine du projet)"""
import functools
import hashlib
import http.server
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import updater as up  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / "www/latest/download").mkdir(parents=True)
        (self.d / "www/download/v2").mkdir(parents=True)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(self.d / "www")))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}/"
        for k, v in (("BASE", self.base), ("LATEST", self.base + "latest/download/latest.ini")):
            p = mock.patch.object(up, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.data = b"installateur" * 50_000
        (self.d / "www/download/v2/s.exe").write_bytes(self.data)

    def publish(self, version="2.0.0", **kw):
        v = {"version": version, "url": self.base + "download/v2/s.exe", "sha256": hashlib.sha256(self.data).hexdigest(),
             "size": len(self.data), **kw}
        text = "[latest]\n" + "".join(f"{k}={x}\n" for k, x in v.items())
        (self.d / "www/latest/download/latest.ini").write_text(text)
        return v

    def test_versions(self):
        self.publish("1.10.0")
        self.assertEqual(up.check("1.9.9")["version"], "1.10.0")
        self.assertIsNone(up.check("1.10.0"))
        self.assertIsNone(up.check("2.0.0"))

    def test_telechargement(self):
        self.publish()
        seen = []
        f = up.download(up.check("1.0.0"), self.d / "maj", lambda *a: seen.append(a))
        self.assertEqual((f.read_bytes(), seen[-1]), (self.data, (len(self.data), len(self.data))))

    def test_fichier_modifie(self):
        for kw in ({"sha256": "0" * 64}, {"size": len(self.data) - 1}, {"size": len(self.data) + 1}):
            self.publish(**kw)
            with self.assertRaises(up.UpdateError):
                up.download(up.check("1.0.0"), self.d / "maj")
            self.assertEqual(list((self.d / "maj").iterdir()), [])

    def test_ini_inattendu(self):
        for kw in ({"url": "https://ailleurs.example/s.exe"}, {"version": "2.0"}, {"sha256": "abc"}, {"size": "x"}, {"size": -1}):
            self.publish(**kw)
            with self.assertRaises(up.UpdateError):
                up.check("1.0.0")
        (self.d / "www/latest/download/latest.ini").write_text("<html>connexion wifi</html>")
        with self.assertRaises(up.UpdateError):
            up.check("1.0.0")

    def test_absent(self):
        with self.assertRaises(OSError):
            up.check("1.0.0")


if __name__ == "__main__":
    unittest.main()
