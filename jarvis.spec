# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification file for building production JARVIS Windows desktop executable."""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# Base directory
base_dir = Path.cwd()

# Additional data files to bundle (assets, templates, sample plugin)
datas = [
    (str(base_dir / "assets"), "assets"),
    (str(base_dir / ".env.example"), "."),
    (str(base_dir / "plugins" / "system_summary"), "plugins/system_summary"),
    (str(base_dir / "README.md"), "."),
]

# Hidden imports required by dynamic loaders and PySide6 plugins
hiddenimports = [
    "pydantic",
    "pydantic_settings",
    "pydantic_core",
    "PySide6",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtNetwork",
    "packaging.version",
    "sqlite3",
    "hashlib",
    "zipfile",
    "app",
    "app.__version__",
    "app.config",
    "app.core",
    "app.logging",
    "app.database",
    "app.security",
    "app.tools",
    "app.ai",
    "app.voice",
    "app.automation",
    "app.memory",
    "app.developer",
    "app.vision",
    "app.plugins",
    "app.integrations",
    "app.system",
    "app.ui",
    "pyaudio",
    "speech_recognition",
    "win32com",
    "win32com.client",
    "pythoncom",
    "pywintypes",
]

# Heavy dev/ML modules to exclude from package
excludes = [
    "tests",
    "pytest",
    "_pytest",
    "IPython",
    "ipykernel",
    "jupyter",
    "jupyterlab",
    "torch",
    "torchvision",
    "transformers",
    "ultralytics",
    "polars",
    "pandas",
    "matplotlib",
    "scipy",
    "safetensors",
]

a = Analysis(
    ["main.py"],
    pathex=[str(base_dir)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["scripts/pyinstaller_rth_windows_dll.py"],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JARVIS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # Windows GUI application (no flashing console window)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(base_dir / "assets" / "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="JARVIS",
)
