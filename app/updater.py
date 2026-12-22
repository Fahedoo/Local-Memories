"""Recherche et téléchargement des mises à jour (sans interface : voir main.py).

La page de téléchargement contient `latest.ini` (écrit par installer/build.py), lu aussi par le mini-installateur :
    [latest] version=1.2.0  url=https://…  sha256=…  size=…
Seul ce fichier est demandé au démarrage ; rien n'est envoyé.
"""
from __future__ import annotations

import configparser
import hashlib
import os
import re
import shutil
import ssl
import subprocess
import urllib.request
from pathlib import Path

VERSION = "1.1.0"  # à augmenter à chaque version publiée (repris par installer/build.py)
REPO = "https://github.com/Fahedoo/local-memories/releases"
_test = os.environ.get("LOCAL_MEMORIES_UPDATE_BASE", "")  # essais sur ce PC uniquement
BASE = _test if re.match(r"http://127\.0\.0\.1:\d+/$", _test) else REPO + "/"
LATEST = BASE + "latest/download/latest.ini"
MAX_SIZE = 1_000_000_000


class UpdateError(Exception):
    pass


def number(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def parse(text: str) -> dict:
    """Contenu de latest.ini, refusé s'il n'a pas exactement la forme attendue."""
    p = configparser.ConfigParser(interpolation=None)
    try:
        p.read_string(text.lstrip("\ufeff"))
        s = p["latest"]
        info = {"version": s["version"], "url": s["url"], "sha256": s["sha256"].lower(), "size": int(s["size"])}
    except (configparser.Error, KeyError, ValueError) as e:
        raise UpdateError("latest.ini illisible") from e
    if not (re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", info["version"]) and re.fullmatch(r"[0-9a-f]{64}", info["sha256"])
            and info["url"].startswith(BASE + "download/") and 0 < info["size"] < MAX_SIZE):
        raise UpdateError("latest.ini inattendu")
    return info


def _open(url: str, timeout: float):
    ctx = None
    if url.startswith("https:"):
        ctx = ssl.create_default_context()
        try:  # certains PC neufs n'ont pas encore tous les certificats dans Windows
            import certifi
            ctx.load_verify_locations(certifi.where())
        except (ImportError, OSError):
            pass
    req = urllib.request.Request(url, headers={"User-Agent": "LocalMemories", "Cache-Control": "no-cache"})
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def check(current: str = VERSION) -> dict | None:
    """Version plus récente, ou None. Lève OSError (pas d'Internet...) ou UpdateError."""
    with _open(LATEST, 10) as r:
        info = parse(r.read(10_000).decode("utf-8", "replace"))
    return info if number(info["version"]) > number(current) else None


def download(info: dict, folder: Path, progress=lambda done, total: None) -> Path:
    """Télécharge l'installateur et vérifie sa taille et son empreinte avant de le rendre utilisable."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    part, out = folder / "setup.part", folder / f"Local-Memories-{info['version']}.exe"
    h, done = hashlib.sha256(), 0
    try:
        with _open(info["url"], 30) as r, open(part, "wb") as f:
            while chunk := r.read(1 << 18):
                done += len(chunk)
                if done > info["size"]:
                    break
                h.update(chunk)
                f.write(chunk)
                progress(done, info["size"])
        if done != info["size"] or h.hexdigest() != info["sha256"]:
            raise UpdateError("fichier incomplet ou modifié")
        os.replace(part, out)
        return out
    finally:
        part.unlink(missing_ok=True)


def install(setup: Path):
    """Lance l'installateur, qui remplace l'app puis la rouvre. L'app doit se fermer juste après."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI", "QT", "QML"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # sinon la nouvelle version se croirait lancée par l'ancienne
    subprocess.Popen([str(setup), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1"], env=env,
                     cwd=setup.parent, close_fds=True)
