# JARVIS - Windows Desktop AI Assistant

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![UI](https://img.shields.io/badge/desktop_ui-PySide6-41CD52.svg)](https://www.qt.io/qt-for-python)
[![Database](https://img.shields.io/badge/database-SQLite_WAL-003B57.svg)](https://www.sqlite.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

JARVIS is a modular, production-quality personal AI assistant designed specifically for the Windows desktop ecosystem.

---

## Key Highlights

- **Windows System Tray Resident**: Stays active in the background. Closing the desktop interface minimizes to the tray without interrupting ongoing operations.
- **Voice Interaction Foundation**: Non-blocking audio pipeline featuring hardware discovery via PyAudio, wake-word detection ("Hey JARVIS"), pluggable STT (`speech_recognition`, SAPI, mock), responsive TTS (`WindowsSapiTTSProvider`, mock), active speech interruption, and explicit visual state indicators in tray and desktop UI.
- **Explicit Lifecycle State Machine**: Deterministic startup sequence (`Configuration -> Logging -> Database -> Security -> Services -> UI -> Wake-Word -> READY`) with fault tolerance and graceful degradation.
- **Multi-Tiered Security Model**: Five distinct permission tiers (`READ`, `SAFE_EXECUTE`, `CONFIRM_REQUIRED`, `SENSITIVE`, `ADMIN`) with audit logging. Elevated actions require explicit user confirmation; `ADMIN` actions are blocked by default. All voice and text commands strictly route through this security model.
- **Provider-Agnostic AI Layer**: Abstracted LLM integration allowing instant swapping between OpenAI, Google Gemini, Anthropic, local models (Ollama), or offline mock providers with multi-turn conversation persistence.
- **Controlled Windows Skills & Tools (79 registered tools)**:
  - **Security Hardening & Production Packaging (Phase 15)**: Complete 20-vector threat modeling (`SECURITY_THREAT_MODEL.md`), production environment enforcement (`env=production` forces strict restrictions, non-debug, mandatory confirmations), prompt-injection defenses with context delimiting, 14-subsystem health diagnostics engine (`main.py --diagnostics`), automated point-in-time backup/restore with SHA-256 integrity and secret exclusion (`create_backup`, `restore_backup`), safe staged update architecture (`UpdateManager`), PyInstaller spec (`jarvis.spec`), and dual Windows installer mechanisms (Inno Setup `.iss` and native PowerShell `install.ps1`/`uninstall.ps1`) with user data preservation controls.
  - **Advanced Integrations & Plugin System (Phase 14)**: Dynamic plugin discovery, lifecycle management (`DISCOVER` -> `VALIDATE` -> `LOAD` -> `ENABLE` -> `DISABLE` -> `SHUTDOWN`), capability-based permission mappings, sandboxed developer SDK (`BasePlugin`, `PluginContext`), decoupled `EventBus` with automatic credential masking, isolated secrets store, and production adapters for Windows Media/Spotify, GitHub, Email (`CONFIRM_REQUIRED`), Calendar, Discord/Chat, Smart Home, Game Server, secure 6-digit PIN companion pairing, and safe network client with SSRF mitigation.
  - **Vision & Screen Understanding (Phase 13)**: Provider-independent visual perception (`OpenAIVisionProvider`, `LocalVisionProvider`, mock), OCR (`LocalOCRProvider`, mock), screen analysis, descriptive UI element detection with qualitative confidence levels, visual error traceback correlation with Phase 12 developer workspaces, browser vision privacy protection, clipboard image analysis, camera frame capture with disabled-by-default guard, and automatic secret redaction. Strictly descriptive (no autonomous clicking).
  - **Developer Agent & Coding Subsystem (Phase 12)**: Workspace boundaries, project detection & indexing (FastAPI, Python, Node, Next.js, Java), bounded code reading & search, risk-classified controlled terminal execution, unified diff preview with automated backups (`.jarvis/backups/`) and rollback, test runner metrics parsing, Git status/diff/log/commit, and secret redaction.
  - **Automation, Scheduling & Notifications (Phase 11)**: Background scheduler surviving window closing, natural language time parser, recurring reminders, countdown timers, trigger-condition-action rule engine, quiet hours DND policy, and multi-channel toast/voice delivery.
  - **Long-Term Memory & Personalization (Phase 10)**: Persistent memory engine (`remember_fact`, `recall_memory`, `forget_memory`, `list_memories`), privacy guard filtering credentials/cards/keys, semantic key conflict superseding, keyword/phrase relevance scoring, and lean context injection.
  - **Browser Automation & Web Intelligence (Phase 9)**: Bounded web search (`web_search`), website launcher (`open_website`), clean webpage reader and summarization with context bounds (`read_webpage`), browser navigation history (`browser_back`, `browser_forward`, `browser_reload`, `get_page_info`), interactive element manipulation (`click_page_element`, `fill_text_field`, `press_browser_key`), and controlled downloads (`download_file`).
  - **App & Window Operations**: Controlled launcher, app detection, visible window listing, active window detection, focus, minimize, maximize, restore, and graceful close with confirmation.
  - **System & Process Telemetry**: Full system metrics (CPU, RAM, storage, OS, uptime, active process count) and controlled process inspection (top RAM hogs, top CPU consumers, strictly read-only).
  - **File Operations & Navigation**: Natural language file search, safe Explorer directory navigation (Downloads, Documents, Desktop, Project), safe folder and text file creation with path traversal prevention and overwrite protection.
  - **Hardware & Multimedia Control**: Screenshots saved safely to `data/screenshots/`, plain-text clipboard read/write with sensitive data redaction, system volume stepping and mute toggle, and bounded single-action mouse/keyboard automation.
- **Dedicated PySide6 Manager Dialogs**:
  - `PluginManagerDialog`: Discovered & installed plugins table, manifest inspector, per-plugin configuration & secret management, and external integration health dashboard.
  - `VisionManagerDialog`: Screen capture & visual analysis, OCR text extraction, UI element detector, and privacy/retention controls.
  - `DeveloperManagerDialog`: Workspace overview, code search, test runner, and Git status & diff.
  - `AutomationManagerDialog`: Task board, reminder list, timers, and automation rules.
  - `MemoryManagerDialog`: Memory viewer, search, editing, and privacy controls.
- **SSRF & Browser Security Subsystem**: Strict protocol whitelisting (HTTP/HTTPS only), dangerous scheme blocking (`javascript:`, `file:`, `data:`), cloud metadata protection (`169.254.169.254`), and automatic interception of credential/payment interactions with user confirmation.
- **Path Security Subsystem**: Enforces strict containment of file operations within safe user roots, blocks traversal attacks (`..`), and protects critical Windows system folders (`C:\Windows`, `System32`, `Program Files`).
- **Enterprise Persistence Foundation**: SQLite database with Write-Ahead Logging (WAL) concurrency and repository abstractions ready for seamless migration to PostgreSQL.
- **Structured Redacted Logging**: ISO 8601 timestamps, component/event tagging, and automatic regex masking of API keys and passwords.

---

## Project Structure

```
JARVIS/
├── app/
│   ├── core/                  # Lifecycle, DI container, brain, context, router
│   ├── config/                # Pydantic v2 typed configuration hierarchy
│   ├── logging/               # Structured JSON/console logging & credential redactor
│   ├── database/              # SQLite connection, schema migrations & repositories
│   ├── security/              # Permission tiers, policy engine & audit logger
│   ├── tools/                 # BaseTool interface, ToolRegistry & builtin tools (77 tools)
│   ├── ai/                    # Provider-agnostic LLM interface & providers
│   ├── voice/                 # Voice & wake-word detection interfaces
│   ├── memory/                # Vector & associative memory engine
│   ├── automation/            # Task automation, reminders & scheduling
│   ├── developer/             # Developer coding agent, workspaces, Git & terminals
│   ├── vision/                # Screen analysis, OCR, visual traceback diagnostics
│   ├── plugins/               # PluginManager, lifecycle, sandbox SDK, EventBus
│   ├── integrations/          # Media, GitHub, Email, Calendar, SmartHome, Companion
│   ├── notifications/         # Windows toast notifications
│   ├── system/                # Windows OS integration
│   └── ui/                    # PySide6 desktop shell, HUD window, and system tray
│
├── plugins/                   # Discoverable user plugins (e.g. system_summary)
├── skills/                    # Discoverable user skills
├── tests/                     # Automated pytest suite (294 test scenarios)
├── scripts/                   # run.bat and test.bat Windows launchers
├── docs/                      # Technical architecture, security, and developer guides
├── .env.example               # Environment variables template
├── pyproject.toml             # Project metadata and dependencies
└── main.py                    # Application entry point
```

---

## Quickstart

### Prerequisites
- Windows 10/11 (x64)
- Python 3.12 or newer

### Installation

1. **Clone the repository:**
   ```powershell
   git clone <repo-url>
   cd JARVIS-upgraded
   ```

2. **Install dependencies:**
   ```powershell
   pip install PySide6 pydantic pydantic-settings python-dotenv pytest
   ```

3. **Configure environment:**
   ```powershell
   copy .env.example .env
   ```

### Running JARVIS

- **Launch Desktop Application:**
  ```powershell
  python main.py
  # Or use the convenience script:
  .\scripts\run.bat
  ```

- **Launch with Main Window Visible Immediately:**
  ```powershell
  python main.py --show
  ```

- **Run in Headless Background Mode:**
  ```powershell
  python main.py --headless
  ```

- **Run Self-Diagnostics & Health Check:**
  ```powershell
  python main.py --diagnostics
  ```

---

## Running Automated Tests

Run the full pytest suite:

```powershell
python -m pytest tests/ -v
# Or use the test script:
.\scripts\test.bat
```

All 314 tests across configuration, logging, database repositories, security, tools (79 built-in skills), lifecycle, PySide6 tray/UI, centralized AI command processing, voice interaction pipelines, memory, automations, developer coding agent, screen vision, plugins/integrations, and Phase 15 security hardening & end-to-end user flows will execute.

---

## Documentation

- [Security Threat Model & Vector Analysis (Phase 15)](docs/SECURITY_THREAT_MODEL.md)
- [Production Operations & Deployment Guide (Phase 15)](docs/PRODUCTION_GUIDE.md)
- [Third-Party Software Notices & Licenses](THIRD_PARTY_LICENSES.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Plugin & Integration Architecture](docs/PLUGIN_ARCHITECTURE.md)
- [Vision & Screen Understanding](docs/VISION_ARCHITECTURE.md)
- [Developer Coding Agent Architecture](docs/DEVELOPER_ARCHITECTURE.md)
- [Automation & Scheduling Architecture](docs/AUTOMATION_ARCHITECTURE.md)
- [Memory & Personalization Architecture](docs/MEMORY_ARCHITECTURE.md)
- [Browser Automation & Web Intelligence](docs/BROWSER_AUTOMATION.md)
- [Windows Operations & Controls](docs/WINDOWS_OPERATIONS.md)
- [AI Reasoning & Command Routing Layer](docs/AI_ARCHITECTURE.md)
- [Voice Interaction Subsystem](docs/VOICE_ARCHITECTURE.md)
- [Security Model & Permissions](docs/SECURITY.md)
- [Adding New Skills / Tools](docs/SKILLS_GUIDE.md)
- [Adding AI Providers](docs/AI_PROVIDERS_GUIDE.md)
- [Developer Guide & Windows Setup](docs/DEVELOPMENT.md)
