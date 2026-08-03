# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for the AI Pie Engine editor.

Build:
    pyinstaller ape.spec

Produces a single-file executable (`ape.exe` on Windows, `ape` on
Linux/macOS) in `dist/`. PyInstaller does NOT cross-compile: run this on
the OS you want an executable for. See packaging/README.md for the full
explanation and the Windows-specific build path.

Only data actually needed at runtime is bundled:
  - engine/localization/locales/*.json  (UI strings; loaded by path, so
    they must ship as data files, not just importable Python)
No project data is bundled -- see `editor/launch.py`'s
`_default_project_root` for why a frozen build creates its own project
folder under the user's home directory instead of trying to write inside
its own (temporary, non-persistent) extraction directory.
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

block_cipher = None
project_root = Path(SPECPATH)

datas = [
    (str(project_root / "engine" / "localization" / "locales"),
     "engine/localization/locales"),
]
# pygame-ce ships its own default font and a few data files it needs at
# runtime (e.g. for pygame.font.Font(None, size), which UIText relies on).
datas += collect_data_files("pygame")

hidden_imports = [
    "engine.components",  # side-effect import: registers built-in components
    "pygame",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]

a = Analysis(
    ["editor/launch.py"],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Not used by the editor at runtime; excluding keeps the bundle
        # smaller and the build faster.
        "matplotlib", "numpy.testing", "PySide6.QtWebEngineWidgets",
        "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
    ],
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="ape",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX compression on Qt binaries is a frequent source of
                # false-positive antivirus flags on Windows; skipped for
                # a build meant for other people to download and run.
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # windowed app: no terminal flashes open on Windows
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,  # add packaging/ape.ico (Windows) / .icns (macOS) here later
)
