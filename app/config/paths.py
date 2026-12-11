"""Authoritative application path resolution for JARVIS.

Enforces clear separation between:
1. USER-WRITABLE DATA ROOT: %LOCALAPPDATA%\\JARVIS (or JARVIS_DATA_DIR)
2. BUNDLED RESOURCE ROOT: sys._MEIPASS / Application bundle directory
3. APPLICATION INSTALLATION ROOT: %LOCALAPPDATA%\\Programs\\JARVIS

Writable paths NEVER depend on the process's current working directory (cwd).
"""

import os
from pathlib import Path
import shutil
import sys
from typing import Optional


def get_user_data_dir() -> Path:
    """Return the authoritative writable user application data directory.
    
    Default on Windows: %LOCALAPPDATA%\\JARVIS
    Can be overridden via the JARVIS_DATA_DIR environment variable.
    """
    env_override = os.environ.get("JARVIS_DATA_DIR")
    if env_override:
        return Path(env_override).resolve()

    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return (Path(local_app_data) / "JARVIS").resolve()
        return (Path.home() / "AppData" / "Local" / "JARVIS").resolve()
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME")
        if xdg_data:
            return (Path(xdg_data) / "jarvis").resolve()
        return (Path.home() / ".local" / "share" / "jarvis").resolve()


def get_resource_dir() -> Path:
    """Return the authoritative read-only bundled application resources directory.
    
    In PyInstaller frozen mode: sys._MEIPASS or executable directory.
    In development/source mode: repository root directory.
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent

    # Source mode: app/config/paths.py -> root repository
    return Path(__file__).resolve().parent.parent.parent


def resolve_data_path(path: str | Path, base_dir: Optional[Path] = None) -> Path:
    """Resolve a writable data path against the user data root.
    
    If path is already absolute, it is resolved and returned directly.
    Otherwise, it is anchored to base_dir (if provided) or get_user_data_dir().
    """
    p = Path(path)
    if p.is_absolute():
        return p.resolve()
    base = base_dir or get_user_data_dir()
    return (base / p).resolve()


def is_forbidden_system_directory(path: str | Path) -> bool:
    """Check whether a path points to or resides within a sensitive Windows system directory."""
    raw = str(path).strip().lower()
    if not raw:
        return False

    system_roots = [
        os.environ.get("SystemRoot", r"C:\Windows"),
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"),
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "SysWOW64"),
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("ProgramData", r"C:\ProgramData"),
    ]
    for sys_dir in system_roots:
        if not sys_dir:
            continue
        canon = os.path.abspath(sys_dir).lower()
        if raw == canon or raw.startswith(canon + "\\") or raw.startswith(canon + "/"):
            return True
    return False


def migrate_legacy_data_if_needed(target_root: Optional[Path] = None) -> None:
    """Safely migrate legacy user data (database, configs) to user data root if not yet present.
    
    Never overwrites existing data. Never deletes source files.
    """
    dest_root = target_root or get_user_data_dir()
    dest_db = dest_root / "data" / "jarvis.db"

    # If the user-data database already exists, no migration needed
    if dest_db.exists():
        return

    # Check candidate source locations
    candidates = []

    # 1. Resource root (e.g. running from repo during development)
    res_root = get_resource_dir()
    if res_root != dest_root and not is_forbidden_system_directory(res_root):
        candidates.append(res_root / "data")

    # 2. Current working directory (ONLY IF safe and not a system directory)
    cwd = Path.cwd().resolve()
    if cwd != dest_root and not is_forbidden_system_directory(cwd):
        candidates.append(cwd / "data")

    for src_data in candidates:
        src_db = src_data / "jarvis.db"
        if src_db.exists() and src_db.is_file():
            try:
                dest_root_data = dest_root / "data"
                dest_root_data.mkdir(parents=True, exist_ok=True)

                # Copy database file
                shutil.copy2(str(src_db), str(dest_db))

                # Copy WAL/SHM if present
                src_wal = src_data / "jarvis.db-wal"
                if src_wal.exists():
                    shutil.copy2(str(src_wal), str(dest_root_data / "jarvis.db-wal"))
                src_shm = src_data / "jarvis.db-shm"
                if src_shm.exists():
                    shutil.copy2(str(src_shm), str(dest_root_data / "jarvis.db-shm"))

                # Copy plugin state / secrets if present
                src_plugins = src_data / "plugins"
                dest_plugins = dest_root_data / "plugins"
                if src_plugins.exists() and src_plugins.is_dir():
                    dest_plugins.mkdir(parents=True, exist_ok=True)
                    for pf in ["plugin_state.json", "secrets.json"]:
                        src_pf = src_plugins / pf
                        dest_pf = dest_plugins / pf
                        if src_pf.exists() and not dest_pf.exists():
                            shutil.copy2(str(src_pf), str(dest_pf))

                break  # Successfully migrated from the first valid source
            except Exception:
                # Do not fail application startup if legacy migration encounters a read error
                pass
