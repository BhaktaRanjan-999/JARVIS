"""Regression tests verifying writable application data NEVER depends on the process working directory.

Tests path resolution, directory creation, database connection, logging, and full lifecycle
when current working directory is:
1. Application directory
2. Temporary directory
3. C:\\Windows\\System32
4. Another arbitrary directory
"""

import os
from pathlib import Path
import sys
import pytest

from app.config.loader import ensure_application_directories, get_settings, reset_settings
from app.config.paths import get_resource_dir, get_user_data_dir, resolve_data_path
from app.config.settings import DatabaseSettings, LoggingSettings, Settings
from app.core.lifecycle import ApplicationLifecycle, LifecycleState
from app.database.connection import DatabaseManager
from app.logging import shutdown_logging, setup_logging
from app.system.backup import BackupManager
from app.system.updater import UpdateManager


@pytest.fixture(autouse=True)
def preserve_cwd():
    """Ensure original working directory is always restored after each test."""
    original_cwd = os.getcwd()
    yield
    try:
        os.chdir(original_cwd)
    except Exception:
        pass


def get_test_directories(tmp_path: Path) -> list[Path]:
    """Return candidates for working directories to test."""
    app_dir = get_resource_dir()
    temp_dir = tmp_path / "test_temp_workdir"
    temp_dir.mkdir(parents=True, exist_ok=True)
    arbitrary_dir = tmp_path / "nested" / "deep" / "arbitrary_workdir"
    arbitrary_dir.mkdir(parents=True, exist_ok=True)

    dirs = [app_dir, temp_dir, arbitrary_dir]

    if sys.platform == "win32":
        sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        if sys32.exists() and sys32.is_dir():
            dirs.append(sys32)

    return dirs


def test_user_data_dir_resolution_across_working_directories(tmp_path):
    """Verify get_user_data_dir and resolve_data_path never use process working directory."""
    expected_data_root = get_user_data_dir()
    test_dirs = get_test_directories(tmp_path)

    for workdir in test_dirs:
        os.chdir(workdir)

        # 1. Authoritative user data root must never be the working directory
        actual_data_root = get_user_data_dir()
        assert actual_data_root == expected_data_root
        assert actual_data_root != (workdir / "data").resolve()
        assert actual_data_root != workdir.resolve()

        # 2. Relative data paths must resolve under user data root, NOT working directory
        resolved_db = resolve_data_path("data/jarvis.db")
        expected_db = (expected_data_root / "data" / "jarvis.db").resolve()
        assert resolved_db == expected_db
        assert resolved_db != (workdir / "data" / "jarvis.db").resolve()

        resolved_log = resolve_data_path("data/logs/jarvis.log")
        expected_log = (expected_data_root / "data" / "logs" / "jarvis.log").resolve()
        assert resolved_log == expected_log
        assert resolved_log != (workdir / "data" / "logs" / "jarvis.log").resolve()


def test_ensure_application_directories_does_not_create_system32_data(tmp_path):
    """Verify ensuring runtime directories when cwd is System32 never touches System32."""
    if sys.platform != "win32":
        pytest.skip("Windows-specific test")

    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if not sys32.exists():
        pytest.skip("System32 not found")

    system32_data = sys32 / "data"
    assert not system32_data.exists(), "C:\\Windows\\System32\\data must NOT exist prior to test"

    os.chdir(sys32)

    # Use isolated test data root for testing directory creation
    custom_data_root = tmp_path / "isolated_user_data"
    settings = Settings()

    ensure_application_directories(settings, base_dir=custom_data_root)

    # Verify System32\\data was NOT created
    assert not system32_data.exists(), "C:\\Windows\\System32\\data was incorrectly created!"

    # Verify directories were created in the target user data root
    assert (custom_data_root / "data").exists()
    assert (custom_data_root / "data" / "logs").exists()
    assert (custom_data_root / "data" / "downloads").exists()
    assert (custom_data_root / "data" / "screenshots").exists()
    assert (custom_data_root / "data" / "backups").exists()


def test_database_manager_in_system32(tmp_path):
    """Verify SQLite DatabaseManager resolves to user data directory when cwd is System32."""
    if sys.platform != "win32":
        pytest.skip("Windows-specific test")

    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if not sys32.exists():
        pytest.skip("System32 not found")

    os.chdir(sys32)

    custom_data_root = tmp_path / "isolated_user_data"
    settings = DatabaseSettings(path="data/test_jarvis.db")
    mgr = DatabaseManager(settings, base_dir=custom_data_root)

    expected_path = str((custom_data_root / "data" / "test_jarvis.db").resolve())
    assert mgr.db_path == expected_path
    assert not str(mgr.db_path).lower().startswith(str(sys32).lower())
    mgr.close()


def test_backup_and_update_managers_in_system32(tmp_path):
    """Verify BackupManager and UpdateManager use user data directory when cwd is System32."""
    if sys.platform != "win32":
        pytest.skip("Windows-specific test")

    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if not sys32.exists():
        pytest.skip("System32 not found")

    os.chdir(sys32)

    custom_data_root = tmp_path / "isolated_user_data"
    backup_mgr = BackupManager(base_dir=custom_data_root)
    assert backup_mgr.backup_dir == (custom_data_root / "data" / "backups").resolve()
    assert not str(backup_mgr.backup_dir).lower().startswith(str(sys32).lower())

    update_mgr = UpdateManager(base_dir=custom_data_root)
    assert update_mgr.update_dir == (custom_data_root / "data" / "updates").resolve()
    assert not str(update_mgr.update_dir).lower().startswith(str(sys32).lower())


def test_lifecycle_headless_startup_from_system32(tmp_path):
    """Verify ApplicationLifecycle successfully initializes when process cwd is System32."""
    if sys.platform != "win32":
        pytest.skip("Windows-specific test")

    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if not sys32.exists():
        pytest.skip("System32 not found")

    system32_data = sys32 / "data"

    os.chdir(sys32)

    custom_data = tmp_path / "lifecycle_user_data"
    settings = Settings(
        database=DatabaseSettings(path=str(custom_data / "data" / "test.db"), wal_mode=False, timeout=5.0),
        logging=LoggingSettings(file_path=str(custom_data / "data" / "logs" / "test.log"), console_output=False),
    )

    lifecycle = ApplicationLifecycle(settings)
    initialized = lifecycle.initialize(headless=True)
    try:
        assert initialized is True
        assert lifecycle.state == LifecycleState.READY
        assert not system32_data.exists(), "C:\\Windows\\System32\\data was created during lifecycle initialize!"
    finally:
        lifecycle.shutdown()
        shutdown_logging()
