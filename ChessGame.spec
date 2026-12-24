# -*- mode: python ; coding: utf-8 -*-
# One-file, windowed release. Build Windows .exe on Windows, Linux on Linux.
from pathlib import Path
import sys

root = Path(SPECPATH).resolve()
a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / "data" / "imgs"), "data/imgs")],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["chess", "pytest", "tests", "IPython"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ChessGame",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "data" / "chessgame.ico") if sys.platform == "win32" else None,
    version=str(root / "scripts" / "windows_version.txt") if sys.platform == "win32" else None,
)
