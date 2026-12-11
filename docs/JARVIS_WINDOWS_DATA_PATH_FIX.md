# JARVIS — PACKAGED WINDOWS DATA PATH REGRESSION FIX REPORT

## Problem
During startup on Windows desktop environments, the installed packaged executable crashed with:
```text
PermissionError: [WinError 5] Access is denied: 'C:\WINDOWS\system32\data'
```
This occurred when JARVIS was launched with the working directory set to `C:\Windows\System32` (or from shortcuts / system processes where the working directory is not the project root). The application was incorrectly resolving writable application data relative to the process's current working directory (`Path.cwd()`), causing it to attempt directory creation inside protected Windows system directories.

---

## Exact Root Cause
1. **Implicit Working-Directory Fallback**: In `app/config/loader.py`, `ensure_application_directories()` initialized the root directory via `root = base_dir or Path.cwd()`.
2. **Early Invocation on Configuration Load**: `get_settings()` automatically invoked `ensure_application_directories(settings)` with `base_dir=None` upon loading settings.
3. **Scattered `Path.cwd()` across Subsystems**: Multiple subsystems (`DatabaseManager`, `setup_logging`, `BackupManager`, `UpdateManager`, `ControlledDownloader`, `ImageInputHandler`, `ScreenshotTool`, and `PluginManager`) anchored relative paths to `Path.cwd()` when no explicit base directory was provided.
4. **Forbidden Directory Collision**: When launched from Windows shortcuts or system contexts where `Path.cwd()` defaulted to `C:\Windows\System32`, `mkdir(parents=True, exist_ok=True)` attempted to create `C:\Windows\System32\data`, `C:\Windows\System32\data\logs`, and `C:\Windows\System32\data\backups`, triggering a Win32 `PermissionError` (Access Denied).

---

## Previous Path Resolution
```text
main.py
  ↓
app/config/loader.py -> get_settings()
  ↓
ensure_application_directories(settings, base_dir=None)
  ↓
root = Path.cwd() (evaluates to C:\Windows\System32)
  ↓
db_path = root / "data/jarvis.db" -> C:\Windows\System32\data\jarvis.db
  ↓
pathlib.Path.mkdir("C:\Windows\System32\data")
  ↓
PermissionError: [WinError 5] Access is denied: 'C:\WINDOWS\system32\data'
```

---

## Corrected Path Resolution
A dedicated, authoritative path resolution module was introduced in `app/config/paths.py`. All writable user data paths are now strictly anchored to the Windows per-user application data directory, completely independent of the process's current working directory.

```text
main.py
  ↓
app/config/loader.py -> get_settings()
  ↓
ensure_application_directories(settings, base_dir=None)
  ↓
root = get_user_data_dir() -> %LOCALAPPDATA%\JARVIS
  ↓
db_path = root / "data/jarvis.db" -> %LOCALAPPDATA%\JARVIS\data\jarvis.db
  ↓
mkdir(%LOCALAPPDATA%\JARVIS\data) -> SUCCESS (user-writable)
```

---

## User Data Location
Authoritative Writable Data Root:
```text
%LOCALAPPDATA%\JARVIS\
├── data\
│   ├── jarvis.db
│   ├── jarvis.db-wal
│   ├── jarvis.db-shm
│   ├── logs\
│   │   └── jarvis.log
│   ├── downloads\
│   ├── screenshots\
│   ├── temp_vision\
│   ├── backups\
│   ├── updates\
│   └── plugins\
│       ├── plugin_state.json
│       └── secrets.json
```
- Windows: `%LOCALAPPDATA%\JARVIS` (`C:\Users\<User>\AppData\Local\JARVIS`)
- Override supported: `JARVIS_DATA_DIR` environment variable
- Linux/macOS fallback: `~/.local/share/jarvis`

---

## Resource Location
Authoritative Read-Only Bundled Resources:
- Frozen PyInstaller Executable: `sys._MEIPASS` / application directory (`%LOCALAPPDATA%\Programs\JARVIS`)
- Development / Source: Repository Root (`c:\Users\Asus\Desktop\JARVIS-upgraded`)

---

## Files Changed
1. **`app/config/paths.py`** (New): Centralized authoritative path resolution module providing `get_user_data_dir()`, `get_resource_dir()`, `resolve_data_path()`, `is_forbidden_system_directory()`, and `migrate_legacy_data_if_needed()`.
2. **`app/config/__init__.py`**: Exported path resolution functions.
3. **`app/config/loader.py`**: Updated `ensure_application_directories()` to use `get_user_data_dir()` instead of `Path.cwd()`, and added automatic non-destructive migration check.
4. **`app/database/connection.py`**: Updated `DatabaseManager` to resolve SQLite database paths with `resolve_data_path()`.
5. **`app/logging/logger.py`**: Updated `setup_logging()` to resolve log file paths using `resolve_data_path()`.
6. **`app/system/backup.py`**: Updated `BackupManager` to anchor default backup directories to `get_user_data_dir()`.
7. **`app/system/updater.py`**: Updated `UpdateManager` to anchor update staging directories to `get_user_data_dir()`.
8. **`app/browser/downloader.py`**: Updated `ControlledDownloader` to anchor default downloads to `get_user_data_dir()`.
9. **`app/vision/input_handler.py`**: Updated `ImageInputHandler` to anchor temporary vision files to `get_user_data_dir()`.
10. **`app/tools/builtin/screenshot.py`**: Updated `ScreenshotTool` to anchor screenshots to `get_user_data_dir()`.
11. **`app/plugins/manager.py`**: Updated `PluginManager` to anchor state and secrets to `get_user_data_dir()`, while scanning both bundled resources and user plugins.
12. **`app/security/path_validator.py`**: Updated `get_allowed_roots()` and `resolve_known_directory()` to include `get_user_data_dir()` and strictly prevent calling `mkdir()` on forbidden system directories.
13. **`app/core/lifecycle.py`**: Added check in developer workspace auto-opening to ignore forbidden system roots if launched from System32.
14. **`app/tools/builtin/file_search.py`**: Excluded protected Windows system directories from default candidate search roots.
15. **`app/system/startup.py`**: Resolved default `script_path` relative to `get_resource_dir()` rather than `Path.cwd()`.

---

## Regression Tests
Added comprehensive tests in `tests/test_data_path_working_directory_regression.py`:
- `test_user_data_dir_resolution_across_working_directories`: Verifies path resolution across application directory, temporary directory, System32, and arbitrary nested directory.
- `test_ensure_application_directories_does_not_create_system32_data`: Verifies `C:\Windows\System32\data` is never created when cwd is System32.
- `test_database_manager_in_system32`: Verifies SQLite database binds to user data root.
- `test_backup_and_update_managers_in_system32`: Verifies backups and updates use user data root.
- `test_lifecycle_headless_startup_from_system32`: Verifies full application lifecycle transitions to `READY` when process cwd is System32 without touching System32.

Automated Suite Result: **341 / 341 tests passed** (0 failures, 0 regressions).

---

## Packaged EXE Test
1. Rebuilt binary with PyInstaller: `scripts/build_package.py` -> `dist/JARVIS/JARVIS.exe` (164.00 MB bundle).
2. Deployed with installer: `installer/install.ps1` -> `%LOCALAPPDATA%\Programs\JARVIS\JARVIS.exe`.
3. Tested packaged executable directly:
   - `--diagnostics` mode exited with code `0`.
   - Normal GUI started cleanly, remained alive (`IsAlive = True`), and acquired native window handle (`HWND`).

---

## System32 Working Directory Test
Executed `scripts/test_system32_launch.ps1` with working directory explicitly set to `C:\Windows\System32`:
- `Pre-check`: Confirmed `C:\Windows\System32\data` did not exist.
- `Diagnostics from System32`: Exit code 0. `C:\Windows\System32\data` was NOT created.
- `Normal GUI Launch from System32`: Process started (PID 23496, Is Alive: True, HWND: 137466).
- `GUI Launch with --show from System32`: Process started (PID 15792, Is Alive: True, HWND: 203000).
- `Post-check`: Confirmed `C:\Windows\System32\data` was **NEVER** created across all runs.

---

## Installer Test
Executed `scripts/test_all_launch_methods.ps1`:
- Start Menu shortcut: Verified target `%LOCALAPPDATA%\Programs\JARVIS\JARVIS.exe`.
- Launch from arbitrary user folder (`C:\Users\Asus`): Process started and remained active (PID 6432, HWND 268536).
- Minimized tray launch (`--minimized`): Process started and remained active in background (PID 23124, HWND 334070).
- Application Catalog: Verified 182 applications discovered and registered; Notepad resolution succeeded (`notepad.exe`).

---

## Data Preservation
- Existing database (`data/jarvis.db`, 1,277,952 bytes) safely migrated to `%LOCALAPPDATA%\JARVIS\data\jarvis.db`.
- Active logs located at `%LOCALAPPDATA%\JARVIS\data\logs\jarvis.log` (141,807 bytes).
- No source data files were deleted or corrupted.
- Zero database schema or migration alterations performed.

---

## Final Status
**FIXED**

The installed packaged JARVIS GUI launches successfully without error even when its working directory is explicitly set to `C:\Windows\System32`.
