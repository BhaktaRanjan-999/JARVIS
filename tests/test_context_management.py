"""Tests for conversation context tracking and cross-turn reference resolution."""

import pytest
from app.ai.context import ConversationContextManager
from app.ai.models import AIIntent, RouterResponse
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.config.settings import SecuritySettings
from app.database.repositories.conversations import ConversationRepository
from app.security.policy import SecurityManager
from app.tools.builtin.app_control import LaunchAppTool
from app.tools.builtin.browser import BrowserSearchTool
from app.tools.registry import ToolRegistry


def test_multi_turn_context_and_reference_resolution(repos):
    """Verify context preservation across turns (e.g. 'Open Chrome' then 'Search for FastAPI')."""
    registry = ToolRegistry()
    registry.register(LaunchAppTool())
    registry.register(BrowserSearchTool())

    sec_settings = SecuritySettings(default_permission="SAFE_EXECUTE")
    security_mgr = SecurityManager(settings=sec_settings)
    mock_ai = MockAIProvider()

    context_mgr = ConversationContextManager(conversation_repo=repos["conversations"])
    router = ToolRouter(
        ai_provider=mock_ai,
        tool_registry=registry,
        security_manager=security_mgr,
        context_manager=context_mgr,
    )

    # Turn 1: "Open Chrome"
    resp1: RouterResponse = router.route_command("Open Chrome")
    assert resp1.intent == AIIntent.TOOL_CALL
    assert resp1.tool_calls[0].name == "launch_app"
    assert context_mgr.working_context["active_app"] == "chrome"

    # Turn 2: "Search for FastAPI"
    resp2: RouterResponse = router.route_command("Search for FastAPI")
    assert resp2.intent == AIIntent.TOOL_CALL
    assert resp2.tool_calls[0].name == "browser_search"
    assert resp2.tool_calls[0].arguments["query"] == "FastAPI"
    assert context_mgr.working_context["last_search_query"] == "FastAPI"

    # Verify history is tracked
    history = context_mgr.get_history()
    assert len(history) >= 4  # 2 user queries + assistant / tool interactions

    # Check database persistence
    db_messages = repos["conversations"].get_messages(context_mgr.conversation_id)
    assert len(db_messages) >= 2


def test_context_entity_management():
    """Verify custom context entities and system instruction generation."""
    context_mgr = ConversationContextManager()
    assert context_mgr.working_context["active_app"] is None

    context_mgr.set_entity("current_project", "JARVIS-upgraded")
    assert context_mgr.get_entity("current_project") == "JARVIS-upgraded"

    context_mgr.update_from_tool_execution(
        tool_name="launch_app",
        arguments={"app_name": "notepad"},
        result_data={"status": "launched"},
    )
    assert context_mgr.working_context["active_app"] == "notepad"

    prompt = context_mgr.build_system_instruction()
    assert "notepad" in prompt
    assert "JARVIS-upgraded" in prompt

    context_mgr.clear()
    assert context_mgr.working_context["active_app"] is None
    assert len(context_mgr.get_history()) == 0
