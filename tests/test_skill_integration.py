"""End-to-end integration tests verifying AI ToolRouter with newly implemented Windows skills."""

import pytest
from app.ai.context import ConversationContextManager
from app.ai.models import AIIntent
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.config.settings import DatabaseSettings, SecuritySettings
from app.database.connection import DatabaseManager
from app.database.repositories.conversations import ConversationRepository
from app.database.schema import initialize_database_schema
from app.security.policy import SecurityManager
from app.tools.builtin import (
    CloseWindowTool,
    FileSearchTool,
    FocusWindowTool,
    LaunchAppTool,
    ListWindowsTool,
    MaximizeWindowTool,
    MinimizeWindowTool,
    RestoreWindowTool,
    ScreenshotTool,
    SystemInfoTool,
    WindowManagerBackend,
)
from app.tools.builtin.window_manager import WindowInfo
from app.tools.registry import ToolRegistry


@pytest.fixture
def integration_environment(tmp_path):
    """Set up a fully wired ToolRouter with MockAIProvider and all skills registered."""
    db_file = tmp_path / "jarvis_integration.db"
    db_mgr = DatabaseManager(DatabaseSettings(path=str(db_file), wal_mode=False, timeout=5.0))
    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    conv_repo = ConversationRepository(db_mgr)
    context_mgr = ConversationContextManager(conv_repo)

    registry = ToolRegistry()
    registry.register(SystemInfoTool())
    registry.register(LaunchAppTool(default_dry_run=True))
    registry.register(ListWindowsTool())
    registry.register(FocusWindowTool())
    registry.register(MinimizeWindowTool())
    registry.register(MaximizeWindowTool())
    registry.register(RestoreWindowTool())
    registry.register(CloseWindowTool())
    registry.register(ScreenshotTool(default_save_dir=str(tmp_path / "screenshots")))
    registry.register(FileSearchTool())

    sec_settings = SecuritySettings(
        default_permission="SAFE_EXECUTE",
        require_confirmation=False,
        restricted_execution=True,
    )
    security_mgr = SecurityManager(settings=sec_settings)
    ai_provider = MockAIProvider()

    router = ToolRouter(
        ai_provider=ai_provider,
        tool_registry=registry,
        security_manager=security_mgr,
        context_manager=context_mgr,
    )

    # Set up mock window manager state
    WindowManagerBackend.set_mock_windows([
        WindowInfo(hwnd=101, title="Google Chrome", is_visible=True),
        WindowInfo(hwnd=102, title="Discord", is_visible=True),
    ])

    yield router, tmp_path

    WindowManagerBackend.set_mock_windows(None)
    db_mgr.close()


def test_integration_open_app(integration_environment):
    """Verify 'Open Chrome' command routes through ToolRouter to LaunchAppTool."""
    router, _ = integration_environment
    result = router.route_command("Open Chrome")
    assert result.intent == AIIntent.TOOL_CALL
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "launch_app"
    assert len(result.tool_results) == 1
    assert result.tool_results[0]["success"] is True
    assert "chrome.exe" in result.tool_results[0]["data"]["target"].lower()


def test_integration_system_info(integration_environment):
    """Verify 'system status' routes through ToolRouter to SystemInfoTool."""
    router, _ = integration_environment
    result = router.route_command("system status")
    assert result.intent == AIIntent.TOOL_CALL
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "system_info"
    assert len(result.tool_results) == 1
    assert result.tool_results[0]["success"] is True
    assert "cpu" in result.tool_results[0]["data"]


def test_integration_list_windows(integration_environment):
    """Verify 'list windows' routes through ToolRouter to ListWindowsTool."""
    router, _ = integration_environment
    result = router.route_command("list windows")
    assert result.intent == AIIntent.TOOL_CALL
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "list_windows"
    assert len(result.tool_results) == 1
    assert result.tool_results[0]["success"] is True
    assert result.tool_results[0]["data"]["count"] == 2


def test_integration_take_screenshot(integration_environment):
    """Verify 'take screenshot' routes through ToolRouter to ScreenshotTool."""
    router, tmp_path = integration_environment
    result = router.route_command("take screenshot")
    assert result.intent == AIIntent.TOOL_CALL
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "take_screenshot"
    assert len(result.tool_results) == 1
    assert result.tool_results[0]["success"] is True
    assert "file_path" in result.tool_results[0]["data"]


def test_integration_file_search(integration_environment):
    """Verify 'find my PDF files' routes through ToolRouter to FileSearchTool."""
    router, tmp_path = integration_environment
    # Create a test PDF
    (tmp_path / "my_notes.pdf").write_text("dummy")

    result = router.route_command("find my PDF files")
    assert result.intent == AIIntent.TOOL_CALL
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "file_search"
    assert len(result.tool_results) == 1
    assert result.tool_results[0]["success"] is True
