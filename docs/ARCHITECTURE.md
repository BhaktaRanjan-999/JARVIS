# JARVIS Architecture & Subsystem Guide

## 1. Overview & Core Philosophy

JARVIS is built upon a modular, event-driven, service-oriented architecture designed to run as an unobtrusive, always-available background assistant for Windows desktop.

Key tenets:
1. **Single Responsibility**: Every subsystem maintains its own package boundaries and clear interfaces.
2. **Dependency Injection**: Services are registered into a central `ServiceContainer` rather than imported as global singletons.
3. **Resilience & Graceful Degradation**: Component failures (e.g. AI provider offline or microphone disconnected) downgrade the affected capability without crashing the application.
4. **Zero-Trust Security**: No tool or AI output has unrestricted system or command execution access.

---

## 2. Architecture Diagram

```
+-----------------------------------------------------------------------+
|                              main.py                                  |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                    ApplicationLifecycleManager                        |
|                                                                       |
|  [CONFIG] -> [LOGGING] -> [DATABASE] -> [SECURITY] -> [SERVICES]      |
|                                 |                                     |
|                                 v                                     |
|                        [TRAY & DESKTOP UI]                            |
|                                 |                                     |
|                                 v                                     |
|                             [READY]                                   |
+-----------------------------------+-----------------------------------+
                                    |
            +-----------------------+-----------------------+
            |                       |                       |
            v                       v                       v
+-----------------------+ +-------------------+ +-----------------------+
|      PySide6 UI       | |  Security Manager | |     Core Brain        |
| - MainWindow (HUD)    | | - Policy Engine   | | - Context Manager     |
| - SystemTrayManager   | | - Audit Logger    | | - Intent Router       |
| - SettingsDialog      | | - Permission Tiers| | - Task Planner        |
+-----------------------+ +---------+---------+ +-----------+-----------+
                                    |                       |
                                    v                       v
                          +-------------------+   +---------------------+
                          |   Tool Registry   |   |   AI Provider Layer |
                          | - Input Validation|   | - BaseAIProvider    |
                          | - BaseTool ABC    |   | - OpenAI / Mock     |
                          | - Execution Guard |   | - Function Calling  |
                          +---------+---------+   +---------------------+
                                    |
                                    v
                          +-------------------+
                          |  Database Manager |
                          | - SQLite WAL Mode |
                          | - Schema Engine   |
                          | - Repositories    |
                          +-------------------+
```

---

## 3. Subsystem Breakdown

### 3.1 Application Lifecycle (`app/core/lifecycle.py`)
Controls the application state through a state machine:
- `UNINITIALIZED`
- `CONFIGURING`
- `LOGGING_INITIALIZED`
- `DATABASE_INITIALIZED`
- `SECURITY_INITIALIZED`
- `SERVICES_INITIALIZED`
- `TRAY_INITIALIZED`
- `WAKEWORD_INITIALIZED`
- `READY`
- `PAUSED`
- `SHUTTING_DOWN`
- `STOPPED`
- `ERROR`

State changes notify registered listeners. Closing the UI window hides it from view, allowing JARVIS to remain active in the system tray.

### 3.2 Service Container (`app/core/container.py`)
Maintains references to all initialized services. It allows components to interact without hard-coded couplings, enabling mocking and alternative implementations during testing or upgrades.

### 3.3 Configuration (`app/config/`)
Powered by Pydantic V2 and `pydantic-settings`. Supports nested environment variables using `JARVIS_<SECTION>__<KEY>` (e.g. `JARVIS_DATABASE__PATH=data/jarvis.db`). Automatically ensures required directories (`data/`, `data/logs/`) exist at startup.

### 3.4 Structured Logging (`app/logging/`)
- Outputs human-readable lines or structured JSON format.
- Tags every log entry with `timestamp`, `level`, `component`, `event`, and optional structured metadata.
- Built-in credential redactor intercepts OpenAI keys, Anthropic keys, Google API keys, bearer tokens, and password fields before writing to console or disk.

### 3.5 Database & Persistence (`app/database/`)
- Uses SQLite with `PRAGMA journal_mode=WAL` for high-concurrency desktop usage without database locks.
- Versioned schema migration runner tracks applied migrations in `schema_migrations`.
- Implements Repository pattern (`ConversationRepository`, `AuditRepository`, `MemoryRepository`, `SettingsRepository`, `TaskRepository`).
- Can be migrated to PostgreSQL by implementing repository interfaces against SQLAlchemy or asyncpg.

### 3.6 Security & Permissions (`app/security/`)
- Enforces permission tiers: `READ`, `SAFE_EXECUTE`, `CONFIRM_REQUIRED`, `SENSITIVE`, `ADMIN`.
- Auto-approves operations at or below `default_permission`.
- Prompts for confirmation on elevated actions via `confirmation_handler`.
- Strictly blocks `ADMIN` actions by default.
- Records all authorization attempts to the audit log.

### 3.7 Tool & Skill Subsystem (`app/tools/`)
- `BaseTool` specifies input Pydantic schema, output schema, and permission tier.
- Validates arguments against schema prior to execution.
- Generates JSON function declarations for LLM tool calling.
- Traps exceptions within an isolated execution boundary.

### 3.8 AI Subsystem (`app/ai/`)
- Abstract `BaseAIProvider` decouples the core from any specific vendor API.
- Normalizes chat messages (`ChatMessage`) and structured tool calls (`ChatResponse`).
- Includes `MockAIProvider` for test, development, and offline operation.

### 3.9 Desktop UI & Tray (`app/ui/`)
- PySide6 desktop HUD with dark mode styling and status indicators.
- System tray integration with dynamic state icons (`STARTING`, `READY`, `PAUSED`, `ERROR`) and menu actions.
- Configurable window close behavior: when `close_to_tray` is enabled, closing the window minimizes to tray instead of terminating the background process.

### 3.10 Windows Auto-Startup (`app/system/startup.py`)
- Manages `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`.
- Operates under standard user privileges without requiring UAC elevation.
- Utilizes `pythonw.exe` when available to ensure completely silent launch on Windows login without opening a black command prompt window.

### 3.11 Single-Instance Enforcement (`app/core/single_instance.py`)
- Uses Qt local IPC (`QLocalServer` / `QLocalSocket`) mapped to `jarvis_instance_server_{user}`.
- If a user launches a duplicate JARVIS process, the secondary process notifies the running instance with `SHOW`, brings the existing main window to the foreground, and exits cleanly with exit code 0.
