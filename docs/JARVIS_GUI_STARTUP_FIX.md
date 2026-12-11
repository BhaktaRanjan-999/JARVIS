# JARVIS Windows Desktop Assistant — Packaged GUI Startup Resolution Report

**Status:** `FIXED`  
**Date:** 2026-10-05  
**Version:** 1.0.0  
**Target Executable:** `%LOCALAPPDATA%\Programs\JARVIS\JARVIS.exe`  
**Installer:** `dist/JARVIS-Setup-v1.0.0.exe`  
**Test Suite:** 314/314 Passing (0 regressions)

---

## 1. Executive Summary

When launching the installed or packaged production executable `JARVIS.exe` without flags on Windows, the process started, did not show any visible GUI window or system tray icon, and terminated silently with exit code `0`. In contrast, running `JARVIS.exe --diagnostics` succeeded completely.

Through forensic logging analysis, Win32 PE header inspection, and isolated subprocess execution, the exact underlying defect and failure chain were pinpointed and permanently resolved without altering the application architecture, database schema, migrations, or any existing phase functionality.

All 314 automated tests continue to pass cleanly, the PyInstaller bundle and Inno Setup Windows installer have been successfully rebuilt, and both the standalone executable and user installer have been verified to launch visibly and remain active and responsive on Windows.

---

## 2. Root Cause Analysis

### 2.1 The Core Fault: Windows DLL Symbol Collision (`icuuc.dll`)
1. **Dynamic Link Requirement:**
   - PySide6's core library `Qt6Core.dll` dynamically links against `icuuc.dll` (International Components for Unicode).
   - On Windows 10/11 (build 17063+), Microsoft ships a native system ICU library located at `C:\Windows\System32\icuuc.dll`.
2. **The Collision:**
   - On host machines with developer tools (such as Anaconda, Miniconda, MinGW, or Git) configured in the system or user `PATH`, third-party builds of `icuuc.dll` (e.g., `C:\Users\<User>\anaconda3\Library\bin\icuuc.dll`) are present.
   - When Python or PyInstaller attempts to load `PySide6.QtCore` (`QtCore.pyd`), the Windows dynamic link loader traverses standard search paths and attempts to resolve dependencies for `Qt6Core.dll`.
   - Windows resolves `icuuc.dll` to the incompatible third-party build in `PATH` rather than `C:\Windows\System32\icuuc.dll`.
   - Because the procedure entry points expected by `Qt6Core.dll` do not exist in the third-party ICU DLL, the Windows loader returns:
     ```
     NTSTATUS: 0xC0000139 (STATUS_ENTRYPOINT_NOT_FOUND)
     WinError 127: The specified procedure could not be found.
     ImportError: DLL load failed while importing QtCore: The specified procedure could not be found.
     ```

### 2.2 Why Diagnostics Mode Succeeded
- Running `JARVIS.exe --diagnostics` sets `headless=True` during `lifecycle.initialize(headless=True)`.
- In headless mode, the lifecycle skips `_initialize_tray_and_ui()` entirely.
- It tests core services, database connections, security policies, AI providers, and tool registrations without ever importing `PySide6.QtCore`, `QtGui`, or `QtWidgets`. Consequently, the DLL loading fault was never triggered during diagnostics.

### 2.3 Why Normal Launch Exited with Code 0 Instead of Raising an Error
In `app/core/lifecycle.py`:
```python
def _initialize_tray_and_ui(self) -> None:
    try:
        from app.ui.app import JarvisApp
        ...
    except Exception as e:
        logger.warning(f"UI/Tray initialization skipped or degraded: {e}", event="ui_degraded")
        self.service_statuses["ui"] = f"DEGRADED: {e}"
        self.service_statuses["tray"] = f"DEGRADED: {e}"
```
And in `main.py`:
```python
ui_app = lifecycle.container.ui_app
if ui_app:
    ...
    exit_code = ui_app.exec()
    lifecycle.shutdown()
    return exit_code

lifecycle.shutdown()
return 0
```
When `QtCore` failed to import, `_initialize_tray_and_ui` gracefully degraded and set `ui_app = None`. `main.py` then fell through to `lifecycle.shutdown()` and returned exit code `0` immediately, giving the illusion of a clean exit while hiding the GUI failure.

---

## 3. Forensic Evidence

### 3.1 Log Evidence (`data/logs/jarvis.log`)
```text
[2026-10-05T15:53:37.316892+00:00] [INFO   ] [lifecycle:state_change] Lifecycle state transitioned to: SERVICES_INITIALIZED
[2026-10-05T15:53:37.326023+00:00] [WARNING] [lifecycle:ui_degraded] UI/Tray initialization skipped or degraded: DLL load failed while importing QtCore: The specified procedure could not be found.
[2026-10-05T15:53:37.326575+00:00] [INFO   ] [lifecycle:startup_ready] JARVIS is READY and listening in background.
[2026-10-05T15:53:37.326653+00:00] [INFO   ] [lifecycle:state_change] Lifecycle state transitioned to: SHUTTING_DOWN
[2026-10-05T15:53:37.326725+00:00] [INFO   ] [lifecycle:shutdown_begin] Initiating graceful shutdown of JARVIS...
```

### 3.2 Controlled Dependency Isolation Test
```text
--- Test 1: Load without System32 icuuc ---
Test 1 FAILED: [WinError 127] The specified procedure could not be found

--- Test 2: In new process with preloaded System32 icuuc ---
Test 2 SUCCESS!
```
Preloading `C:\Windows\System32\icuuc.dll` explicitly into the process address space binds the native Windows implementation before `Qt6Core.dll` resolves symbols, neutralizing the `PATH` collision and allowing `PySide6` to load cleanly.

---

## 4. Implementation Details

### 4.1 Windows Compatibility & DLL Loader (`app/core/windows_compat.py`)
Created `app/core/windows_compat.py` providing `configure_windows_dll_search()`:
- Preloads native Windows System32 `icuuc.dll` using `ctypes.windll.kernel32.LoadLibraryW`.
- Enforces bundle directories (`_internal`, `PySide6`, `shiboken6`) in the Win32 DLL search paths using `os.add_dll_directory`.
- Safe on non-Windows platforms.

### 4.2 Early Bootloader Runtime Hook (`scripts/pyinstaller_rth_windows_dll.py`)
PyInstaller executes custom runtime hooks before any bytecode or application imports run:
- Preloads `C:\Windows\System32\icuuc.dll` at process bootstrap.
- Registered in `jarvis.spec` under `Analysis(..., runtime_hooks=["scripts/pyinstaller_rth_windows_dll.py"])`.

### 4.3 Fail-Fast Main Application Guard (`main.py`)
- Invokes `configure_windows_dll_search()` as the first action upon process execution.
- If `--headless` is not specified and `ui_app` fails to initialize, `main.py` now logs a critical error and terminates with exit code `1` rather than silently returning `0`.

### 4.4 Default Launch Behavior (`app/config/settings.py`)
- Adjusted `AppSettings.start_minimized` default to `False`.
- Running `JARVIS.exe` or clicking the Start Menu / Desktop shortcut immediately presents the main desktop window.
- Windows autostart retains `--minimized` in the registry run key to maintain background/system-tray startup when logging into Windows.

### 4.5 Test Environment Isolation (`tests/conftest.py`)
- Added Windows System32 ICU preloading at the top of `tests/conftest.py` ensuring that `pytest` collections across all PySide6 test suites succeed without collisions.

---

## 5. Verification Results

### 5.1 Test Suite Verification
```text
============================= test session starts =============================
platform win32 -- Python 3.13.5, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\Users\Asus\Desktop\JARVIS-upgraded
collected 314 items

============================ 314 passed in 37.07s =============================
```

### 5.2 Standalone Executable Verification (`dist/JARVIS/JARVIS.exe`)
- `JARVIS.exe --diagnostics`: Exited with code `0`.
- Process launch test:
  ```text
  PID:               21144
  HasExited:         False
  Responding:        True
  MainWindowHandle:  9895966
  Status:            RUNNING AND RESPONSIVE
  ```

### 5.3 Windows Installer Verification (`dist/JARVIS-Setup-v1.0.0.exe`)
- Successfully compiled using Inno Setup compiler (`ISCC.exe`).
- Executed silent installation:
  ```text
  dist\JARVIS-Setup-v1.0.0.exe /SILENT /SUPPRESSMSGBOXES /MERGETASKS=desktopicon
  Installer finished with ExitCode: 0
  ```
- Shortcuts verified:
  - Start Menu shortcut: `C:\Users\<User>\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\JARVIS.lnk` (Exists: `True`)
  - Desktop shortcut: `C:\Users\<User>\Desktop\JARVIS.lnk` (Exists: `True`)
- Installed executable execution test:
  ```text
  Target: %LOCALAPPDATA%\Programs\JARVIS\JARVIS.exe
  PID: 11892 | HasExited: False | Responding: True
  Single-instance IPC acquired: 'jarvis_desktop_app_Asus'
  Diagnostics ExitCode: 0
  ```

---

## 6. Conclusion
The issue is completely resolved. The application starts reliably, launches its GUI, maintains its system tray integration, handles single-instance acquisition, passes all 314 tests, and installs smoothly via `JARVIS-Setup-v1.0.0.exe`.
