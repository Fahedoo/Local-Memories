"""python -m unittest app/test_importer.py  (depuis la racine du projet)"""
import json
import sys
import tempfile
import threading
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import importer as imp  # noqa: E402

A = "memories/2021-03-04_aaa-main.jpg"
OV = "memories/2021-03-04_aaa-overlay.png"
B = "memories/2022-05-06_bbb-main.mp4"


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.dest = self.d / "biblio" / "memories"

    def zip(self, name, files):
        p = self.d / name
        with zipfile.ZipFile(p, "w") as z:
            for k, v in files.items():
                z.writestr(k, v)
        return p

    def names(self):
        return sorted(p.name for p in self.dest.iterdir() if p.is_file())

    def test_import_et_reimport(self):
        z1 = self.zip("1.zip", {A: b"a" * 10, OV: b"o" * 5, "index.html": b"x", "chat_media/2021-01-01_chat.jpg": b"c"})
        z2 = self.zip("2.zip", {"mydata/" + B: b"b" * 20})
        self.assertEqual((imp.analyse(z1)["count"], imp.analyse(z1)["bytes"]), (1, 15))
        seen = []
        r = imp.run([z1, z2], self.dest, lambda *a: seen.append(a))
        self.assertEqual((r["added"], r["skipped"], r["errors"]), (2, 0, []))
        self.assertEqual(self.names(), ["2021-03-04_aaa-main.jpg", "2021-03-04_aaa-overlay.png", "2022-05-06_bbb-main.mp4"])
        self.assertEqual(seen[-1][:2], (35, 35))
        ts = (self.dest / "2021-03-04_aaa-main.jpg").stat().st_mtime
        self.assertEqual(datetime.fromtimestamp(ts).date().isoformat(), "2021-03-04")
        r = imp.run([z1, z2], self.dest)
        self.assertEqual((r["added"], r["skipped"]), (0, 2))
        self.assertTrue(z1.exists() and z2.exists())

    def test_chemins_malveillants(self):
        z = self.zip("m.zip", {"memories/../../evil.jpg": b"1", "/memories/C:\\x\\abs.jpg": b"2", "memories/a:b.jpg": b"3"})
        imp.run([z], self.dest)
        self.assertEqual(self.names(), ["a_b.jpg", "abs.jpg", "evil.jpg"])
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["biblio", "m.zip"])

    def test_homonyme_different(self):
        imp.run([self.zip("1.zip", {A: b"a"})], self.dest)
        z = self.zip("2.zip", {A: b"autre"})
        self.assertEqual(imp.run([z], self.dest)["added"], 1)
        self.assertEqual(self.names(), ["2021-03-04_aaa-main.jpg", "2021-03-04_aaa~2-main.jpg"])
        self.assertEqual(imp.run([z], self.dest)["added"], 0)

    def test_fichier_abime_n_arrete_pas(self):
        z = self.zip("1.zip", {A: b"CONTENU-A", B: b"b" * 20})
        raw = z.read_bytes()
        z.write_bytes(raw.replace(b"CONTENU-A", b"CONTENU-X", 1))
        r = imp.run([z], self.dest)
        self.assertEqual((r["added"], len(r["errors"])), (1, 1))
        self.assertEqual(self.names(), ["2022-05-06_bbb-main.mp4"])

    def test_zips_invalides(self):
        for data, word in ((b"<!doctype html>", "page web"), (b"PK\x03\x04tronque", "incomplet"), (b"", "pas un ZIP")):
            p = self.d / "x.zip"
            p.write_bytes(data)
            self.assertIn(word, imp.analyse(p)["error"])
        self.assertIn("impossible", imp.analyse(self.d / "absent.zip")["error"])

    def test_ancien_format_liens(self):
        z = self.zip("1.zip", {"json/memories_history.json": json.dumps({"Saved Media": [{"Download Link": "https://x"}]})})
        a = imp.analyse(z)
        self.assertEqual((a["links"], a["count"]), (True, 0))
        z = self.zip("2.zip", {"json/memories_history.json": json.dumps({"Saved Media": [{"Download Link": ""}]})})
        self.assertFalse(imp.analyse(z)["links"])

    def test_annulation_puis_reprise(self):
        z = self.zip("1.zip", {A: b"a" * 10, B: b"b" * 20})
        stop = threading.Event()
        real = imp.os.replace
        with mock.patch.object(imp.os, "replace", lambda *a: (real(*a), stop.set())):
            with self.assertRaises(imp.Cancelled):
                imp.run([z], self.dest, cancel=stop)
        self.assertEqual(self.names(), ["2021-03-04_aaa-main.jpg"])
        (self.dest / ("vieux.jpg" + imp.PART)).write_bytes(b"reste")
        r = imp.run([z], self.dest)
        self.assertEqual((r["added"], r["skipped"], len(self.names())), (1, 1, 2))

    def test_disque_plein(self):
        z = self.zip("1.zip", {A: b"a" * 10})
        with mock.patch.object(imp, "free_space", lambda p: 5):
            with self.assertRaises(imp.DiskFull):
                imp.run([z], self.dest)
        self.assertEqual(self.names(), [])


if __name__ == "__main__":
    unittest.main()
