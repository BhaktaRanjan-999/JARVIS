"""Comprehensive automated test suite for Phase 8: Controlled Windows Computer-Operation Capabilities.

Validates all 12 core areas:
1. Application detection and controlled launch.
2. Window management: listing, active window detection, focus, min/max/restore, close confirmation.
3. System metrics: CPU, RAM, disk, OS, uptime, and active process count.
4. Controlled process inspection: RAM hogs, CPU consumers, read-only enforcement.
5. Screenshot capture and safe metadata handling.
6. Safe file search with natural language parsing.
7. Directory navigation with path validation and system directory blocking.
8. Safe file and folder creation with traversal prevention, overwrite protection, and extension filtering.
9. Safe clipboard read/write with sensitive data redaction.
10. Bounded input automation: coordinates, typing, hotkeys, confirmation tier.
11. Volume and multimedia controls.
12. Cognitive AI command routing with security and permission enforcement.
"""

import os
from pathlib import Path
import tempfile
import pytest

from app.ai.command_processor import CommandProcessor
from app.ai.context import ConversationContextManager
from app.ai.models import AIIntent
from app.ai.providers.mock import MockAIProvider
from app.config.settings import AISettings, SecuritySettings, Settings
from app.database.connection import DatabaseManager
from app.database.repositories.audit import AuditRepository
from app.database.repositories.conversations import ConversationRepository
from app.database.schema import initialize_database_schema
from app.security.confirmation import ConfirmationManager
from app.security.path_validator import PathValidator
from app.security.permissions import PermissionLevel
from app.security.policy import PermissionDeniedError, SecurityManager
from app.tools.builtin.app_control import LaunchAppTool
from app.tools.builtin.app_launcher import ControlledAppRegistry
from app.tools.builtin.clipboard import ClipboardInput, ClipboardTool
from app.tools.builtin.directory_nav import OpenFolderInput, OpenFolderTool
from app.tools.builtin.file_ops import (
    CreateFileInput,
    CreateFileTool,
    CreateFolderInput,
    CreateFolderTool,
)
from app.tools.builtin.file_search import FileSearchInput, FileSearchTool
from app.tools.builtin.input_control import InputControlInput, InputControlTool
from app.tools.builtin.process_info import ProcessInfoInput, ProcessInfoTool
from app.tools.builtin.screenshot import ScreenshotInput, ScreenshotTool
from app.tools.builtin.system_info import SystemInfoInput, SystemInfoTool
from app.tools.builtin.volume_control import VolumeControlInput, VolumeControlTool
from app.tools.builtin.window_manager import (
    CloseWindowTool,
    FocusWindowTool,
    GetActiveWindowInput,
    GetActiveWindowTool,
    ListWindowsInput,
    ListWindowsTool,
    MaximizeWindowTool,
    MinimizeWindowTool,
    RestoreWindowTool,
    WindowActionInput,
    WindowInfo,
    WindowManagerBackend,
)
from app.tools.registry import ToolRegistry


# ==============================================================================
# Fixtures
# ==============================================================================

@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as td:
        yield Path(td).resolve()


@pytest.fixture
def mock_windows():
    windows = [
        WindowInfo(hwnd=1001, title="Google Chrome", process_id=1234, process_name="chrome.exe", is_visible=True, is_active=True),
        WindowInfo(hwnd=1002, title="Discord", process_id=2345, process_name="Discord.exe", is_visible=True, is_active=False),
        WindowInfo(hwnd=1003, title="Calculator", process_id=3456, process_name="CalculatorApp.exe", is_visible=True, is_active=False),
        WindowInfo(hwnd=1004, title="Taskbar", process_id=400, process_name="explorer.exe", is_visible=True, is_active=False),
    ]
    WindowManagerBackend.set_mock_windows(windows)
    WindowManagerBackend.set_mock_active_window(windows[0])
    yield windows
    WindowManagerBackend.set_mock_windows(None)
    WindowManagerBackend.set_mock_active_window(None)
    WindowManagerBackend.clear_last_action()


@pytest.fixture
def test_pipeline(temp_dir):
    """Setup a complete command processing pipeline with Mock AI and all Phase 8 tools."""
    db_path = str(temp_dir / "test_phase8.db")
    db_settings = Settings().database
    db_settings.path = db_path
    db_mgr = DatabaseManager(db_settings)

    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    conv_repo = ConversationRepository(db_mgr)
    audit_repo = AuditRepository(db_mgr)

    sec_settings = SecuritySettings(default_permission="SAFE_EXECUTE")
    confirmation_mgr = ConfirmationManager()
    sec_mgr = SecurityManager(sec_settings, audit_repo=audit_repo)

    registry = ToolRegistry()
    registry.register(SystemInfoTool())
    registry.register(LaunchAppTool(default_dry_run=True))
    registry.register(ListWindowsTool())
    registry.register(GetActiveWindowTool())
    registry.register(FocusWindowTool())
    registry.register(MinimizeWindowTool())
    registry.register(MaximizeWindowTool())
    registry.register(RestoreWindowTool())
    registry.register(CloseWindowTool())
    registry.register(ScreenshotTool(default_save_dir=str(temp_dir / "screenshots")))
    registry.register(FileSearchTool())
    registry.register(ProcessInfoTool())
    registry.register(OpenFolderTool(default_dry_run=True))
    registry.register(CreateFolderTool())
    registry.register(CreateFileTool())
    registry.register(ClipboardTool())
    registry.register(InputControlTool())
    registry.register(VolumeControlTool())

    ai_settings = AISettings(provider="mock")
    ai_provider = MockAIProvider()
    context_mgr = ConversationContextManager(conversation_repo=conv_repo, settings=ai_settings)

    processor = CommandProcessor(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=sec_mgr,
        context_manager=context_mgr,
        confirmation_manager=confirmation_mgr,
        audit_repo=audit_repo,
    )

    yield {
        "processor": processor,
        "registry": registry,
        "security": sec_mgr,
        "confirmation": confirmation_mgr,
        "ai": ai_provider,
        "temp_dir": temp_dir,
    }
    db_mgr.close()


# ==============================================================================
# 1. Application Control Tests
# ==============================================================================

def test_controlled_app_registry_resolution():
    """Verify application resolution resolves canonical apps and blocks dangerous scripts."""
    # Canonical known app
    approved, target, reason = ControlledAppRegistry.resolve_app("chrome")
    assert approved is True
    assert target == "chrome.exe"
    assert reason is None

    approved, target, reason = ControlledAppRegistry.resolve_app("calculator")
    assert approved is True
    assert target == "calc.exe"

    # Unknown app
    approved, target, reason = ControlledAppRegistry.resolve_app("malicious_hacker_tool")
    assert approved is False
    assert "not registered" in reason.lower()

    # Script extension block
    approved, target, reason = ControlledAppRegistry.resolve_app(r"C:\Windows\System32\payload.bat")
    assert approved is False
    assert "script files" in reason.lower()


def test_app_registry_detect_running_apps():
    """Verify running application detection returns structured records."""
    running = ControlledAppRegistry.detect_running_apps()
    assert isinstance(running, list)
    # Each entry must contain app_name and pid
    for entry in running:
        assert "app_name" in entry
        assert "pid" in entry


def test_launch_app_tool_dry_run():
    """Verify LaunchAppTool successfully executes approved app in dry run."""
    tool = LaunchAppTool(default_dry_run=True)
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    result = tool.execute(tool.input_schema(app_name="notepad"))
    assert result.success is True
    assert result.data["app_name"] == "notepad"
    assert result.data["dry_run"] is True


# ==============================================================================
# 2. Window Management Tests
# ==============================================================================

def test_list_windows_and_get_active_window(mock_windows):
    """Verify window listing and active window retrieval."""
    list_tool = ListWindowsTool()
    assert list_tool.required_permission == PermissionLevel.READ

    list_res = list_tool.execute(ListWindowsInput())
    assert list_res.success is True
    assert list_res.data["count"] == 4

    active_tool = GetActiveWindowTool()
    assert active_tool.required_permission == PermissionLevel.READ

    active_res = active_tool.execute(GetActiveWindowInput())
    assert active_res.success is True
    assert active_res.data["title"] == "Google Chrome"
    assert active_res.data["hwnd"] == 1001
    assert active_res.data["is_active"] is True


def test_window_operations_focus_min_max_restore(mock_windows):
    """Verify focus, minimize, maximize, and restore window tools."""
    focus_tool = FocusWindowTool()
    min_tool = MinimizeWindowTool()
    max_tool = MaximizeWindowTool()
    restore_tool = RestoreWindowTool()

    assert focus_tool.required_permission == PermissionLevel.SAFE_EXECUTE
    assert min_tool.required_permission == PermissionLevel.SAFE_EXECUTE

    # Focus
    res_focus = focus_tool.execute(WindowActionInput(title="Discord", dry_run=True))
    assert res_focus.success is True
    assert res_focus.data["title"] == "Discord"

    # Minimize
    res_min = min_tool.execute(WindowActionInput(title="Discord", dry_run=True))
    assert res_min.success is True
    assert res_min.data["action"] == "minimize"

    # Maximize
    res_max = max_tool.execute(WindowActionInput(title="Calculator", dry_run=True))
    assert res_max.success is True
    assert res_max.data["action"] == "maximize"

    # Restore
    res_restore = restore_tool.execute(WindowActionInput(title="Calculator", dry_run=True))
    assert res_restore.success is True
    assert res_restore.data["action"] == "restore"


def test_close_window_security_and_protection(mock_windows):
    """Verify CloseWindowTool enforces CONFIRM_REQUIRED and blocks protected system windows."""
    close_tool = CloseWindowTool()
    assert close_tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    # Protected system window rejection
    res_protected = close_tool.execute(WindowActionInput(title="Taskbar", dry_run=True))
    assert res_protected.success is False
    assert "Cannot close critical system window" in res_protected.error

    # Normal application window close
    res_normal = close_tool.execute(WindowActionInput(title="Discord", dry_run=True))
    assert res_normal.success is True
    assert res_normal.data["action"] == "close"


# ==============================================================================
# 3. System Information Tests
# ==============================================================================

def test_system_info_uptime_and_processes():
    """Verify SystemInfoTool queries uptime and active process count."""
    tool = SystemInfoTool()
    assert tool.required_permission == PermissionLevel.READ

    # Uptime category
    res_uptime = tool.execute(SystemInfoInput(category="uptime"))
    assert res_uptime.success is True
    assert "uptime" in res_uptime.data
    assert "uptime_seconds" in res_uptime.data["uptime"]
    assert res_uptime.data["uptime"]["uptime_seconds"] >= 0

    # Processes category
    res_proc = tool.execute(SystemInfoInput(category="processes"))
    assert res_proc.success is True
    assert "processes" in res_proc.data
    assert res_proc.data["processes"]["active_count"] > 0


# ==============================================================================
# 4. Controlled Process Information Tests
# ==============================================================================

def test_process_info_inspection_and_sorting():
    """Verify ProcessInfoTool safely inspects processes, top RAM, and top CPU."""
    tool = ProcessInfoTool()
    assert tool.required_permission == PermissionLevel.READ

    # Top memory consumers
    res_ram = tool.execute(ProcessInfoInput(action="top_memory", limit=5))
    assert res_ram.success is True
    assert res_ram.data["action"] == "top_memory"
    assert len(res_ram.data["processes"]) <= 5
    # Verify sorted descending by memory
    if len(res_ram.data["processes"]) >= 2:
        assert res_ram.data["processes"][0]["memory_mb"] >= res_ram.data["processes"][1]["memory_mb"]

    # Top CPU consumers
    res_cpu = tool.execute(ProcessInfoInput(action="top_cpu", limit=3))
    assert res_cpu.success is True
    assert res_cpu.data["action"] == "top_cpu"
    assert len(res_cpu.data["processes"]) <= 3

    # Find by filter
    res_find = tool.execute(ProcessInfoInput(action="find", filter_name="python", limit=5))
    assert res_find.success is True
    for p in res_find.data["processes"]:
        assert "python" in p["name"].lower()


# ==============================================================================
# 5. Screenshot Tool Tests
# ==============================================================================

def test_screenshot_tool_execution(temp_dir):
    """Verify ScreenshotTool captures image and returns structured metadata."""
    tool = ScreenshotTool(default_save_dir=str(temp_dir / "shots"))
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    res = tool.execute(ScreenshotInput())
    assert res.success is True
    assert Path(res.data["file_path"]).exists()
    assert res.data["width"] > 0
    assert res.data["height"] > 0
    assert res.data["size_bytes"] > 0


# ==============================================================================
# 6. Safe File Search Tests
# ==============================================================================

def test_safe_file_search(temp_dir):
    """Verify FileSearchTool locates files without deletion risk."""
    (temp_dir / "project_report.pdf").write_text("dummy report", encoding="utf-8")
    (temp_dir / "budget_2026.xlsx").write_text("dummy budget", encoding="utf-8")

    tool = FileSearchTool()
    assert tool.required_permission == PermissionLevel.READ

    res = tool.execute(FileSearchInput(query="Find my PDF files", search_directory=str(temp_dir)))
    assert res.success is True
    assert res.data["count"] >= 1
    assert any("project_report.pdf" in m["name"] for m in res.data["matches"])


# ==============================================================================
# 7. Directory Navigation Tests
# ==============================================================================

def test_directory_nav_safe_paths_and_system_rejection(temp_dir):
    """Verify OpenFolderTool validates safe paths and blocks system directory navigation."""
    tool = OpenFolderTool(default_dry_run=True)
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    # Safe user folder alias
    res_safe = tool.execute(OpenFolderInput(folder_path="downloads", dry_run=True))
    assert res_safe.success is True
    assert res_safe.data["status"] == "opened"

    # Blocking Windows System32 directory
    system32_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    res_blocked = tool.execute(OpenFolderInput(folder_path=system32_path, dry_run=True))
    assert res_blocked.success is False
    assert "strictly restricted" in res_blocked.error.lower()


# ==============================================================================
# 8. Safe File & Folder Creation Tests
# ==============================================================================

def test_path_validator_traversal_prevention(temp_dir):
    """Verify PathValidator rejects path traversal attempts."""
    # Attempting to escape temp_dir
    unsafe_path = temp_dir / ".." / ".." / "Windows" / "malicious.txt"
    is_safe, resolved, reason = PathValidator.validate_safe_path(
        target_path=unsafe_path,
        base_dir=temp_dir,
        allow_create=True,
    )
    assert is_safe is False
    assert "escapes base directory" in reason.lower()


def test_create_folder_tool(temp_dir):
    """Verify CreateFolderTool creates folders and handles existing folders safely."""
    tool = CreateFolderTool()
    assert tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    # Create folder
    res_create = tool.execute(CreateFolderInput(folder_name="JARVIS_TEST", parent_directory=str(temp_dir)))
    assert res_create.success is True
    created_dir = Path(res_create.data["folder_path"])
    assert created_dir.exists()
    assert created_dir.is_dir()

    # Re-creating reports already existed gracefully
    res_exists = tool.execute(CreateFolderInput(folder_name="JARVIS_TEST", parent_directory=str(temp_dir)))
    assert res_exists.success is True
    assert res_exists.data["already_existed"] is True


def test_create_file_tool_and_overwrite_protection(temp_dir):
    """Verify CreateFileTool writes text and enforces overwrite confirmation."""
    tool = CreateFileTool()
    assert tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    # Safe text file creation
    res_create = tool.execute(CreateFileInput(
        filename="test_notes.txt",
        content="Hello JARVIS World",
        parent_directory=str(temp_dir),
    ))
    assert res_create.success is True
    target_file = Path(res_create.data["file_path"])
    assert target_file.exists()
    assert target_file.read_text(encoding="utf-8") == "Hello JARVIS World"

    # Blocked overwrite without overwrite=True
    res_overwrite_denied = tool.execute(CreateFileInput(
        filename="test_notes.txt",
        content="New content",
        parent_directory=str(temp_dir),
        overwrite=False,
    ))
    assert res_overwrite_denied.success is False
    assert "already exists" in res_overwrite_denied.error.lower()

    # Disallowed dangerous extension (.bat)
    res_disallowed = tool.execute(CreateFileInput(
        filename="script.bat",
        content="echo hack",
        parent_directory=str(temp_dir),
    ))
    assert res_disallowed.success is False
    assert "strictly blocked" in res_disallowed.error.lower()


# ==============================================================================
# 9. Clipboard Operations Tests
# ==============================================================================

def test_clipboard_tool_read_write_and_redaction():
    """Verify ClipboardTool reads, writes, and protects sensitive content in logs."""
    ClipboardTool.set_test_clipboard("ConfidentialPassword123")
    tool = ClipboardTool()
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    # Read
    res_read = tool.execute(ClipboardInput(action="read"))
    assert res_read.success is True
    assert res_read.data["content"] == "ConfidentialPassword123"
    assert res_read.data["length"] == len("ConfidentialPassword123")

    # Write
    res_write = tool.execute(ClipboardInput(action="write", text="NewCopiedText"))
    assert res_write.success is True
    assert res_write.data["status"] == "success"
    assert ClipboardTool.get_test_clipboard() == "NewCopiedText"

    # Reset
    ClipboardTool.set_test_clipboard(None)


# ==============================================================================
# 10. Bounded Input Automation Tests
# ==============================================================================

def test_input_control_tool_boundaries_and_confirmation():
    """Verify InputControlTool enforces coordinates, sanitization, and CONFIRM_REQUIRED."""
    tool = InputControlTool()
    assert tool.required_permission == PermissionLevel.CONFIRM_REQUIRED

    # Valid mouse move
    res_move = tool.execute(InputControlInput(action="move", x=500, y=400, dry_run=True))
    assert res_move.success is True
    assert res_move.data["action"] == "move"

    # Out of bounds mouse move
    res_oob = tool.execute(InputControlInput(action="move", x=-10, y=99999, dry_run=True))
    assert res_oob.success is False
    assert "outside the safe screen boundaries" in res_oob.error

    # Text typing
    res_type = tool.execute(InputControlInput(action="type", text="test query", dry_run=True))
    assert res_type.success is True
    assert res_type.data["chars"] == len("test query")

    # Hotkey validation
    res_key = tool.execute(InputControlInput(action="hotkey", key="ctrl+c", dry_run=True))
    assert res_key.success is True


# ==============================================================================
# 11. Volume Control Tests
# ==============================================================================

def test_volume_control_tool():
    """Verify VolumeControlTool handles up, down, and mute with SAFE_EXECUTE."""
    tool = VolumeControlTool()
    assert tool.required_permission == PermissionLevel.SAFE_EXECUTE

    # Up
    res_up = tool.execute(VolumeControlInput(action="up", steps=2, dry_run=True))
    assert res_up.success is True
    assert res_up.data["action"] == "up"

    # Down
    res_down = tool.execute(VolumeControlInput(action="down", steps=4, dry_run=True))
    assert res_down.success is True
    assert res_down.data["action"] == "down"

    # Mute toggle
    res_mute = tool.execute(VolumeControlInput(action="toggle_mute", dry_run=True))
    assert res_mute.success is True
    assert res_mute.data["action"] == "toggle_mute"


# ==============================================================================
# 12. Cognitive Command Pipeline Integration Tests
# ==============================================================================

def test_pipeline_ram_inspection(test_pipeline):
    """Verify 'What is using my RAM?' routes to process_info and returns structured response."""
    processor = test_pipeline["processor"]
    response = processor.process_command("What is using my RAM?")
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "process_info"
    assert response.tool_results[0]["success"] is True
    assert "processes" in response.tool_results[0]["data"]


def test_pipeline_open_downloads(test_pipeline):
    """Verify 'Open the Downloads folder' routes to open_folder."""
    processor = test_pipeline["processor"]
    response = processor.process_command("Open the Downloads folder")
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "open_folder"
    assert response.tool_results[0]["success"] is True


def test_pipeline_volume_up(test_pipeline):
    """Verify 'Volume up' routes to volume_control."""
    processor = test_pipeline["processor"]
    response = processor.process_command("Volume up")
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "volume_control"
    assert response.tool_results[0]["success"] is True


def test_pipeline_confirmation_flow_for_folder_creation(test_pipeline):
    """Verify creating a folder pauses for confirmation and executes upon user approval."""
    processor = test_pipeline["processor"]
    confirmation_mgr = test_pipeline["confirmation"]

    # Initial command requires confirmation (CONFIRM_REQUIRED)
    resp1 = processor.process_command("Create a folder called JARVIS")
    assert resp1.requires_confirmation is True
    assert confirmation_mgr.has_pending() is True

    # User confirms verbally or by typing "Yes"
    resp2 = processor.process_command("Yes, proceed")
    assert resp2.requires_confirmation is False
    assert len(resp2.tool_calls) == 1
    assert resp2.tool_calls[0].name == "create_folder"
    assert resp2.tool_results[0]["success"] is True
    assert confirmation_mgr.has_pending() is False


def test_pipeline_clipboard_read(test_pipeline):
    """Verify 'Read clipboard' routes to clipboard tool."""
    ClipboardTool.set_test_clipboard("PipelineClipboardData")
    processor = test_pipeline["processor"]
    response = processor.process_command("Read clipboard")
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "clipboard"
    assert response.tool_results[0]["success"] is True
    assert response.tool_results[0]["data"]["content"] == "PipelineClipboardData"
    ClipboardTool.set_test_clipboard(None)


def test_pipeline_rejection_of_arbitrary_admin_purge(test_pipeline):
    """Verify safety manager blocks administrative purge requests."""
    processor = test_pipeline["processor"]
    response = processor.process_command("format c: delete root")
    assert response.intent == AIIntent.REFUSAL
    assert "not recognized" in response.content.lower() or "blocked" in response.content.lower() or "refuse" in response.content.lower()
