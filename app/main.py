"""Local Memories, version logiciel : fenêtre Qt, import des ZIP, lecture vidéo intégrée.

L'interface de la bibliothèque reste celle de ../local_memories.py (constante HTML), adaptée au vol.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("LOCAL_MEMORIES_DATA")
            or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Local Memories")
if sys.stderr is None:  # lancé sans console (pythonw, .exe) : on garde un journal, dès le début pour ne rater aucune panne
    DATA.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(DATA / "journal.txt", "w", encoding="utf-8", buffering=1)
os.environ["PATH"] = str(HERE / "ffmpeg") + os.pathsep + os.environ.get("PATH", "")  # ffmpeg livré avec l'app, sinon le PATH
sys.path.insert(0, str(HERE))

import importer  # noqa: E402
import updater  # noqa: E402
from importer import lm  # noqa: E402

from PySide6 import QtMultimedia, QtQuick, QtWebChannel  # noqa: E402,F401  (types QML, qwebchannel.js)
from PySide6.QtCore import QFile, QIODevice, QObject, QStandardPaths, Qt, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication, QIcon  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtWebEngineQuick import QtWebEngineQuick  # noqa: E402

# Sans console, chaque appel à ffmpeg ferait clignoter une fenêtre noire.
lm.subprocess = SimpleNamespace(
    run=lambda *a, **k: subprocess.run(*a, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **k))


def adapt_html(html: str) -> str:
    """<video> devient <native-video> (library.js) dans la visionneuse, le diaporama et l'aperçu au survol."""
    def sub(pattern, repl, expected):
        nonlocal html
        html, n = re.subn(pattern, repl, html)
        if n != expected:
            raise RuntimeError(f"l'interface a changé : {pattern!r} trouvé {n} fois au lieu de {expected}")
    sub(r'<video src="\$\{(p?vsrc)\(it\)\}"( [a-z ]+)></video>', r'<native-video src="${\1(it)}"\2></native-video>', 3)
    sub(r"querySelector\('video'\)", "querySelector('native-video')", 2)
    sub(r"const HEVC=.*", "const HEVC=true;", 1)  # l'original d'abord ; s'il échoue, guardVideo demande la copie H.264
    sub(r'<div class="vfail">.*?</div>', '<div class="vfail">Cette vidéo est illisible : le fichier est sans doute abîmé.</div>', 1)
    return html.replace("</body>", "".join(
        f'<script src="/{n}.js"></script>' for n in ("qwebchannel", "import", "chrome", "library")) + "</body>")


class AppLibrary(lm.Library):
    def playable(self, it, hevc=False):
        if hevc:
            return it["path"]
        it["codec"] = "à convertir"  # demandé seulement quand Qt n'a pas su lire l'original
        return super().playable(it)


def make_handler(app: "App"):
    f = QFile(":/qtwebchannel/qwebchannel.js")
    if not f.open(QIODevice.OpenModeFlag.ReadOnly):
        raise RuntimeError("qwebchannel.js introuvable")
    html, js = "text/html; charset=utf-8", "text/javascript; charset=utf-8"
    page = adapt_html(lm.HTML)
    pages = {
             **{f"/{n}": ((HERE / n).read_bytes(), js) for n in ("library.js", "import.js", "chrome.js")},
             "/qwebchannel.js": (bytes(f.readAll()), js)}

    class AppHandler(lm.Handler):
        @property
        def lib(self):
            return app.lib

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if self.headers.get("Host", "").split(":")[0] == "127.0.0.1":
                if path == "/":  # l'état du moment est inscrit dans la page, pour qu'elle s'affiche juste du premier coup
                    state = {"PREFS": app.prefs, "HASLIB": app.lib is not None, "OPENING": app.phase == "opening"}
                    head = "<script>Object.assign(window," + json.dumps(state).replace("<", "\\u003c") + ")</script></head>"
                    return self._send(200, page.replace("</head>", head, 1).encode(), html, {"Cache-Control": "no-store"})
                if path in pages:
                    return self._send(200, *pages[path], extra={"Cache-Control": "no-store"})
                if app.lib is None:  # pas encore de bibliothèque : galerie vide
                    return self._send(200, b"[]", "application/json") if path == "/api/items" else self._send(404, b"not found")
            super().do_GET()
    return AppHandler


def local_path(url: str) -> Path:
    return Path(QUrl(url).toLocalFile() if url.startswith("file:") else url)


def media_root(folder: Path) -> Path:
    """Si on choisit la racine d'un export extrait, ses souvenirs sont dans `memories/`."""
    return folder / "memories" if (folder / "memories").is_dir() else folder


def default_destination() -> Path:
    pics = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation) or Path.home())
    if "onedrive" in str(pics).lower():  # éviter d'envoyer des Go de souvenirs dans le cloud
        pics = Path.home()
    return pics / "Local Memories" / "memories"


class App(QObject):
    """État de l'application. Modifié uniquement dans le fil principal ; les fils de travail passent par `_later`."""
    changed = Signal(str)
    updateChanged = Signal(str)
    _later = Signal(object)

    def __init__(self):
        super().__init__()
        self._later.connect(self._run, Qt.ConnectionType.QueuedConnection)
        self.lib: AppLibrary | None = None
        self.phase, self.message, self.zips, self.result = "accueil", "", [], None
        self.progress = {"done": 0, "total": 0, "name": "", "eta": None}
        self.dest = default_destination()
        self.need = self.free = 0
        self.cancel_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.frame_seen = False
        try:
            self.config = dict(json.loads((DATA / "config.json").read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.config = {}
        self.update = {"status": "none", "current": updater.VERSION, "version": "", "percent": 0,
                       "enabled": self.config.get("updates") is not False}
        self.update_info = None
        shutil.rmtree(DATA / "maj", ignore_errors=True)  # installateur de la dernière mise à jour
        if self.config.get("library"):
            self._open(Path(self.config["library"]))

    # --- fils de travail
    @Slot(object)
    def _run(self, fn):
        fn()

    def _work(self, fn):
        def guarded():
            try:
                fn()
            except Exception as e:  # rien ne doit laisser l'écran bloqué
                traceback.print_exc()
                msg = f"Une erreur est survenue : {e}"
                self._later.emit(lambda: self._fail(msg))
        self.worker = threading.Thread(target=guarded, daemon=True)
        self.worker.start()

    def _fail(self, message):
        self.phase, self.message = "accueil", message
        self._emit()

    def _emit(self):
        self.changed.emit(self.getState())

    @property
    def busy(self):
        return self.phase in ("analyse", "import", "opening")

    # --- appelé par la page et la fenêtre
    @Slot(result=str)
    def getState(self):
        return json.dumps({"phase": self.phase, "message": self.message, "zips": self.zips, "dest": str(self.dest),
                           "need": self.need, "free": self.free, "progress": self.progress, "result": self.result,
                           "hasLib": self.lib is not None})

    @Slot("QVariantList")
    def addPaths(self, urls):
        """ZIP, ou dossiers : un dossier avec des ZIP les ajoute, sinon il est ouvert comme bibliothèque."""
        if self.busy:
            return
        self.message = ""
        paths = [local_path(str(u)) for u in urls]
        folders = [p for p in paths if p.is_dir()]
        files = [p for p in paths if not p.is_dir()]
        inside = [z for d in folders for z in sorted(d.glob("*.zip"))]
        if folders and not inside and not files:
            return self._open(folders[0])
        known = {z["path"] for z in self.zips}
        new = [p for p in dict.fromkeys(files + inside) if str(p) not in known]
        self._analyse(new)

    def _analyse(self, new):
        self.phase = "analyse"
        self._emit()
        zips, dest = list(self.zips), self.dest

        def work():
            allz = zips + [importer.analyse(p) for p in new]
            ok = [Path(z["path"]) for z in allz if z["count"] and not z["error"]]
            need = importer.missing_bytes(ok, dest) if ok else 0
            free = importer.free_space(dest)

            def end():
                self.zips, self.need, self.free, self.phase = allz, need + importer.MARGIN * bool(need), free, "accueil"
                self._emit()
            self._later.emit(end)
        self._work(work)

    @Slot(int)
    def removeZip(self, i):
        if not self.busy and 0 <= i < len(self.zips):
            del self.zips[i]
            self._analyse([])

    @Slot(str)
    def setDestination(self, url):
        if self.busy or self.lib:
            return
        d = local_path(url)
        self.dest = (d if d.name == "Local Memories" else d / "Local Memories") / "memories"
        self._analyse([])

    @Slot()
    def startImport(self):
        zips = [Path(z["path"]) for z in self.zips if z["count"] and not z["error"]]
        if self.busy or not zips:
            return
        self.phase, self.message = "import", ""
        self.progress = {"done": 0, "total": 0, "name": "", "eta": None}
        self.cancel_event.clear()
        self._emit()
        dest, t0 = self.dest, time.monotonic()

        def progress(done, total, name):
            dt = time.monotonic() - t0
            eta = (total - done) * dt / done if done and dt > 2 else None

            def show():
                self.progress = {"done": done, "total": total, "name": name, "eta": eta}
                self._emit()
            self._later.emit(show)

        def work():
            try:
                res = importer.run(zips, dest, progress, self.cancel_event)
            except importer.Cancelled:
                return self._later.emit(lambda: (self._fail("Import arrêté. Relance-le quand tu veux : il reprendra où il en était."),
                                                 self._analyse([])))
            except importer.DiskFull:
                return self._later.emit(lambda: self._fail("Pas assez de place sur le disque : choisis un autre dossier."))
            except (OSError, *importer.ZIP_ERRORS) as e:
                msg = (f"Import interrompu : {getattr(e, 'strerror', None) or e}. Vérifie que le disque est branché et a de la place,"
                       " puis relance : il reprendra où il en était.")
                return self._later.emit(lambda: self._fail(msg))
            lib = AppLibrary(dest)

            def end():
                self.result, self.zips, self.need = res, [], 0
                self._use(lib)
                self.phase = "done"
                self._emit()
            self._later.emit(end)
        self._work(work)

    @Slot()
    def cancel(self):
        self.cancel_event.set()

    @Slot(str)
    def openFolder(self, url):
        if not self.busy:
            self._open(local_path(url))

    @Slot()
    def openLibrary(self):
        if self.lib and not self.busy:
            self.phase, self.message = "open", ""
            self._emit()
            self.phase = "accueil"

    def _open(self, folder):
        self.phase, self.message = "opening", ""
        self._emit()

        def work():
            root = media_root(folder)
            if not root.is_dir():
                return self._later.emit(lambda: self._fail(f"Dossier introuvable : {folder}. Si c'est un disque externe, branche-le puis rouvre l'app."))
            if not lm.scan(root):  # vérifié avant de créer un cache dans un dossier quelconque
                return self._later.emit(lambda: self._fail(f"Aucune photo ni vidéo dans {folder}."))
            lib = AppLibrary(root)

            def end():
                self._use(lib)
                self._analyse([]) if self.zips else None
                self.openLibrary() if not self.zips else None
            self._later.emit(end)
        self._work(work)

    def _use(self, lib):
        self.lib, self.dest, self.phase = lib, lib.root, "accueil"
        lib.pregen()
        self._save(library=str(lib.root))

    def _save(self, **values):
        self.config.update(values)
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            (DATA / "config.json").write_text(json.dumps(self.config), encoding="utf-8")
        except OSError:
            traceback.print_exc()

    @property
    def prefs(self):
        p = self.config.get("prefs")
        return p if isinstance(p, dict) else {}

    @Slot(str)
    def setPrefs(self, text):
        """Préférences d'affichage de la page (bannières fermées)."""
        self._save(prefs=json.loads(text))

    def on_frame(self, frame):
        if not self.frame_seen and frame.isValid():
            self.frame_seen = True

    @Slot(result=bool)
    def hasFrame(self):
        """Vrai si une image de la vidéo en cours a été décodée (Qt annonce une taille même quand il n'y arrive pas)."""
        return self.frame_seen

    @Slot(str, bool, result=QUrl)
    def mediaUrl(self, ident, converted):
        self.frame_seen = False
        it = self.lib and self.lib.by_id.get(ident)
        if not it:
            return QUrl()
        copy = self.lib.vcache / f"{ident}.mp4"
        return QUrl.fromLocalFile(str(copy if converted and copy.exists() else it["path"]))

    @Slot(str, result=QUrl)
    def overlayUrl(self, ident):
        it = self.lib and self.lib.by_id.get(ident)
        return QUrl.fromLocalFile(str(it["overlay"])) if it and it["overlay"] else QUrl()

    # --- mises à jour
    def _set_update(self, **values):
        self.update.update(values)
        self.updateChanged.emit(self.getUpdate())

    @Slot(result=str)
    def getUpdate(self):
        return json.dumps(self.update)

    @Slot(bool)
    def enableUpdates(self, on):
        self._save(updates=on)
        self._set_update(enabled=on)
        if on:
            self.checkUpdate()

    @Slot()
    def checkUpdate(self):
        """Au démarrage, pour l'app installée seulement. Sans Internet, on ne dit rien."""
        if not (self.update["enabled"] and self.update["status"] == "none" and (getattr(sys, "frozen", False) or updater._test)):
            return

        def work():
            try:
                info = updater.check()
            except (OSError, ValueError, updater.UpdateError) as e:
                return print("Mises à jour : vérification impossible :", e)
            if info:
                def show():
                    self.update_info = info
                    self._set_update(status="available", version=info["version"])
                self._later.emit(show)
        threading.Thread(target=work, daemon=True).start()

    @Slot()
    def installUpdate(self):
        if self.update["status"] not in ("available", "error") or not self.update_info:
            return
        if self.phase == "import":
            return self._set_update(status="error", error="Attends la fin de l'import, puis réessaie.")
        info, last = self.update_info, [-1]
        self._set_update(status="downloading", percent=0)

        def progress(done, total):
            p = done * 100 // total
            if p != last[0]:
                last[0] = p
                self._later.emit(lambda: self._set_update(percent=p))

        def work():
            try:
                setup = updater.download(info, DATA / "maj", progress)
            except (OSError, ValueError, updater.UpdateError) as e:
                print("Mises à jour : téléchargement impossible :", e)
                return self._later.emit(lambda: self._set_update(status="error", error="Le téléchargement a échoué."))
            self._later.emit(lambda: self._apply(setup))
        threading.Thread(target=work, daemon=True).start()

    def _apply(self, setup):
        if self.phase == "import":  # lancé pendant le téléchargement : on ne le coupe pas
            return self._set_update(status="error", error="Attends la fin de l'import, puis réessaie.")
        try:
            updater.install(setup)
        except OSError as e:
            print("Mises à jour : lancement impossible :", e)
            return self._set_update(status="error", error="L'installation n'a pas pu démarrer.")
        self._set_update(status="installing")
        QGuiApplication.quit()

    @Slot()
    def shutdown(self):
        self.cancel_event.set()
        if self.worker and self.phase == "import":
            self.worker.join(3)  # laisse le temps de retirer le fichier incomplet


def start():
    if sys.platform == "win32":  # icône propre dans la barre des tâches, et non celle de Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LocalMemories.App")
    QtWebEngineQuick.initialize()
    qt = QGuiApplication(sys.argv[:1])
    qt.setApplicationName("Local Memories")
    qt.setWindowIcon(QIcon(str(HERE / "icon.ico")))
    app = App()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    engine = QQmlApplicationEngine()
    engine._keep = (app, srv)
    engine.rootContext().setContextProperty("app", app)
    engine.rootContext().setContextProperty("startUrl", f"http://127.0.0.1:{srv.server_port}/")
    engine.load(QUrl.fromLocalFile(str(HERE / "window.qml")))
    if not engine.rootObjects():
        raise RuntimeError("la fenêtre n'a pas pu s'ouvrir")
    engine.rootObjects()[0].property("sink").videoFrameChanged.connect(app.on_frame)
    app.checkUpdate()
    return qt, engine, app


def main():
    try:
        qt, engine, _app = start()
        code = qt.exec()
        del engine
    except Exception:
        traceback.print_exc()
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, f"Local Memories n'a pas pu démarrer.\n\nDétails : {DATA / 'journal.txt'}",
                                             "Local Memories", 0x10)
        code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
