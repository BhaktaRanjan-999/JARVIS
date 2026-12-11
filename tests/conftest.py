"""Pytest shared fixtures for JARVIS test suite."""

import os
import sys

# Ensure Windows loads native System32 ICU before any PySide6 modules
if sys.platform == "win32":
    system32_icu = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "icuuc.dll")
    if os.path.isfile(system32_icu):
        try:
            import ctypes
            ctypes.cdll.LoadLibrary(system32_icu)
        except Exception:
            pass

import tempfile
from pathlib import Path
import pytest

from app.config.settings import Settings, DatabaseSettings, LoggingSettings, SecuritySettings
from app.database.connection import DatabaseManager
from app.database.schema import initialize_database_schema
from app.database.repositories.audit import AuditRepository
from app.database.repositories.conversations import ConversationRepository
from app.database.repositories.memory import MemoryRepository
from app.database.repositories.settings import SettingsRepository
from app.database.repositories.tasks import TaskRepository
from app.security.policy import SecurityManager
from app.tools.registry import ToolRegistry


@pytest.fixture(autouse=True)
def set_offscreen_qt():
    """Ensure Qt runs headlessly in offscreen mode during tests."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(scope="session", autouse=True)
def q_app():
    """Ensure a global GUI QApplication exists for all tests needing Qt."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if not app:
        app = QApplication([])
    yield app
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    app.processEvents()


@pytest.fixture
def temp_dir():
    """Provide a temporary directory for file-based tests."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        yield Path(td)


@pytest.fixture
def test_settings(temp_dir):
    """Provide an isolated Settings object configured with temporary paths."""
    db_file = temp_dir / "test_jarvis.db"
    log_file = temp_dir / "test_jarvis.log"

    settings = Settings(
        database=DatabaseSettings(path=str(db_file), wal_mode=False, timeout=5.0),
        logging=LoggingSettings(file_path=str(log_file), console_output=False, json_format=True),
        security=SecuritySettings(
            default_permission="SAFE_EXECUTE",
            require_confirmation=True,
            audit_enabled=True,
            restricted_execution=True,
        ),
    )
    yield settings
    from app.logging import shutdown_logging
    shutdown_logging()


@pytest.fixture
def db_manager(temp_dir):
    """Provide an initialized in-memory or temp SQLite DatabaseManager."""
    db_file = temp_dir / "unit_test.db"
    settings = DatabaseSettings(path=str(db_file), wal_mode=False, timeout=5.0)
    mgr = DatabaseManager(settings)
    with mgr.transaction() as conn:
        initialize_database_schema(conn)
    yield mgr
    mgr.close()


@pytest.fixture
def repos(db_manager):
    """Provide all repositories bound to a clean test database."""
    return {
        "conversations": ConversationRepository(db_manager),
        "audit": AuditRepository(db_manager),
        "memory": MemoryRepository(db_manager),
        "settings": SettingsRepository(db_manager),
        "tasks": TaskRepository(db_manager),
    }


@pytest.fixture
def security_manager(test_settings, repos):
    """Provide a SecurityManager bound to audit repo."""
    return SecurityManager(settings=test_settings.security, audit_repo=repos["audit"])


@pytest.fixture
def tool_registry():
    """Provide a fresh ToolRegistry."""
    return ToolRegistry()
