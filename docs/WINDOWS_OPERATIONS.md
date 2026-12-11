# Controlled Windows Computer-Operation Subsystem (Phase 8)

This document specifies the architecture, security policy, and operational semantics of the Phase 8 controlled Windows computer-operation subsystem in JARVIS.

---

## 1. Product Vision & Security Philosophy

JARVIS is designed to perform common Windows desktop tasks naturally without ever exposing the host machine to unrestricted or arbitrary operating system commands.

### Authoritative Security Principles
1. **The AI is strictly an untrusted requester**:
   - The AI reasoning layer receives natural-language input and proposes structured tool calls.
   - Every single proposed action is intercepted and verified by the `SecurityManager` and `ToolRegistry`.
   - The AI never bypasses permissions, auto-approves actions, or writes its own security policies.
2. **Zero Arbitrary Execution**:
   - Direct execution of raw PowerShell, CMD, VBScript, batch files, or arbitrary Python (`exec`, `eval`) is strictly blocked.
3. **Controlled Resolution**:
   - Executables must resolve through the `ControlledAppRegistry`, strictly matching known application signatures or validated paths within approved program directories.
4. **Strict Path Containment**:
   - All filesystem operations are verified by `PathValidator`. Path traversal (`..`), directory escape, and manipulation of Windows system folders (`C:\Windows`, `System32`, `Program Files`) are blocked.
5. **No Silent Overwrites or Destructive Deletions**:
   - Process killing is strictly prohibited in this phase.
   - File creation will fail safely if a file already exists unless explicit user overwrite permission is provided.

---

## 2. Windows Tool Catalog & Permission Matrix

| Tool Name | Class | Permission Tier | Purpose & Safety Constraints |
|:---|:---|:---|:---|
| `system_info` | `SystemInfoTool` | `READ` | CPU, RAM, disk, OS version, hostname, uptime, and active process count. |
| `process_info` | `ProcessInfoTool` | `READ` | Controlled process inspection. Identifies top RAM and CPU consumers. Read-only; no process killing. |
| `list_windows` | `ListWindowsTool` | `READ` | Lists visible top-level windows with title, HWND, and PID. |
| `get_active_window` | `GetActiveWindowTool` | `READ` | Retrieves title, HWND, and process details of the active foreground window. |
| `file_search` | `FileSearchTool` | `READ` | Natural language query search with depth limiting (max 5) and hidden folder exclusions. |
| `clipboard` (read) | `ClipboardTool` | `READ` | Safe reading of plain text from Windows clipboard. Content is redacted in logs. |
| `launch_app` | `LaunchAppTool` | `SAFE_EXECUTE` | Controlled application launch through `ControlledAppRegistry`. |
| `focus_window` | `FocusWindowTool` | `SAFE_EXECUTE` | Brings an application window to foreground. |
| `minimize_window` | `MinimizeWindowTool` | `SAFE_EXECUTE` | Minimizes target window to taskbar. |
| `maximize_window` | `MaximizeWindowTool` | `SAFE_EXECUTE` | Maximizes target window to fill display. |
| `restore_window` | `RestoreWindowTool` | `SAFE_EXECUTE` | Restores window to normal geometry. |
| `take_screenshot` | `ScreenshotTool` | `SAFE_EXECUTE` | Captures display safely to `data/screenshots/` without logging raw pixels. |
| `open_folder` | `OpenFolderTool` | `SAFE_EXECUTE` | Opens safe user folders (Downloads, Documents, Desktop, Project) in Windows Explorer. |
| `clipboard` (write) | `ClipboardTool` | `SAFE_EXECUTE` | Copies text to clipboard. Contents redacted in logs. |
| `volume_control` | `VolumeControlTool` | `SAFE_EXECUTE` | Adjusts volume up/down or toggles mute via Windows multimedia virtual keys. |
| `close_window` | `CloseWindowTool` | `CONFIRM_REQUIRED` | Posts `WM_CLOSE` to target window. Blocks critical system windows. Requires confirmation. |
| `create_folder` | `CreateFolderTool` | `CONFIRM_REQUIRED` | Creates a new folder in safe user locations. Blocks traversal. |
| `create_file` | `CreateFileTool` | `CONFIRM_REQUIRED` | Creates safe text/document file. Blocks scripts (`.exe`, `.bat`, `.ps1`) and prevents silent overwrite. |
| `input_control` | `InputControlTool` | `CONFIRM_REQUIRED` | Single bounded mouse or keyboard action with screen boundary verification. |

---

## 3. Subsystem Architectural Details

### A. Path Security (`app/security/path_validator.py`)
- Resolves all paths to canonical absolute paths (`Path.resolve()`).
- Traversal detection (`..` component checks).
- Whitelist of approved root spaces:
  - User Desktop (`~/Desktop`)
  - User Documents (`~/Documents`)
  - User Downloads (`~/Downloads`)
  - User Media (`~/Pictures`, `~/Videos`, `~/Music`)
  - Current Workspace Root (`Path.cwd()`)
  - Local Temp directory
- Rejection of Windows system directories (`C:\Windows`, `C:\Windows\System32`, `C:\Program Files`, `C:\ProgramData`).
- Safe extension enforcement for document creation (`.txt`, `.md`, `.json`, `.csv`, `.log`, `.py`).

### B. Controlled Process Inspection (`app/tools/builtin/process_info.py`)
- Uses `psutil.process_iter()` with controlled attribute queries (`pid`, `name`, `cpu_percent`, `memory_percent`, `memory_info`).
- Sorts and limits top resource consumers without process-table bloat.
- Handles exited or protected processes gracefully via `NoSuchProcess` and `AccessDenied` exception containment.
- Strictly read-only: contains zero API calls to terminate or kill processes.

### C. Directory Navigation (`app/tools/builtin/directory_nav.py`)
- Resolves natural language user directory references ("downloads", "documents", "desktop", "project").
- Enforces safe directory validation.
- Launches Explorer using `os.startfile(folder_path)` or `explorer.exe`.

### D. Safe File & Folder Creation (`app/tools/builtin/file_ops.py`)
- `CreateFolderTool`: creates folders in safe roots; reports if folder already exists without error.
- `CreateFileTool`: prevents silent overwrites; only replaces existing files when `overwrite=True` is explicitly specified. Blocks executable scripts.

### E. Sensitive Data Protection (`app/tools/builtin/clipboard.py`)
- Reads and writes Windows clipboard text via `win32clipboard`.
- Emits structured log events stating character count while strictly redacting the clipboard content from audit logs and telemetry.

### F. Bounded Keyboard & Mouse Input Automation (`app/tools/builtin/input_control.py`)
- Bounded to primary screen resolution (`GetSystemMetrics`). Rejects out-of-bounds or negative coordinates.
- Restricts text typing to 500 characters maximum.
- Validates key expressions against an allowed virtual key catalog.
- Strictly prohibits autonomous navigation loops or unmonitored scripts.

### G. System Volume Control (`app/tools/builtin/volume_control.py`)
- Emits standard Windows multimedia keystrokes:
  - `VK_VOLUME_UP` (0xAF)
  - `VK_VOLUME_DOWN` (0xAE)
  - `VK_VOLUME_MUTE` (0xAD)
- Stepped volume adjustments without direct driver manipulation.

---

## 4. Verification & Diagnostics

- **Automated Test Coverage**: 23 dedicated Phase 8 unit and integration tests in `tests/test_windows_operations_phase8.py`.
- **Command Routing Verification**: Verified multi-turn voice/text approval, natural language intent resolution, and safety rejection of elevated/administrative operations.
