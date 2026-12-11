# PyInstaller runtime hook for JARVIS
# Executes before any other modules or scripts are loaded in the packaged application
import os
import sys
from pathlib import Path

if sys.platform == "win32":
    # 1. Preload native Windows System32 icuuc.dll into the process space to prevent
    # symbol collision from third-party tools in PATH (e.g. Anaconda/Miniconda)
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    icu_path = Path(system_root) / "System32" / "icuuc.dll"
    if icu_path.is_file():
        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.windll.kernel32
            kernel32.LoadLibraryW.argtypes = [wintypes.LPCWSTR]
            kernel32.LoadLibraryW.restype = wintypes.HMODULE
            kernel32.LoadLibraryW(str(icu_path))
        except Exception:
            pass

    # 2. Add bundle directories and PySide6/shiboken6 to DLL search paths
    try:
        base_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        for sub in ["", "PySide6", "shiboken6"]:
            target = base_dir / sub if sub else base_dir
            if target.is_dir():
                try:
                    os.add_dll_directory(str(target))
                except Exception:
                    pass
    except Exception:
        pass
