# JARVIS Production Deployment & Operations Guide

## 1. System Requirements

- **Operating System**: Windows 10 (Version 2004 / Build 19041 or newer) or Windows 11 (64-bit).
- **Architecture**: x86_64 / amd64.
- **Python Runtime (if running from source)**: Python 3.12 or 3.13 (64-bit).
- **RAM**: Minimum 4 GB (8 GB recommended for local OCR or local AI models).
- **Storage**: Minimum 500 MB free disk space.
- **Audio (Optional for voice features)**: Microphone input device and speakers/headphones for TTS audio output.

---

## 2. Installation Methods

### Method A: Standalone Windows Installer (`JARVIS-Setup-1.0.0.exe`)
1. Download `JARVIS-Setup-1.0.0.exe`.
2. Run the setup executable. No administrator privileges are required; the application installs to `%LOCALAPPDATA%\Programs\JARVIS`.
3. Select whether to create a Desktop shortcut and whether to enable automatic launch on Windows login.
4. Click **Install**. The setup creates Start Menu entries and launches JARVIS into the system tray.

### Method B: PowerShell Automated Deployment (`installer/install.ps1`)
Run in PowerShell:
```powershell
.\installer\install.ps1 -DesktopShortcut -StartWithWindows -LaunchAfterInstall
```

### Method C: Portable Release Bundle
Extract `JARVIS-v1.0.0-windows-x64.zip` to any folder on your PC and double-click `JARVIS.exe`.

---

## 3. Configuration & Production Hardening

In production environments, configure settings via environment variables (`JARVIS_` prefix) or `.env`:

```ini
# Environment Mode
JARVIS_APP__ENV=production
JARVIS_APP__DEBUG=false
JARVIS_APP__START_MINIMIZED=true

# Security Enforcement
JARVIS_SECURITY__REQUIRE_CONFIRMATION=true
JARVIS_SECURITY__RESTRICTED_EXECUTION=true
JARVIS_SECURITY__DEFAULT_PERMISSION=SAFE_EXECUTE

# AI Provider Configuration
JARVIS_AI__PROVIDER=openai
JARVIS_AI__OPENAI_API_KEY=sk-...
JARVIS_AI__MODEL=gpt-4o

# Structured Logging & Rotation
JARVIS_LOGGING__LEVEL=INFO
JARVIS_LOGGING__FILE_PATH=data/logs/jarvis.log
JARVIS_LOGGING__MAX_BYTES=10485760
JARVIS_LOGGING__BACKUP_COUNT=5
```

### Automatic Production Hardening Rules:
- Setting `JARVIS_APP__ENV=production` automatically forces `debug=false`.
- Confirmation requirements and command execution restrictions cannot be disabled in production mode.
- Log outputs automatically mask credentials, authorization headers, passwords, and private API keys.

---

## 4. System Tray & Background Operations

JARVIS is designed as a persistent background desktop assistant:
- **Minimize on Close**: Closing the main window (`X`) minimizes JARVIS directly to the system taskbar tray without stopping background timers, automations, or wake-word listening.
- **Single Instance Guard**: Launching JARVIS a second time signals the running instance to bring its window to the foreground and terminates the secondary process cleanly.
- **Tray Context Menu**:
  - **Open JARVIS**: Displays the main chat HUD window.
  - **Voice Controls**: Pause Listening, Resume Listening, Interrupt Speech.
  - **Toggle Wake Word**: Enable or disable background microphone listening for *"Hey JARVIS"*.
  - **Diagnostics**: Runs live system readiness checks.
  - **Manager Dialogs**: Quick access to Memories, Automations, Developer Agent, Vision, and Plugins.
  - **Restart**: Gracefully tears down services and relaunches the application process.
  - **Exit**: Performs complete shutdown and closes the database cleanly.

---

## 5. Backup & Disaster Recovery

JARVIS provides automated, integrity-verified backup snapshotting:

### Creating a Backup
1. Voice / Chat Command: *"Create a backup"* or *"Backup my data"*
2. CLI / Tool Call: `create_backup`
3. Backups are stored in `data/backups/jarvis_backup_YYYYMMDD_HHMMSS.zip`.
4. The backup bundle contains:
   - SQLite database (`data/jarvis.db`) via atomic SQLite backup API.
   - Plugin state and user automations.
   - Cryptographic manifest (`backup_manifest.json`) containing SHA-256 hashes of every file.
   - **Crucial Security Rule**: API keys, credentials, and passwords (`secrets.json`, `.env`) are **never** included in backups.

### Restoring from Backup
Tool Call: `restore_backup(backup_path="data/backups/jarvis_backup_20261002_150000.zip")`
- Restoration validates archive structure and recalculates SHA-256 hashes against the manifest.
- Requires explicit user confirmation (`CONFIRM_REQUIRED`).

---

## 6. System Health & Diagnostics

Run self-diagnostics at any time:
```powershell
python main.py --diagnostics
# Or for packaged executable:
.\JARVIS.exe --diagnostics
```

The diagnostics engine audits 14 core subsystems and outputs structured `PASS`, `WARNING`, or `FAIL` assessments across:
1. Runtime & Platform
2. Configuration & Environment
3. Database (SQLite WAL)
4. Security & Policy Engine
5. AI Model Provider
6. Audio Input (Microphone hardware)
7. Audio Output (TTS synthesis)
8. Browser Automation
9. Developer Agent
10. Vision & Screen Understanding
11. Scheduler & Background Automation
12. Plugins & Integrations
13. Backup & Recovery Store
14. Tool Registry (79 registered tools)

---

## 7. Clean Uninstallation

### Standard Uninstallation
Run `installer/uninstall.ps1` or use Windows **Apps & Features** / **Add or Remove Programs**:
1. Gracefully halts running JARVIS processes.
2. Removes Start Menu and Desktop shortcuts.
3. Cleans Windows auto-startup registry entries from `HKCU`.
4. Removes application binaries and libraries.

### Data Preservation Choice
The uninstaller provides an explicit choice:
- **Default (Recommended)**: Preserves user memories, database records, and settings in `%LOCALAPPDATA%\Programs\JARVIS\data` so data remains intact if reinstalled.
- **Complete Purge (`-PurgeUserData`)**: Deletes all binaries and user data completely.
