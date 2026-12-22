#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Local Memories - ta bibliothèque de Snapchat Memories, en local.

  python local_memories.py extract  <dossier_des_zip>              # dézippe les ZIP de l'export
  python local_memories.py download <dossier_export> [--out DIR]   # ancien format JSON : télécharge les médias
  python local_memories.py organize <source> <destination> [--move] # range en Année/Mois
  python local_memories.py serve    <dossier_médias> [--port 8765]  # interface web locale
  python local_memories.py <dossier_médias>                         # raccourci pour serve

Dépendances : aucune (Python 3.9+). Optionnel : `pip install pillow` (miniatures
photos) et ffmpeg dans le PATH (miniatures vidéos).
Tout reste sur ta machine : le serveur n'écoute que sur 127.0.0.1.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import io
import json
import mimetypes
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from PIL import Image, ImageOps
except ImportError:  # miniatures photos désactivées, l'UI utilise l'original
    Image = None

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VID_EXT = {".mp4", ".mov", ".m4v", ".webm"}
# Noms de fichiers : 2021-03-04_<uuid>-main.jpg  ou  2021-03-04_12-34-56_...
NAME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[_ ](\d{2})-(\d{2})-(\d{2}))?")
MOIS_FS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
           "aout", "septembre", "octobre", "novembre", "decembre"]
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
        ".gif": "image/gif", ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/mp4", ".webm": "video/webm"}
BROWSER_CODECS = {None, "h264", "vp8", "vp9", "av1"}  # lisibles partout ; le reste (HEVC...) est converti
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


def sniff_mime(path: Path) -> str:
    """Type MIME d'après le contenu du fichier (indépendant du registre Windows), sinon l'extension."""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        head = b""
    if head[4:8] == b"ftyp":
        return "video/mp4"  # mp4, m4v et mov (QuickTime) : les navigateurs lisent le contenu
    if head[:4] == b"\x1aE\xdf\xa3":
        return "video/webm"
    if head[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"GIF8":
        return "image/gif"
    return MIME.get(path.suffix.lower(), "application/octet-stream")


# --------------------------------------------------------------------------- scan
def scan(root: Path) -> list[dict]:
    """Parcourt un dossier et renvoie les souvenirs triés par date."""
    root = root.resolve()
    mains: list[Path] = []
    overlays: dict[tuple[Path, str], Path] = {}
    for dp, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            p = Path(dp) / f
            ext = p.suffix.lower()
            if ext not in IMG_EXT and ext not in VID_EXT:
                continue
            if p.stem.endswith("-overlay"):
                overlays[(p.parent, p.stem[:-8])] = p
            else:
                mains.append(p)

    items = []
    for p in mains:
        base = p.stem[:-5] if p.stem.endswith("-main") else p.stem
        ov = overlays.get((p.parent, base))
        approx = False
        dt = None
        m = NAME_RE.match(p.name)
        if m:
            try:
                dt = datetime(int(m[1]), int(m[2]), int(m[3]),
                              int(m[4] or 12), int(m[5] or 0), int(m[6] or 0))
            except ValueError:
                dt = None
        if dt is None:  # pas de date dans le nom : on se rabat sur la date du fichier
            dt = datetime.fromtimestamp(p.stat().st_mtime)
            approx = True
        rel = p.relative_to(root).as_posix()
        items.append({
            "id": hashlib.sha1(rel.encode()).hexdigest()[:12],
            "path": p, "overlay": ov,
            "y": dt.year, "m": dt.month, "d": dt.day, "t": dt.strftime("%H:%M:%S") if approx or m[4] else "",
            "v": p.suffix.lower() in VID_EXT, "o": ov is not None, "a": approx,
            "dt": dt,
        })
    items.sort(key=lambda i: (i["dt"], i["path"].name))
    return items


# ----------------------------------------------------------------------- extract
def cmd_extract(src: Path, **_):
    zips = sorted(src.glob("*.zip"))
    if not zips:
        sys.exit(f"Aucun .zip dans {src}")
    out = src / "extracted"
    out.mkdir(exist_ok=True)
    bad = []
    for z in zips:
        size = z.stat().st_size
        print(f"Extraction de {z.name} ({size / 1e6:.0f} Mo)...")
        try:
            with zipfile.ZipFile(z) as zf:
                zf.extractall(out)
        except zipfile.BadZipFile:
            head = z.read_bytes()[:60] if size < 50_000_000 else open(z, "rb").read(60)
            kind = "une page web (lien expiré ?)" if head.lstrip()[:1] == b"<" or b"html" in head.lower() \
                else "un ZIP tronqué (téléchargement interrompu ?)" if head[:2] == b"PK" else "autre chose qu'un ZIP"
            print(f"  !! {z.name} est illisible : on dirait {kind}. Début du fichier : {head[:40]!r}")
            bad.append(z.name)
    print(f"\nTerminé -> {out}")
    if bad:
        print("Fichiers à retélécharger (ou à tester avec 7-Zip) :", ", ".join(bad))
    print(f"Ensuite : python local_memories.py \"{out}\"")


# ---------------------------------------------------------------------- organize
def cmd_organize(src: Path, dest: Path, move: bool = False, **_):
    items = scan(src)
    if not items:
        sys.exit("Aucun média trouvé.")
    done = skipped = 0
    for it in items:
        folder = dest / f"{it['y']:04d}" / f"{it['m']:02d}-{MOIS_FS[it['m'] - 1]}"
        folder.mkdir(parents=True, exist_ok=True)
        for p in (it["path"], it["overlay"]):
            if p is None:
                continue
            target = folder / p.name
            n = 2
            while target.exists():
                if target.stat().st_size == p.stat().st_size:
                    target = None
                    break
                target = folder / f"{p.stem}_{n}{p.suffix}"
                n += 1
            if target is None:
                skipped += 1
                continue
            (shutil.move if move else shutil.copy2)(str(p), str(target))
            if not it["a"]:  # date du fichier = date du souvenir (tri correct dans Photos, etc.)
                ts = it["dt"].timestamp()
                os.utime(target, (ts, ts))
            done += 1
    print(f"{done} fichiers {'déplacés' if move else 'copiés'}, {skipped} déjà présents -> {dest}")


# ---------------------------------------------------------------------- download
def _http(url: str, data: bytes | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(
        {"Content-Type": "application/x-www-form-urlencoded"} if data is not None else {})})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _sniff_ext(blob: bytes, is_video: bool) -> str:
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if blob[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if blob[4:8] == b"ftyp":
        return ".mp4"
    return ".mp4" if is_video else ".jpg"


def cmd_download(src: Path, out: Path | None = None, workers: int = 4, **_):
    """Pour l'ancien format d'export (memories_history.json avec des liens)."""
    hist = next(iter(src.rglob("memories_history.json")), None)
    if hist is None:
        sys.exit("memories_history.json introuvable : si ton export contient déjà les photos/vidéos,"
                 " tu n'as pas besoin de cette commande, passe directement à `serve`.")
    entries = json.loads(hist.read_text(encoding="utf-8")).get("Saved Media", [])
    out = out or (src / "memories_downloaded")
    out.mkdir(parents=True, exist_ok=True)
    print(f"{len(entries)} souvenirs à récupérer -> {out}")

    def job(i: int, e: dict) -> str:
        mm = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2}):(\d{2}):(\d{2})", e.get("Date", ""))
        prefix = f"{mm[1]}_{mm[2]}-{mm[3]}-{mm[4]}_{i:05d}" if mm else f"inconnu_{i:05d}"
        if any(out.glob(prefix + "-main.*")):
            return "skip"
        err = None
        for attempt in range(3):
            try:
                direct = e.get("Media Download Url")
                if direct:
                    blob = _http(direct)
                else:
                    base, _, qs = e["Download Link"].partition("?")
                    blob = _http(_http(base, qs.encode()).decode().strip())
                is_video = e.get("Media Type", "").lower().startswith("video")
                if blob[:2] == b"PK":  # zip = média + overlay
                    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                        for name in zf.namelist():
                            data = zf.read(name)
                            kind = "overlay" if "overlay" in name.lower() else "main"
                            (out / f"{prefix}-{kind}{_sniff_ext(data, is_video)}").write_bytes(data)
                else:
                    (out / f"{prefix}-main{_sniff_ext(blob, is_video)}").write_bytes(blob)
                return "ok"
            except Exception as ex:  # réseau, lien expiré...
                err = ex
                time.sleep(2 ** attempt)
        return f"erreur: {err}"

    stats = {"ok": 0, "skip": 0, "err": 0}
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(job, i, e) for i, e in enumerate(entries)]
        for n, f in enumerate(cf.as_completed(futs), 1):
            r = f.result()
            stats["ok" if r == "ok" else "skip" if r == "skip" else "err"] += 1
            if r.startswith("erreur"):
                print(" ", r)
            if n % 25 == 0 or n == len(futs):
                print(f"  {n}/{len(futs)}  {stats}")
    print("Terminé. Relance la commande pour réessayer les erreurs (les fichiers déjà là sont ignorés).")
    print(f"Ensuite : python local_memories.py {out}")


# ------------------------------------------------------------------------ serveur
class Library:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.items = scan(self.root)
        self.by_id = {i["id"]: i for i in self.items}
        legacy = self.root / ".snapmem"  # ancien nom du cache : on le reprend pour ne rien regénérer
        if legacy.is_dir() and not (self.root / ".local_memories").exists():
            try:
                legacy.rename(self.root / ".local_memories")
            except OSError:
                pass
        self.cache = self.root / ".local_memories" / "thumbs"
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.cache = Path(tempfile.gettempdir()) / "local_memories_thumbs"
            self.cache.mkdir(parents=True, exist_ok=True)
        self.vcache = self.cache.parent / "video"
        self.vcache.mkdir(parents=True, exist_ok=True)
        self.locks: dict[str, threading.Lock] = {}

    def video_codec(self, it: dict):
        if "codec" not in it:
            codec = None
            if FFPROBE:
                try:
                    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                        "stream=codec_name", "-of", "csv=p=0", str(it["path"])],
                                       capture_output=True, text=True, timeout=30)
                    codec = r.stdout.strip().split(",")[0].strip() or None
                except Exception:
                    pass
            it["codec"] = codec
        return it["codec"]

    def playable(self, it: dict, hevc: bool = False) -> Path:
        """Fichier à servir au navigateur : l'original, ou une copie H.264 si le codec n'est pas lisible.
        `hevc` : le navigateur a annoncé qu'il lit le HEVC, inutile de le convertir."""
        codec = self.video_codec(it)
        if codec in BROWSER_CODECS or (hevc and codec == "hevc") or not FFMPEG:
            return it["path"]
        out = self.vcache / f"{it['id']}.mp4"
        if out.exists():
            return out
        with self.locks.setdefault(it["id"], threading.Lock()):
            if out.exists():
                return out
            tmp = self.vcache / f"{it['id']}.tmp.mp4"
            try:
                r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(it["path"]),
                                    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264",
                                    "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                                    "-c:a", "aac", "-movflags", "+faststart", str(tmp)],
                                   capture_output=True, timeout=900)
                if r.returncode == 0 and tmp.exists():
                    os.replace(tmp, out)
                    return out
            except Exception:
                pass
            tmp.unlink(missing_ok=True)
            return it["path"]

    def thumb(self, it: dict) -> Path | None:
        out = self.cache / f"{it['id']}.jpg"
        if out.exists():
            return out
        tmp = self.cache / f"{it['id']}.{threading.get_ident()}.tmp.jpg"
        try:
            if it["v"]:
                if not shutil.which("ffmpeg"):
                    return None
                r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.3", "-i", str(it["path"]),
                                    "-frames:v", "1", "-vf", "scale=360:-2", str(tmp)],
                                   capture_output=True, timeout=60)
                if r.returncode or not tmp.exists():
                    return None
            else:
                if Image is None:
                    return None
                with Image.open(it["path"]) as im:
                    im = ImageOps.exif_transpose(im).convert("RGBA")
                    im.thumbnail((360, 640))
                    if it["overlay"]:
                        with Image.open(it["overlay"]) as ov:
                            im.alpha_composite(ov.convert("RGBA").resize(im.size))
                    im.convert("RGB").save(tmp, "JPEG", quality=82)
            os.replace(tmp, out)
            return out
        except Exception:
            tmp.unlink(missing_ok=True)
            return None

    def pregen(self):
        def run(chunk):
            for it in chunk:
                self.thumb(it)
        for k in range(3):
            threading.Thread(target=run, args=(self.items[k::3],), daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    lib: Library

    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass  # page fermée entre-temps

    def _file(self, path: Path, download: bool = False):
        ctype = sniff_mime(path)
        size = path.stat().st_size
        start, end, code = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            s, _, e = rng[6:].partition("-")
            try:
                if s == "":
                    start = max(0, size - int(e))
                else:
                    start = int(s)
                    if e:
                        end = min(int(e), size - 1)
                code = 206
            except ValueError:
                pass
            if start > end or start >= size:
                return self._send(416, extra={"Content-Range": f"bytes */{size}"})
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "max-age=86400")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except ConnectionError:
            pass  # le navigateur a coupé (lecture vidéo, scroll rapide)

    do_HEAD = lambda self: self.do_GET()

    def do_GET(self):
        # Protection contre le DNS rebinding : uniquement localhost
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return self._send(403, b"forbidden")
        url = urllib.parse.urlparse(self.path)
        path, query = url.path, urllib.parse.parse_qs(url.query)
        raw, hevc = "raw" in query, "hevc" in query
        if path == "/favicon.ico":
            return self._send(204)
        lib = self.lib
        if path == "/":
            return self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        if path == "/api/items":
            data = [{k: i[k] for k in ("id", "y", "m", "d", "t", "v", "o", "a")} for i in lib.items]
            return self._send(200, json.dumps(data, separators=(",", ":")).encode(), "application/json")
        parts = path.strip("/").split("/")
        if len(parts) == 2 and parts[0] in ("media", "overlay", "thumb"):
            it = lib.by_id.get(parts[1])
            if not it:
                return self._send(404, b"not found")
            if parts[0] == "media":
                if raw:
                    return self._file(it["path"], download=True)
                return self._file(lib.playable(it, hevc) if it["v"] else it["path"])
            if parts[0] == "overlay":
                return self._file(it["overlay"]) if it["overlay"] else self._send(404, b"no overlay")
            t = lib.thumb(it)
            if t:
                return self._file(t)
            if not it["v"]:  # pas de Pillow : on sert l'original
                return self._file(it["path"])
            return self._send(404, b"no thumb")
        self._send(404, b"not found")


def cmd_serve(src: Path, port: int = 8765, no_open: bool = False, **_):
    if not src.is_dir():
        sys.exit(f"Dossier introuvable : {src}")
    lib = Library(src)
    if not lib.items:
        sys.exit("Aucune photo/vidéo trouvée. Dézippe d'abord l'export (commande `extract`).")
    approx = sum(i["a"] for i in lib.items)
    print(f"{len(lib.items)} souvenirs ({sum(i['v'] for i in lib.items)} vidéos)."
          + (f" {approx} sans date dans le nom (date du fichier utilisée)." if approx else ""))
    if any(i["v"] for i in lib.items) and not (FFMPEG and FFPROBE):
        print("Info : ffmpeg est absent. Si certaines vidéos ne se lisent pas (codec HEVC), installe-le :"
              "\n       winget install Gyan.FFmpeg   (puis rouvre le terminal et relance)")
    if Image is None:
        print("Astuce : `pip install pillow` pour des miniatures rapides.")
    lib.pregen()
    Handler.lib = lib
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Local Memories sur {url}  (Ctrl+C pour arrêter)")
    if not no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nÀ bientôt.")


# --------------------------------------------------------------------------- UI
HTML = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Local Memories</title>
<style>
:root{--bg:#0e0e10;--card:#18181c;--line:#2a2a30;--txt:#f2f2f3;--mut:#9a9aa3;--acc:#fffc00}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;z-index:5;display:flex;gap:6px;align-items:center;padding:10px 18px;background:rgba(14,14,16,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
header .logo{cursor:pointer;font-weight:800;margin-right:14px;letter-spacing:.5px}header .logo b{color:var(--acc)}
.chip,.btn{font:inherit;color:var(--txt);background:transparent;border:1px solid transparent;padding:6px 14px;border-radius:999px;cursor:pointer}
.chip:hover{background:var(--card)}
.chip.on{background:var(--acc);color:#111;font-weight:600}
.btn{background:var(--acc);color:#111;font-weight:700;border-color:var(--acc)}.btn:hover{filter:brightness(.92)}
#count{margin-left:auto;color:var(--mut);font-size:13px}
main{max-width:1200px;margin:0 auto;padding:22px 18px 80px}
h1{margin:0 0 4px;font-size:26px}h2{font-size:18px;margin:26px 0 10px}h2 small{color:var(--mut);font-weight:400;margin-left:8px}
.mut{color:var(--mut);margin:0}
.hero{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:6px}
.bar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:14px}.sp{flex:1}.bar.months{margin-top:-6px}.months .chip{padding:4px 11px;font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:6px}
.tile{position:relative;aspect-ratio:9/16;background:var(--card);border-radius:8px;overflow:hidden;cursor:pointer}
.tile img,.tile video{width:100%;height:100%;object-fit:cover;display:block;transition:transform .2s}
.tile:hover img,.tile:hover video{transform:scale(1.04)}
.tile .play{position:absolute;top:6px;right:8px;font-size:12px;text-shadow:0 1px 3px #000}
.tile .cap{position:absolute;left:0;right:0;bottom:0;padding:14px 6px 4px;font-size:11px;background:linear-gradient(transparent,rgba(0,0,0,.7))}
.bans{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:12px;margin-bottom:20px}
.ban{position:relative;height:150px;border-radius:16px;overflow:hidden;background:var(--card);border:1px solid var(--line)}
.ban img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.75;transition:transform .3s}.ban:hover img{transform:scale(1.03)}
.ban-go{position:absolute;inset:0;width:100%;display:flex;flex-direction:column;justify-content:flex-end;padding:14px 18px;text-align:left;font:inherit;color:#fff;border:0;cursor:pointer;background:linear-gradient(90deg,rgba(0,0,0,.8),rgba(0,0,0,.25))}
.ban-go b{font-size:20px;line-height:1.25}.ban-go span{font-size:13px;color:#dcdce0}#ban-rw .ban-go b{color:var(--acc)}
.ban-x{position:absolute;top:10px;right:10px;width:28px;height:28px;border-radius:50%;border:0;background:rgba(0,0,0,.6);color:#fff;cursor:pointer}.ban-x:hover{background:#000}
.ban-years{position:absolute;top:12px;left:16px;right:48px;display:flex;gap:6px;overflow:hidden}.ban-years button{font:inherit;font-size:12px;white-space:nowrap;color:#fff;background:rgba(0,0,0,.6);border:1px solid rgba(255,255,255,.35);border-radius:99px;padding:2px 10px;cursor:pointer}.ban-years button:hover{background:var(--acc);color:#111}
.empty{min-height:68vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;text-align:center;color:var(--mut)}.empty h1{color:var(--txt);font-size:22px}#empty-imp{display:none;padding:10px 26px}
.pv{position:absolute;inset:0;border-radius:8px;overflow:hidden;animation:pv .2s}.pv .ov{object-fit:cover}@keyframes pv{from{opacity:0}}
.tile:hover .pv video,.tile:hover .pv img{transform:none}
#top{position:fixed;right:24px;bottom:24px;z-index:10;width:44px;height:44px;border-radius:50%;border:0;background:var(--acc);color:#111;display:grid;place-items:center;padding:0;cursor:pointer;box-shadow:0 4px 16px rgba(0,0,0,.5);opacity:0;visibility:hidden;transform:translateY(10px);transition:.2s}
#top.on{opacity:1;visibility:visible;transform:none}#top svg{transition:transform .2s}#top:hover svg{transform:translateY(-3px)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin:16px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.card b{display:block;font-size:26px;color:var(--acc)}.card span{color:var(--mut);font-size:13px}
.bars{display:flex;gap:6px;align-items:flex-end;height:150px;margin:8px 0 22px}
.bars button{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:4px;background:none;border:0;color:var(--mut);font-size:11px;cursor:pointer}
.bars i{display:block;width:100%;background:var(--acc);border-radius:4px 4px 0 0;min-height:2px;opacity:.85}.bars button:hover i{opacity:1}
.heat{display:grid;grid-template-rows:repeat(7,11px);grid-auto-flow:column;grid-auto-columns:11px;gap:3px;overflow-x:auto;padding-bottom:6px}
.heat i{border-radius:2px;background:#1f1f24}.heat .e{background:none}
.heat .l1{background:#5b5a00}.heat .l2{background:#9a9800}.heat .l3{background:#d6d300}.heat .l4{background:#fffc00}
#lb,#ss{position:fixed;inset:0;z-index:20;background:rgba(0,0,0,.97);display:none;align-items:center;justify-content:center;flex-direction:column}
#lb.open,#ss.open{display:flex}
#lb-media,#ss .m{position:relative;display:inline-block;animation:fade .4s}
#lb-media img:not(.ov),#lb-media video,#ss .m img:not(.ov),#ss .m video{display:block;max-width:92vw;max-height:84vh;border-radius:6px}
.ov{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
code{background:#222;padding:2px 6px;border-radius:4px}.vfail{max-width:520px;padding:24px;text-align:center;color:var(--mut);line-height:1.7}.vfail a{color:var(--acc)}
#lb-info{margin-top:10px;color:var(--mut);font-size:13px}
.x{position:absolute;top:14px;right:18px;font-size:22px;background:none;border:0;color:#fff;cursor:pointer;z-index:3}
.nv{position:absolute;top:50%;transform:translateY(-50%);font-size:44px;background:none;border:0;color:#fff;cursor:pointer;padding:10px 18px;opacity:.7}.nv:hover{opacity:1}
.nv.l{left:8px}.nv.r{right:8px}
#ss-bar{position:absolute;top:0;left:0;height:4px;background:var(--acc);transition:width .4s}
#ss .title{text-align:center;animation:fade .6s}#ss .title h1{font-size:clamp(34px,7vw,72px);color:var(--acc)}#ss .title p{color:var(--mut);font-size:20px}
#ss .cap{margin-top:12px;font-size:18px}#ss-hint{position:absolute;bottom:12px;color:var(--mut);font-size:12px}
#ss-l,#ss-r{position:absolute;top:50px;bottom:40px;width:30%;cursor:pointer}#ss-l{left:0}#ss-r{right:0}
@keyframes fade{from{opacity:0;transform:scale(.97)}to{opacity:1;transform:none}}
</style></head><body>
<header><span class="logo">LOCAL <b>MEMORIES</b></span>
<span id="count"></span></header>
<main id="view"></main>
<button id="top" title="Revenir en haut" aria-label="Revenir en haut"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19.5V5"/><path d="M5.5 11.2L12 4.7l6.5 6.5"/></svg></button>
<div id="lb"><button class="x" id="lb-x">✕</button><button class="nv l" id="lb-p">‹</button><div id="lb-media"></div><button class="nv r" id="lb-n">›</button><div id="lb-info"></div></div>
<div id="ss"><div id="ss-bar"></div><button class="x" id="ss-x">✕</button><div id="ss-stage"></div><div id="ss-l"></div><div id="ss-r"></div><div id="ss-hint">espace : pause · ← → : naviguer · échap : fermer</div></div>
<script>
const MOIS=['janvier','février','mars','avril','mai','juin','juillet','août','septembre','octobre','novembre','décembre'];
const MC=['janv.','févr.','mars','avr.','mai','juin','juil.','août','sept.','oct.','nov.','déc.'];
const $=(s,e=document)=>e.querySelector(s);
let ITEMS=[],YEARS=[],BYDAY=new Map(),BYMD=new Map();
const LIB={year:0,month:0,type:'all'},RW={year:null};
const lab=i=>`${i.d} ${MOIS[i.m-1]} ${i.y}`;
const plural=(n,w)=>`${n} ${w}${n>1?'s':''}`;
const dk=(y,m,d)=>y*10000+m*100+d;
const push=(map,k,v)=>(map.get(k)||map.set(k,[]).get(k)).push(v);

async function init(){
  ITEMS=await (await fetch('/api/items')).json();
  for(const i of ITEMS){push(BYDAY,dk(i.y,i.m,i.d),i);push(BYMD,i.m*100+i.d,i);}
  YEARS=[...new Set(ITEMS.map(i=>i.y))].sort((a,b)=>a-b);
  $('#count').textContent=ITEMS.length?plural(ITEMS.length,'souvenir'):'';
  $('.logo').onclick=()=>{go('lib');window.scrollTo(0,0);};
  go('lib');
}
let VIEW='lib',LIBY=0,LIBRUN=0;
function go(v){
  if(v==='rw'&&VIEW!=='rw')LIBY=scrollY;
  VIEW=v;(v==='rw'?viewRewind:viewLib)();window.scrollTo(0,v==='rw'?0:LIBY);LIBY=v==='rw'?LIBY:0;  // retour au même endroit
}
/* HEVC : si le navigateur dit le lire, on demande l'original ; en cas d'échec, on se rabat sur la copie H.264. */
const HEVC=!!document.createElement('video').canPlayType('video/mp4; codecs="hvc1.1.6.L120.B0"');
const vsrc=it=>`/media/${it.id}${HEVC?'?hevc=1':''}`;
const pvsrc=it=>`/media/${it.id}?hevc=1`;
function guardVideo(v,it,fail){
  let direct=HEVC;
  const retry=()=>{direct=false;v.src=`/media/${it.id}`;};
  v.onerror=()=>{if(!v.isConnected)return;if(direct)retry();else fail();};
  v.onloadedmetadata=()=>{if(direct&&!v.videoWidth&&v.isConnected)retry();};  // son lu mais image non décodée
}
function tile(it,list,i){
  const d=document.createElement('div');d.className='tile';
  d.innerHTML=`<img loading="lazy" src="/thumb/${it.id}" alt="">${it.v?'<span class="play">▶</span>':''}<span class="cap">${it.d} ${MC[it.m-1]} ${it.y}</span>`;
  const img=d.querySelector('img');
  img.onerror=()=>{
    if(it.v){const v=document.createElement('video');v.src=vsrc(it)+'#t=0.1';v.preload='metadata';v.muted=true;img.replaceWith(v);}
    else{img.onerror=null;img.src=`/media/${it.id}`;}
  };
  if(it.v&&HOVER){d.onmouseenter=d.onmousemove=()=>armPreview(d,it);d.onmouseleave=stopPreview;}
  d.onclick=()=>openLB(list,i);return d;
}

/* ---------- Lecture au survol ---------- */
const HOVER=matchMedia('(hover:hover)').matches;
let PV={tile:null,timer:0,box:null};
function stopPreview(){clearTimeout(PV.timer);if(PV.box)PV.box.remove();PV={tile:null,timer:0,box:null};}
function armPreview(d,it){  // muette, après un court arrêt : traverser la galerie ne lance rien
  if(PV.tile===d)return;
  stopPreview();PV.tile=d;PV.timer=setTimeout(()=>{
    if(!d.isConnected)return stopPreview();
    const r=d.getBoundingClientRect(),t=$('#top').getBoundingClientRect();
    if(t.width&&r.right>t.left&&r.bottom>t.top&&r.top<t.bottom)return;  // ne pas recouvrir le bouton de retour en haut
    const box=PV.box=document.createElement('div');box.className='pv';
    // toujours l'original : un simple survol ne doit jamais lancer de conversion
    box.innerHTML=`<video src="${pvsrc(it)}" muted loop autoplay playsinline></video>${it.o?`<img class="ov" src="/overlay/${it.id}">`:''}`;
    box.firstChild.muted=true;box.firstChild.onerror=()=>box.remove();
    d.append(box);
  },200);
}
addEventListener('scroll',()=>{stopPreview();$('#top').classList.toggle('on',scrollY>200);},{passive:true});
$('#top').onclick=()=>scrollTo({top:0,behavior:'smooth'});
/* ---------- Bannières ---------- */
/* Préférences : fournies par l'application (window.PREFS), sinon gardées par le navigateur. */
const PREFS=window.PREFS||(()=>{try{return JSON.parse(localStorage.getItem('lm')||'{}');}catch{return {};}})();
function setPref(k,v){
  PREFS[k]=v;
  if(window.savePrefs)window.savePrefs(PREFS);else try{localStorage.setItem('lm',JSON.stringify(PREFS));}catch{}
}
const todayKey=()=>{const n=new Date();return dk(n.getFullYear(),n.getMonth()+1,n.getDate());};
/* Souvenirs du jour : même date les années passées, sinon il y a 1/3/6 mois, sinon la même semaine. */
function flashback(){
  const now=new Date(),ty=now.getFullYear(),tm=now.getMonth()+1,td=now.getDate(),day=`${td} ${MOIS[tm-1]}`;
  const years=pick=>{const G=[];for(let n=1;ty-n>=YEARS[0];n++){const list=pick(ty-n);if(list.length)G.push({n,list});}return G;};
  const pack=(G,one,many,sub)=>({title:G.length>1?many:one(G[0]),sub,groups:G.map(g=>({label:plural(g.n,'an'),list:g.list})),list:G.flatMap(g=>g.list)});
  const same=BYMD.get(tm*100+td)||[];
  let G=years(y=>same.filter(i=>i.y===y));
  if(G.length)return pack(G,g=>`Il y a ${plural(g.n,'an')}, jour pour jour`,'Jour pour jour, les années passées',G.length>1?day:`${day} ${ty-G[0].n}`);
  for(const n of [1,3,6]){
    const d=new Date(ty,tm-1-n,td);if(d.getDate()!==td)continue;
    const list=BYDAY.get(dk(d.getFullYear(),d.getMonth()+1,td));
    if(list)return {title:`Il y a ${n} mois, jour pour jour`,sub:lab(list[0]),groups:[],list};
  }
  G=years(y=>ITEMS.filter(i=>Math.abs(Date.UTC(i.y,i.m-1,i.d)-Date.UTC(y,tm-1,td))<=3*864e5));
  return G.length?pack(G,g=>`Il y a ${plural(g.n,'an')}, cette semaine-là`,'Cette semaine-là, les années passées',`autour du ${day}`):null;
}
function banner(key,cover,title,sub,open,close){
  const b=document.createElement('section');b.className='ban';b.id=key;
  b.innerHTML=`<img src="/thumb/${cover.id}" alt=""><button class="ban-go"><b>${title}</b><span>${sub}</span></button><button class="ban-x" title="Fermer cette bannière" aria-label="Fermer cette bannière">✕</button>`;
  b.querySelector('img').onerror=e=>e.target.remove();
  b.querySelector('.ban-go').onclick=open;b.querySelector('.ban-x').onclick=()=>{close();viewLib();};
  return b;
}
function banners(){
  const box=document.createElement('div'),f=flashback(),y=YEARS[YEARS.length-1];box.className='bans';
  if(f&&PREFS.flash!==todayKey()){  // fermée : revient le lendemain, avec d'autres souvenirs
    const b=banner('ban-flash',f.list[0],f.title,`${f.sub} · ${plural(f.list.length,'souvenir')}`,()=>openLB(f.list,0),()=>setPref('flash',todayKey()));
    if(f.groups.length>1){
      const p=document.createElement('div');p.className='ban-years';p.innerHTML=f.groups.map((g,i)=>`<button data-i="${i}">${g.label}</button>`).join('');
      p.onclick=e=>{const t=e.target.closest('button');if(t)openLB(f.groups[+t.dataset.i].list,0);};b.append(p);
    }
    box.append(b);
  }
  if(!PREFS.rewindOff){
    const L=ITEMS.filter(i=>i.y===y);
    box.append(banner('ban-rw',L[Math.floor(L.length/2)],`Rewind ${y}`,`Ton année en Snaps · ${plural(L.length,'souvenir')}`,()=>{RW.year=y;go('rw');},()=>setPref('rewindOff',true)));
  }
  return {box,hidden:!!PREFS.rewindOff||(!!f&&PREFS.flash===todayKey())};
}

/* ---------- Galerie ---------- */
const NONE='<svg viewBox="0 0 120 120" width="120" height="120" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="20" y="26" width="80" height="68" rx="12"/><circle cx="43" cy="49" r="7"/><path d="M22 84l24-22 17 15 13-11 22 18"/><path d="M14 108L106 12" stroke="var(--bg)" stroke-width="15"/><path d="M14 108L106 12" stroke="var(--acc)"/></svg>';
function viewLib(){
  const v=$('#view');v.innerHTML='';
  if(!ITEMS.length){
    v.innerHTML=window.OPENING?'<div class="empty"><p class="mut">Ouverture de tes souvenirs…</p></div>'
      :`<div class="empty">${NONE}<h1>Aucun Memories pour l’instant</h1><button class="btn" id="empty-imp">Importer</button></div>`;
    const b=$('#empty-imp');if(b)b.onclick=()=>window.openImport&&window.openImport();
    return;
  }
  const B=banners();if(B.box.children.length)v.append(B.box);
  if(LIB.year&&!YEARS.includes(LIB.year)){LIB.year=0;LIB.month=0;}  // 0 : tout
  const inYear=ITEMS.filter(i=>!LIB.year||i.y===LIB.year),ms=[...new Set(inYear.map(i=>i.m))].sort((a,b)=>a-b);
  const chip=(k,val,txt,on,tip='')=>`<button class="chip ${on?'on':''}" data-${k}="${val}" ${tip&&`title="${tip}"`}>${txt}</button>`;
  const bar=document.createElement('div');bar.className='bar';
  bar.innerHTML=[0,...[...YEARS].reverse()].map(y=>chip('y',y,y||'Toutes les années',y===LIB.year)).join('')+'<span class="sp"></span>'+
    [['all','Tout'],['p','Photos'],['v','Vidéos']].map(([k,l])=>chip('t',k,l,LIB.type===k)).join('')+chip('r',1,'🎲',false,'Un souvenir au hasard');
  const mb=document.createElement('div');mb.className='bar months';  // seulement les mois qui ont des souvenirs
  mb.innerHTML=[0,...ms].map(m=>chip('m',m,m?MOIS[m-1]:'Tous les mois',m===LIB.month)).join('')+(B.hidden?'<span class="sp"></span><button class="chip" data-b="1">Réafficher les bannières</button>':'');
  v.append(bar,mb);
  const list=inYear.filter(i=>(!LIB.month||i.m===LIB.month)&&(LIB.type==='all'||(LIB.type==='v')===i.v)).reverse();
  bar.onclick=mb.onclick=e=>{
    const b=e.target.closest('button');if(!b)return;const d=b.dataset;
    if(d.r){if(list.length)openLB(list,Math.floor(Math.random()*list.length));return;}
    if(d.y){LIB.year=+d.y;LIB.month=0;}if(d.m)LIB.month=+d.m;if(d.t)LIB.type=d.t;
    if(d.b){setPref('flash',0);setPref('rewindOff',false);}
    viewLib();
  };
  if(!list.length){v.insertAdjacentHTML('beforeend','<p class="mut">Rien ici.</p>');return;}
  const perMonth={};for(const i of list){const k=i.y*100+i.m;perMonth[k]=(perMonth[k]||0)+1;}
  // Le haut tout de suite, la suite par petits lots : des milliers de vignettes d'un coup figeraient la page.
  const run=++LIBRUN;let at=0,cur=0,grid=null;
  const more=n=>{
    for(const end=Math.min(at+n,list.length);at<end;at++){
      const it=list[at],k=it.y*100+it.m;
      if(k!==cur){
        cur=k;const h=document.createElement('h2');h.innerHTML=`${MOIS[it.m-1]} ${it.y}<small>${perMonth[k]}</small>`;
        grid=document.createElement('div');grid.className='grid';v.append(h,grid);
      }
      grid.append(tile(it,list,at));
    }
  };
  const later=()=>{if(run!==LIBRUN||VIEW!=='lib'||at>=list.length)return;more(60);setTimeout(later,16);};
  more(80);
  while(at<list.length&&document.body.offsetHeight<LIBY+innerHeight)more(200);  // retour du Rewind : retrouver sa place
  setTimeout(later,60);
}

/* ---------- Rewind ---------- */
function stats(L){
  const bm=Array(12).fill(0),days=new Map();let ph=0;
  for(const i of L){bm[i.m-1]++;const k=dk(i.y,i.m,i.d);days.set(k,(days.get(k)||0)+1);if(!i.v)ph++;}
  let best=[0,0];for(const [k,c] of days)if(c>best[1])best=[k,c];
  const nums=[...days.keys()].map(k=>Date.UTC(Math.floor(k/10000),Math.floor(k/100)%100-1,k%100)/864e5).sort((a,b)=>a-b);
  let streak=0,cur=0,prev=null;
  for(const n of nums){cur=(prev!==null&&n===prev+1)?cur+1:1;streak=Math.max(streak,cur);prev=n;}
  return {n:L.length,ph,vid:L.length-ph,bm,days,best,active:days.size,streak};
}
function heat(year,days){
  const off=(new Date(Date.UTC(year,0,1)).getUTCDay()+6)%7;
  const total=((year%4===0&&year%100!==0)||year%400===0)?366:365;
  let h='<div class="heat">'+'<i class="e"></i>'.repeat(off);
  for(let n=0;n<total;n++){
    const d=new Date(Date.UTC(year,0,1+n));const c=days.get(dk(year,d.getUTCMonth()+1,d.getUTCDate()))||0;
    const l=c===0?0:c<2?1:c<4?2:c<7?3:4;
    h+=`<i class="l${l}" title="${d.getUTCDate()} ${MOIS[d.getUTCMonth()]} : ${c}"></i>`;
  }
  return h+'</div>';
}
function viewRewind(){
  const v=$('#view');v.innerHTML='';
  const ys=[...YEARS].reverse();
  if(!RW.year||!YEARS.includes(RW.year))RW.year=ys[0];
  const L=ITEMS.filter(i=>i.y===RW.year),S=stats(L);
  const topM=S.bm.indexOf(Math.max(...S.bm)),max=Math.max(...S.bm,1);
  const bd=S.best[0]?`${S.best[0]%100} ${MOIS[Math.floor(S.best[0]/100)%100-1]}`:'–';
  v.innerHTML=`<div class="bar"><button class="chip" data-back="1">← Galerie</button>${ys.map(y=>`<button class="chip ${y===RW.year?'on':''}" data-y="${y}">${y}</button>`).join('')}</div>
  <div class="hero"><div><h1>Rewind ${RW.year}</h1><p class="mut">Ton année en Snaps</p></div><button class="btn" id="go">▶ Lancer le Rewind ${RW.year}</button></div>
  <div class="cards">
   <div class="card"><b>${S.n}</b><span>souvenirs (${S.ph} photos, ${S.vid} vidéos)</span></div>
   <div class="card"><b>${S.active}</b><span>jours avec au moins un Snap</span></div>
   <div class="card"><b>${MOIS[topM]}</b><span>mois le plus actif (${S.bm[topM]})</span></div>
   <div class="card"><b>${bd}</b><span>jour record (${S.best[1]} souvenirs)</span></div>
   <div class="card"><b>${S.streak} j</b><span>plus longue série d'affilée</span></div>
  </div>
  <h2>Mois par mois <small>clique un mois pour son rewind</small></h2>
  <div class="bars">${S.bm.map((c,i)=>`<button data-m="${i+1}" title="${c}"><span>${c}</span><i style="height:calc((100% - 38px)*${c/max})"></i><span>${MC[i].replace('.','')}</span></button>`).join('')}</div>
  <h2>Calendrier</h2>${heat(RW.year,S.days)}`;
  v.querySelector('.bar').onclick=e=>{const b=e.target.closest('button');if(b&&b.dataset.back)go('lib');else if(b){RW.year=+b.dataset.y;viewRewind();}};
  $('#go').onclick=()=>startRewind(L,`Rewind ${RW.year}`,S);
  v.querySelector('.bars').onclick=e=>{const b=e.target.closest('button');if(!b)return;
    const m=+b.dataset.m,ML=L.filter(i=>i.m===m);if(ML.length)startRewind(ML,`${MOIS[m-1]} ${RW.year}`,stats(ML));};
}

/* ---------- Lightbox ---------- */
let LB={list:[],i:0};
function openLB(list,i){stopPreview();LB={list,i};$('#lb').classList.add('open');renderLB();}
function closeLB(){$('#lb').classList.remove('open');$('#lb-media').innerHTML='';}
function renderLB(){
  const it=LB.list[LB.i],box=$('#lb-media');
  box.innerHTML=it.v?`<video src="${vsrc(it)}" controls autoplay playsinline></video>`:`<img src="/media/${it.id}">`;
  if(it.v)guardVideo(box.querySelector('video'),it,()=>{box.innerHTML=`<div class="vfail">Ton navigateur ne peut pas lire cette vidéo (codec non géré).<br>Installe ffmpeg (<code>winget install Gyan.FFmpeg</code>), relance l'app, ou <a href="/media/${it.id}?raw=1" download>télécharge l'original</a>.</div>`;});
  if(it.o)box.insertAdjacentHTML('beforeend',`<img class="ov" src="/overlay/${it.id}">`);
  $('#lb-info').textContent=`${lab(it)}${it.t&&' · '+it.t.slice(0,5)}${it.a?' (date approximative)':''} · ${LB.i+1}/${LB.list.length}`;
}
const stepLB=n=>{LB.i=(LB.i+n+LB.list.length)%LB.list.length;renderLB();};
$('#lb-x').onclick=closeLB;$('#lb-p').onclick=()=>stepLB(-1);$('#lb-n').onclick=()=>stepLB(1);
$('#lb').onclick=e=>{if(e.target.id==='lb')closeLB();};

/* ---------- Diaporama Rewind ---------- */
let SS=null;
function startRewind(list,title,S){
  const n=Math.min(40,list.length),picks=Array.from({length:n},(_,k)=>list[Math.floor(k*list.length/n)]);
  const outro=`${S.n} souvenirs · ${S.active} jours actifs · série record ${S.streak} j`;
  SS={slides:[{title,sub:`${S.n} souvenirs`},...picks.map(item=>({item})),{title:'Fin',sub:outro}],i:0,paused:false,timer:null};
  $('#ss').classList.add('open');showSlide();
}
function showSlide(){
  clearTimeout(SS.timer);
  const s=SS.slides[SS.i],box=$('#ss-stage'),last=SS.i===SS.slides.length-1;
  $('#ss-bar').style.width=(SS.i/(SS.slides.length-1)*100)+'%';
  if(s.item){
    const it=s.item;
    box.innerHTML=`<div class="m">${it.v?`<video src="${vsrc(it)}" autoplay muted playsinline></video>`:`<img src="/media/${it.id}">`}${it.o?`<img class="ov" src="/overlay/${it.id}">`:''}</div><div class="cap">${lab(it)}</div>`;
    if(it.v){const vd=box.querySelector('video');vd.onended=advance;guardVideo(vd,it,advance);if(!SS.paused)SS.timer=setTimeout(advance,15000);}
    else if(!SS.paused)SS.timer=setTimeout(advance,3200);
  }else{
    box.innerHTML=`<div class="title"><h1>${s.title}</h1><p>${s.sub}</p></div>`;
    if(!SS.paused&&!last)SS.timer=setTimeout(advance,2800);
  }
}
function advance(){if(SS&&!SS.paused&&SS.i<SS.slides.length-1){SS.i++;showSlide();}}
function stepSS(n){SS.i=Math.max(0,Math.min(SS.slides.length-1,SS.i+n));showSlide();}
function closeSS(){if(SS)clearTimeout(SS.timer);SS=null;$('#ss').classList.remove('open');$('#ss-stage').innerHTML='';}
$('#ss-x').onclick=closeSS;$('#ss-l').onclick=()=>stepSS(-1);$('#ss-r').onclick=()=>stepSS(1);

document.addEventListener('keydown',e=>{
  if($('#ss').classList.contains('open')){
    if(e.key==='Escape')closeSS();
    else if(e.key==='ArrowRight')stepSS(1);
    else if(e.key==='ArrowLeft')stepSS(-1);
    else if(e.key===' '){e.preventDefault();SS.paused=!SS.paused;showSlide();}
  }else if($('#lb').classList.contains('open')){
    if(e.key==='Escape')closeLB();
    else if(e.key==='ArrowRight')stepLB(1);
    else if(e.key==='ArrowLeft')stepLB(-1);
  }
});
init();
</script></body></html>"""


# --------------------------------------------------------------------------- CLI
def main():
    cmds = {"extract", "download", "organize", "serve"}
    if len(sys.argv) > 1 and sys.argv[1] not in cmds and not sys.argv[1].startswith("-"):
        sys.argv.insert(1, "serve")
    ap = argparse.ArgumentParser(description="Local Memories - bibliothèque locale de Snapchat Memories")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("extract", help="dézipper les ZIP de l'export")
    p.add_argument("src", type=Path)
    p = sub.add_parser("download", help="télécharger les médias (ancien format JSON)")
    p.add_argument("src", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--workers", type=int, default=4)
    p = sub.add_parser("organize", help="ranger en Année/Mois")
    p.add_argument("src", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--move", action="store_true", help="déplacer au lieu de copier")
    p = sub.add_parser("serve", help="lancer l'interface web")
    p.add_argument("src", type=Path)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-open", action="store_true")
    args = vars(ap.parse_args())
    globals()["cmd_" + args.pop("cmd")](**args)


if __name__ == "__main__":
    main()
