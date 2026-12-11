"""Tests for Skill 3: Windows Window Management Tools."""

import pytest
from app.security.permissions import PermissionLevel
from app.tools.builtin.window_manager import (
    CloseWindowTool,
    FocusWindowTool,
    ListWindowsTool,
    MaximizeWindowTool,
    MinimizeWindowTool,
    RestoreWindowTool,
    WindowActionInput,
    WindowInfo,
    WindowManagerBackend,
)


@pytest.fixture(autouse=True)
def setup_mock_windows():
    """Setup deterministic mock desktop windows for testing."""
    mock_windows = [
        WindowInfo(
            hwnd=1001,
            title="Google Chrome - Work Tab",
            process_id=5001,
            process_name="chrome.exe",
            is_visible=True,
            is_minimized=False,
            is_maximized=False,
        ),
        WindowInfo(
            hwnd=1002,
            title="Discord - Friends",
            process_id=5002,
            process_name="Discord.exe",
            is_visible=True,
            is_minimized=True,
            is_maximized=False,
        ),
        WindowInfo(
            hwnd=1003,
            title="Calculator",
            process_id=5003,
            process_name="calc.exe",
            is_visible=False,
            is_minimized=False,
            is_maximized=False,
        ),
        WindowInfo(
            hwnd=9999,
            title="Program Manager",
            process_id=100,
            process_name="explorer.exe",
            is_visible=True,
            is_minimized=False,
            is_maximized=False,
        ),
    ]
    WindowManagerBackend.set_mock_windows(mock_windows)
    WindowManagerBackend.clear_last_action()
    yield
    WindowManagerBackend.set_mock_windows(None)
    WindowManagerBackend.clear_last_action()


def test_list_windows_tool():
    """Verify ListWindowsTool enumerates visible windows and filters by title."""
    tool = ListWindowsTool()
    assert tool.name == "list_windows"
    assert tool.required_permission == PermissionLevel.READ

    # List only visible windows (default)
    res = tool.run({"visible_only": True})
    assert res.success is True
    # 3 visible windows in mock setup (Chrome, Discord, Program Manager)
    assert res.data["count"] == 3

    # Filter by title
    res_filter = tool.run({"filter_title": "Discord", "visible_only": True})
    assert res_filter.success is True
    assert res_filter.data["count"] == 1
    assert res_filter.data["windows"][0]["title"] == "Discord - Friends"


def test_focus_window_tool():
    """Verify FocusWindowTool focuses targeted window by title or hwnd."""
    tool = FocusWindowTool()
    assert tool.name == "focus_window"
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    res = tool.run({"title": "Chrome", "dry_run": True})
    assert res.success is True
    assert res.data["hwnd"] == 1001
    assert res.data["action"] == "focus"
    assert WindowManagerBackend.get_last_action() == {"action": "focus", "hwnd": 1001, "dry_run": True}


def test_minimize_maximize_restore_tools():
    """Verify window geometry controls (minimize, maximize, restore)."""
    min_tool = MinimizeWindowTool()
    max_tool = MaximizeWindowTool()
    res_tool = RestoreWindowTool()

    # Minimize
    res1 = min_tool.run({"title": "Chrome", "dry_run": True})
    assert res1.success is True
    assert res1.data["action"] == "minimize"

    # Maximize
    res2 = max_tool.run({"title": "Chrome", "dry_run": True})
    assert res2.success is True
    assert res2.data["action"] == "maximize"

    # Restore
    res3 = res_tool.run({"title": "Chrome", "dry_run": True})
    assert res3.success is True
    assert res3.data["action"] == "restore"


def test_close_window_requires_confirmation_permission():
    """CRITICAL SECURITY TEST: Verify CloseWindowTool requires CONFIRM_REQUIRED tier."""
    tool = CloseWindowTool()
    assert tool.name == "close_window"
    assert tool.required_permission == PermissionLevel.CONFIRM_REQUIRED
    assert tool.required_permission.requires_confirmation() is True


def test_close_window_blocks_protected_system_windows():
    """Verify CloseWindowTool prevents closing critical system windows."""
    tool = CloseWindowTool()
    # Program Manager is in protected list
    res = tool.run({"title": "Program Manager", "dry_run": True})
    assert res.success is False
    assert "critical system window" in res.error.lower()


def test_close_window_success_on_normal_window():
    """Verify CloseWindowTool successfully executes on normal application window."""
    tool = CloseWindowTool()
    res = tool.run({"title": "Discord", "dry_run": True})
    assert res.success is True
    assert res.data["action"] == "close"
    assert res.data["hwnd"] == 1002


def test_window_not_found():
    """Verify graceful failure when target window does not exist."""
    tool = FocusWindowTool()
    res = tool.run({"title": "NonExistentAppWindow_99999", "dry_run": True})
    assert res.success is False
    assert "not found" in res.error.lower()
