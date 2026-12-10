# PyInstaller-Spezifikation: eine einzelne .exe für Windows 10/11 (64 Bit)
block_cipher = None

a = Analysis(
    ["start.py"],
    pathex=["."],
    datas=[("bkabrechnung/assets", "bkabrechnung/assets")],
    hiddenimports=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.Qt3DCore",
              "PySide6.QtMultimedia", "PySide6.QtNetwork", "unittest", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas, [],
    name="Betriebskostenabrechnung",
    debug=False, strip=False, upx=False, console=False,
    icon="bkabrechnung/assets/app.ico",
)
