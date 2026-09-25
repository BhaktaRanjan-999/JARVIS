# JARVIS - Windows Desktop AI Assistant

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![UI](https://img.shields.io/badge/desktop_ui-PySide6-41CD52.svg)](https://www.qt.io/qt-for-python)
[![Database](https://img.shields.io/badge/database-SQLite_WAL-003B57.svg)](https://www.sqlite.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

JARVIS is a modular, production-quality personal AI assistant designed specifically for the Windows desktop ecosystem.

---

## Key Highlights

- **Windows System Tray Resident**: Stays active in the background. Closing the desktop interface minimizes to the tray without interrupting ongoing operations.
- **Explicit Lifecycle State Machine**: Deterministic startup sequence (`Configuration -> Logging -> Database -> Security -> Services -> UI -> Wake-Word -> READY`) with fault tolerance and graceful degradation.
- **Multi-Tiered Security Model**: Five distinct permission tiers (`READ`, `SAFE_EXECUTE`, `CONFIRM_REQUIRED`, `SENSITIVE`, `ADMIN`) with audit logging. Elevated actions require explicit user confirmation; `ADMIN` actions are blocked by default.
- **Provider-Agnostic AI Layer**: Abstracted LLM integration allowing instant swapping between OpenAI, Google Gemini, Anthropic, local models (Ollama), or offline mock providers.
- **Extensible Skill & Tool Architecture**: Strongly-typed tool interfaces using Pydantic schemas, safe error boundary containment, and automatic LLM function definition generation.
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
│   ├── tools/                 # BaseTool interface, ToolRegistry & builtin tools
│   ├── ai/                    # Provider-agnostic LLM interface & providers
│   ├── voice/                 # Voice & wake-word detection interfaces
│   ├── automation/            # Task automation & scheduling (placeholder)
│   ├── memory/                # Vector & associative memory (placeholder)
│   ├── notifications/         # Windows toast notifications (placeholder)
│   ├── system/                # Windows OS integration (placeholder)
│   └── ui/                    # PySide6 desktop shell, HUD window, and system tray
│
├── tests/                     # Automated pytest suite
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

All 28 tests across configuration, logging, database repositories, security, tools, lifecycle, and PySide6 tray/UI will execute.

---

## Documentation

- [Architecture Overview](docs/ARCHITECTURE.md)
- [Security Model & Permissions](docs/SECURITY.md)
- [Adding New Skills / Tools](docs/SKILLS_GUIDE.md)
- [Adding AI Providers](docs/AI_PROVIDERS_GUIDE.md)
- [Developer Guide & Windows Setup](docs/DEVELOPMENT.md)
