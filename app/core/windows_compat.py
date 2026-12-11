"""Windows runtime compatibility and DLL loader utilities."""

import os
import sys
from pathlib import Path


def configure_windows_dll_search() -> None:
    """Configure DLL search paths and preload native Windows libraries.

    Prevents symbol collision (such as WinError 127 / NTSTATUS 0xc0000139) caused
    by third-party tools in PATH (e.g. Anaconda, Git, MinGW) that ship mismatched
    versions of libraries like icuuc.dll required by Qt6Core.dll.
    """
    if sys.platform != "win32":
        return

    # 1. Preload native Windows System32 icuuc.dll if present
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

    # 2. Ensure application / bundle internal directories are in DLL search paths
    try:
        if getattr(sys, "frozen", False):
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
