# -*- mode: python ; coding: utf-8 -*-
# Portable: ΕΝΑ .exe χωρίς φάκελο (αποσυμπιέζεται σε προσωρινό φάκελο σε κάθε εκκίνηση).
# Build:  pyinstaller --noconfirm --distpath dist-portable --workpath build/portable GrandwayBatchReport-portable.spec
# (ο installer χτίζεται από το GrandwayBatchReport.spec, φάκελος με _internal)
from PyInstaller.utils.hooks import collect_submodules

datas = [
    ("otdr_report/fonts", "otdr_report/fonts"),
    ("otdr_report/icon.ico", "otdr_report"),
    ("otdr_report/assets", "otdr_report/assets"),
]

a = Analysis(
    ["run_app.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=collect_submodules("reportlab.graphics.barcode"),
    excludes=["tkinter", "matplotlib", "PyQt5", "PyQt6", "PySide2", "IPython", "scipy",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
              "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="GrandwayBatchReport",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="otdr_report/icon.ico",
    version="installer/version_info.txt",
)
