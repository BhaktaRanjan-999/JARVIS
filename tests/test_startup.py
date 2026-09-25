"""Unit tests for Windows auto-startup configuration and registry manager."""

from pathlib import Path
import sys
from unittest.mock import MagicMock
import pytest

from app.system.startup import WindowsStartupManager, REG_RUN_PATH


def test_startup_command_formatting():
    """Verify launch command is properly quoted for Windows paths with spaces."""
    script_path = Path(r"C:\Program Files\JARVIS\main.py")
    mgr = WindowsStartupManager(app_name="JARVIS-TEST", script_path=script_path)
    cmd = mgr.get_launch_command(extra_args="--minimized")

    assert cmd.endswith(f'"{script_path}" --minimized')
    assert cmd.startswith('"')


def test_startup_manager_mocked_registry(monkeypatch):
    """Verify enable, is_enabled, disable, and toggle methods using mocked winreg."""
    registry_store = {}

    class MockKey:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc_val, exc_tb):
            pass

    mock_winreg = MagicMock()
    mock_winreg.HKEY_CURRENT_USER = "HKCU"
    mock_winreg.KEY_READ = 1
    mock_winreg.KEY_SET_VALUE = 2
    mock_winreg.REG_SZ = 1

    def mock_open_key(root, path, reserved, access):
        return MockKey()

    def mock_query_value(key, name):
        if name in registry_store:
            return registry_store[name], mock_winreg.REG_SZ
        raise FileNotFoundError(f"Key {name} not found")

    def mock_set_value(key, name, reserved, val_type, value):
        registry_store[name] = value

    def mock_delete_value(key, name):
        if name in registry_store:
            del registry_store[name]
        else:
            raise FileNotFoundError(f"Key {name} not found")

    mock_winreg.OpenKey = mock_open_key
    mock_winreg.QueryValueEx = mock_query_value
    mock_winreg.SetValueEx = mock_set_value
    mock_winreg.DeleteValue = mock_delete_value

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "winreg", mock_winreg)

    mgr = WindowsStartupManager(app_name="JARVIS_MOCK_TEST")

    # Initial state should be disabled
    assert mgr.is_startup_enabled() is False
    assert mgr.get_startup_command() is None

    # Enable startup
    assert mgr.enable_startup("--minimized") is True
    assert mgr.is_startup_enabled() is True
    assert "--minimized" in mgr.get_startup_command()

    # Disable startup
    assert mgr.disable_startup() is True
    assert mgr.is_startup_enabled() is False

    # Toggle startup (disabled -> enabled)
    new_state = mgr.toggle_startup()
    assert new_state is True
    assert mgr.is_startup_enabled() is True

    # Toggle startup (enabled -> disabled)
    new_state = mgr.toggle_startup()
    assert new_state is False
    assert mgr.is_startup_enabled() is False
