"""Fabrique les installateurs : python installer/build.py

Résultat dans installer/sortie :
- Local-Memories-Setup-<version>.exe : installateur complet, marche aussi sans Internet ;
- latest.ini : version, adresse et empreinte, lu par l'application et par le mini-installateur ;
- Installer-Local-Memories.exe : mini-installateur à partager, le même pour toutes les versions.
Les trois sont à déposer dans la release GitHub « v<version> ». Augmenter VERSION (app/updater.py) à chaque version.
"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "app"))
from updater import REPO, VERSION  # noqa: E402

OUT = HERE / "sortie"
WORK = HERE / "build"
ISCC = [Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe",
        Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6/ISCC.exe"]


def write_latest(setup: Path, version: str, base: str, out: Path):
    data = setup.read_bytes()
    (out / "latest.ini").write_text(f"[latest]\nversion={version}\nurl={base}download/v{version}/{setup.name}\n"
                                    f"sha256={hashlib.sha256(data).hexdigest()}\nsize={len(data)}\n", encoding="ascii")


def main():
    if not (HERE.parent / "app/ffmpeg/ffmpeg.exe").exists():
        sys.exit("Il manque app/ffmpeg/ffmpeg.exe (compilation « essentials » de https://www.gyan.dev/ffmpeg/builds/).")
    if "--setup-only" not in sys.argv:
        shutil.rmtree(WORK, ignore_errors=True)
        subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", WORK / "dist",
                        "--workpath", WORK / "work", HERE / "local_memories.spec"], check=True,
                       env={**os.environ, "LM_VERSION": VERSION})
    if "--app-only" not in sys.argv:
        iscc = next((p for p in ISCC if p.exists()), None) or sys.exit("Inno Setup 6 est introuvable.")
        subprocess.run([iscc, "/Qp", f"/DVersion={VERSION}", f"/DDist={WORK / 'dist/Local Memories'}",
                        f"/DOut={OUT}", HERE / "setup.iss"], check=True)
        subprocess.run([iscc, "/Qp", f"/DBase={REPO}/", f"/DOut={OUT}", HERE / "web.iss"], check=True)
        write_latest(OUT / f"Local-Memories-Setup-{VERSION}.exe", VERSION, f"{REPO}/", OUT)


if __name__ == "__main__":
    main()
