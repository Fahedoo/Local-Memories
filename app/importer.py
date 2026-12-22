"""Import des ZIP d'un export Snapchat (sans interface : voir main.py)."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import time
import zipfile
import zlib
from datetime import datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import local_memories as lm  # noqa: E402

PART = ".lm-part"  # fichier en cours d'écriture, renommé une fois complet et vérifié
MARGIN = 500_000_000  # place laissée libre sur le disque (miniatures comprises)
ZIP_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError)  # RuntimeError : chiffré


class Cancelled(Exception):
    pass


class DiskFull(Exception):
    pass


def _is_memory(info: zipfile.ZipInfo) -> bool:
    """Seulement les médias du dossier `memories/` : un export complet contient aussi des photos de chat."""
    p = PurePosixPath(info.filename.replace("\\", "/"))
    return (not info.is_dir() and not p.name.startswith(".")
            and "memories" in (x.lower() for x in p.parts[:-1]) and "__MACOSX" not in p.parts
            and p.suffix.lower() in (lm.IMG_EXT | lm.VID_EXT))


def _name(info: zipfile.ZipInfo) -> str:
    """Nom de fichier seul (jamais de chemin venant du ZIP), sans caractère interdit par Windows."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", info.filename.replace("\\", "/").rsplit("/", 1)[-1])


def analyse(path: Path) -> dict:
    """Contenu d'un ZIP : {path, name, size, count, bytes, links, error}."""
    r = {"path": str(path), "name": path.name, "size": 0, "count": 0, "bytes": 0, "links": False, "error": None}
    try:
        r["size"] = path.stat().st_size
        with zipfile.ZipFile(path) as zf:
            for i in zf.infolist():
                if _is_memory(i):
                    r["bytes"] += i.file_size
                    r["count"] += not PurePosixPath(i.filename).stem.endswith("-overlay")
                elif i.filename.endswith("memories_history.json") and not r["links"]:
                    try:
                        media = json.loads(zf.read(i)).get("Saved Media", [])
                        r["links"] = any(e.get("Download Link") or e.get("Media Download Url") for e in media)
                    except (ValueError, AttributeError):
                        pass
    except zipfile.BadZipFile:
        with open(path, "rb") as f:
            head = f.read(200).lstrip().lower()
        r["error"] = ("ce n'est pas un ZIP mais une page web : le lien de téléchargement avait sans doute expiré"
                      if head[:1] == b"<" else "ZIP incomplet ou abîmé : retélécharge-le" if head[:2] == b"pk"
                      else "ce fichier n'est pas un ZIP")
    except ZIP_ERRORS:
        r["error"] = "ZIP illisible (protégé ou abîmé)"
    except OSError as e:
        r["error"] = f"impossible d'ouvrir ce fichier ({e.strerror or e})"
    return r


def _target(dest: Path, name: str, size: int) -> Path | None:
    """Où écrire ce média, ou None s'il est déjà là. En cas d'homonyme différent : `base~2-main.ext`."""
    p = Path(name)
    m = re.match(r"(.*?)(-main|-overlay)?$", p.stem, re.S)
    out, n = dest / name, 2
    while out.exists():
        if out.stat().st_size == size:
            return None
        out = dest / f"{m[1]}~{n}{m[2] or ''}{p.suffix}"
        n += 1
    return out


def missing_bytes(zips: list[Path], dest: Path) -> int:
    """Place nécessaire, sans compter ce qui est déjà importé."""
    total = 0
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            total += sum(i.file_size for i in zf.infolist() if _is_memory(i) and _target(dest, _name(i), i.file_size))
    return total


def free_space(path: Path) -> int:
    while not path.exists() and path != path.parent:
        path = path.parent
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return 0


def run(zips: list[Path], dest: Path, progress=lambda done, total, name: None,
        cancel: threading.Event | None = None) -> dict:
    """Extrait les souvenirs dans `dest`. Relançable : ce qui est déjà importé est ignoré.
    Un ZIP ou un fichier abîmé n'arrête pas les autres. Ne modifie jamais les ZIP."""
    dest.mkdir(parents=True, exist_ok=True)
    for old in dest.glob("*" + PART):  # reste d'un import interrompu
        old.unlink(missing_ok=True)
    need = missing_bytes(zips, dest)
    if need and free_space(dest) < need + MARGIN:
        raise DiskFull(need + MARGIN)
    res = {"added": 0, "skipped": 0, "errors": []}
    total = done = 0
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            total += sum(i.file_size for i in zf.infolist() if _is_memory(i))
    last = 0.0
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if cancel and cancel.is_set():
                    raise Cancelled
                if info.filename.endswith("memories_history.json"):  # gardé pour plus tard (heures, lieux)
                    side = dest / ".local_memories" / "json" / f"{z.stem}.json"
                    side.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        side.write_bytes(zf.read(info))
                    except ZIP_ERRORS:
                        pass
                    continue
                if not _is_memory(info):
                    continue
                name, start = _name(info), done
                main = not Path(name).stem.endswith("-overlay")
                out = _target(dest, name, info.file_size)
                if out is None:
                    res["skipped"] += main
                else:
                    tmp = out.with_name(out.name + PART)
                    try:
                        with zf.open(info) as src, open(tmp, "wb") as f:
                            while chunk := src.read(1 << 20):  # la fin de lecture vérifie le CRC
                                f.write(chunk)
                                done += len(chunk)
                                if cancel and cancel.is_set():
                                    raise Cancelled
                                if time.monotonic() - last > 0.15:
                                    last = time.monotonic()
                                    progress(done, total, z.name)
                        m = lm.NAME_RE.match(name)
                        if m:  # date du fichier = date du souvenir
                            try:
                                ts = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 12), int(m[5] or 0),
                                              int(m[6] or 0)).timestamp()
                                os.utime(tmp, (ts, ts))
                            except (ValueError, OSError, OverflowError):
                                pass
                        os.replace(tmp, out)
                        res["added"] += main
                    except ZIP_ERRORS:
                        res["errors"].append(f"{z.name} : {name}")
                    finally:
                        tmp.unlink(missing_ok=True)
                done = start + info.file_size
    progress(total, total, "")
    return res
