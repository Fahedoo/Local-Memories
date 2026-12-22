# Lancé par build.py. Dossier autonome : Python, Qt, ffmpeg et l'application.
import os
import re

ROOT = os.path.dirname(SPECPATH)
APP = os.path.join(ROOT, "app")
VERSION = os.environ["LM_VERSION"]

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                 VarStruct, VSVersionInfo)

nums = tuple(int(x) for x in VERSION.split(".")) + (0,)
info = VSVersionInfo(ffi=FixedFileInfo(filevers=nums, prodvers=nums), kids=[
    StringFileInfo([StringTable("040C04B0", [StringStruct("FileDescription", "Local Memories"),
                                             StringStruct("ProductName", "Local Memories"),
                                             StringStruct("FileVersion", VERSION), StringStruct("ProductVersion", VERSION)])]),
    VarFileInfo([VarStruct("Translation", [0x040C, 1200])])])

a = Analysis([os.path.join(APP, "main.py")], pathex=[APP, ROOT],
             datas=[(os.path.join(APP, n), ".") for n in ("window.qml", "library.js", "import.js", "chrome.js", "icon.ico")]
             + [(os.path.join(APP, "ffmpeg"), "ffmpeg"), (os.path.join(SPECPATH, "LICENCES.txt"), ".")],
             # chargés par PySide6 lui-même, donc invisibles pour PyInstaller
             hiddenimports=["PySide6." + m for m in ("QtCore", "QtGui", "QtNetwork", "QtOpenGL", "QtPositioning", "QtPrintSupport",
                                                     "QtQml", "QtQuick", "QtWebChannel", "QtWebEngineCore", "QtWidgets")],
             excludes=["tkinter", "unittest", "pydoc"])

# PyInstaller prend tous les modules QML de Qt : on retire ceux que l'application n'utilise pas.
MODS = "3D|Charts|DataVisualization|Graphs|Quick3D|Location|Sensors|RemoteObjects|Scxml|StateMachine|TextToSpeech|" \
       "VirtualKeyboard|Pdf|Test|QuickTest|WebView|WebSockets|Designer|Bluetooth|Nfc|SerialPort|Sql|SpatialAudio|Help"
DROP = re.compile(rf"(^|/)Qt6?({MODS})[A-Za-z0-9]*(\.dll|\.pyd|/)|/qml/(Qt5Compat|Qt|QtQuick/(Scene2D|Scene3D|VirtualKeyboard|Pdf))/"
                  r"|\.debug\.(pak|bin)|/translations/(?!qtwebengine_locales)|/qtwebengine_locales/(?!(fr|en-US|en-GB)\.pak)"
                  r"|plugins/(sqldrivers|position|sensors|designer|qmltooling)/|qtvirtualkeyboard|\.qmltypes$", re.I)
keep = lambda toc: [e for e in toc if not DROP.search(e[0].replace("\\", "/"))]
a.binaries, a.datas = keep(a.binaries), keep(a.datas)

exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Local Memories", console=False, upx=False,
          icon=os.path.join(APP, "icon.ico"), version=info)
COLLECT(exe, a.binaries, a.datas, name="Local Memories", upx=False)
