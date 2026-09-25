# JARVIS Developer & Setup Guide

## 1. Environment Setup

### Recommended Setup
- OS: Windows 10/11 64-bit
- Python: 3.12+ (standard official CPython recommended)
- Shell: PowerShell 7+ or Windows Terminal

### Virtual Environment Creation
```powershell
# From project root:
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install core and development dependencies:
pip install -e ".[dev]"
```

---

## 2. Running During Development

### Diagnostic Mode
Run startup self-tests and verify all services without opening any GUI:
```powershell
python main.py --diagnostics
```

### Desktop Mode with GUI Visible
Normally, JARVIS starts minimized in the Windows system tray. To launch with the main window visible immediately:
```powershell
python main.py --show
```

### Background Headless Mode
To run JARVIS purely as a background console service (e.g. for remote or server setups):
```powershell
python main.py --headless
```

---

## 3. Running Automated Tests

Run the full pytest suite:
```powershell
python -m pytest tests/ -v
```

Run specific test modules:
```powershell
python -m pytest tests/test_security.py -v
python -m pytest tests/test_tools.py -v
python -m pytest tests/test_tray_ui.py -v
```

---

## 4. Windows Auto-Start Architecture

To prepare for automatic startup when Windows boots:
- Windows Registry key: `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`
- Value Name: `JARVIS`
- Value Data: `"<path-to-pythonw.exe>" "<path-to-main.py>"`
- Using `pythonw.exe` ensures no black console window pops up when Windows boots into user login.

---

## 5. Code Style & Standards

- **Type Annotations**: All public classes, functions, and methods must have strict type hints.
- **Pydantic Validation**: All configuration and tool inputs must inherit from `pydantic.BaseModel`.
- **Security First**: Never add unrestricted shell commands or bypass the `SecurityManager`.
- **Structured Logging**: Always use `get_logger(__name__)` and provide an explicit `event="..."` tag.
