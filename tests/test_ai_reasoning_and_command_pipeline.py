"""Comprehensive tests for AI reasoning layer and command-routing system (Phase 7).

Verifies all 18 mandatory test scenarios:
1. Normal conversation
2. User question
3. Tool selection
4. Tool execution
5. Tool result
6. Multiple tool calls
7. Tool failure
8. LLM failure
9. Permission denial
10. Confirmation requirement
11. Conversation context
12. Voice-to-AI pipeline
13. Text-to-AI pipeline
14. Streaming where applicable
15. Invalid tool call
16. Malformed model response
17. Timeout
18. Rate-limit handling
"""

import time
from typing import Type
import pytest
from pydantic import BaseModel

from app.ai.command_processor import CommandProcessor
from app.ai.context import ConversationContextManager
from app.ai.exceptions import (
    AIAuthenticationError,
    AIConnectionError,
    AIError,
    AIModelError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
)
from app.ai.models import (
    AIIntent,
    ChatMessage,
    ChatResponse,
    CommandResponse,
    ToolCall,
)
from app.ai.providers.mock import MockAIProvider
from app.config.settings import AISettings, SecuritySettings, Settings
from app.database.connection import DatabaseManager
from app.database.repositories.audit import AuditRepository
from app.database.repositories.conversations import ConversationRepository
from app.database.schema import initialize_database_schema
from app.security.confirmation import ConfirmationManager
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.base import BaseTool, ToolResult
from app.tools.builtin.app_launcher import ControlledAppRegistry, LaunchAppTool
from app.tools.builtin.browser import BrowserNavigateTool, BrowserSearchTool
from app.tools.builtin.echo import EchoTool
from app.tools.builtin.system_info import SystemInfoTool
from app.tools.registry import ToolRegistry
from app.voice.mock import MockAudioInput, MockAudioOutput, MockSTTProvider, MockTTSProvider, MockWakeWordProvider
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.states import VoiceState


# ---------------------------------------------------------------------------
# Test Helpers & Custom Tool Definitions
# ---------------------------------------------------------------------------

class EmptyParam(BaseModel):
    pass


class DangerousAdminTool(BaseTool):
    @property
    def name(self) -> str:
        return "dangerous_admin_purge"

    @property
    def description(self) -> str:
        return "Admin tool that should be blocked by security policy."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.ADMIN

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyParam

    def execute(self, params: BaseModel) -> ToolResult:
        return ToolResult.ok({"purged": True})


class NetworkAlterTool(BaseTool):
    @property
    def name(self) -> str:
        return "network_alter"

    @property
    def description(self) -> str:
        return "Elevated tool requiring explicit user confirmation."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyParam

    def execute(self, params: BaseModel) -> ToolResult:
        return ToolResult.ok({"status": "network_reset_complete"})


class FailingSensorTool(BaseTool):
    @property
    def name(self) -> str:
        return "failing_sensor"

    @property
    def description(self) -> str:
        return "Sensor tool that returns a safe ToolResult failure."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return EmptyParam

    def execute(self, params: BaseModel) -> ToolResult:
        return ToolResult.fail("Hardware sensor disconnected.")


@pytest.fixture
def test_env(tmp_path):
    """Create isolated test environment with db, repos, tools, security, and processor."""
    db_path = str(tmp_path / "test_pipeline.db")
    db_settings = Settings().database
    db_settings.path = db_path
    db_mgr = DatabaseManager(db_settings)

    with db_mgr.transaction() as conn:
        initialize_database_schema(conn)

    conv_repo = ConversationRepository(db_mgr)
    audit_repo = AuditRepository(db_mgr)

    sec_settings = SecuritySettings(
        default_permission="SAFE_EXECUTE",
        require_confirmation=True,
        restricted_execution=True,
    )
    security_mgr = SecurityManager(settings=sec_settings, audit_repo=audit_repo)

    registry = ToolRegistry()
    registry.register(EchoTool())
    registry.register(SystemInfoTool())
    registry.register(LaunchAppTool())
    registry.register(BrowserNavigateTool())
    registry.register(BrowserSearchTool())
    registry.register(DangerousAdminTool())
    registry.register(NetworkAlterTool())
    registry.register(FailingSensorTool())

    mock_ai = MockAIProvider(default_reply="Operating normally.")
    ai_settings = AISettings(
        assistant_name="JARVIS",
        personality="Helpful and concise.",
        provider="mock",
    )
    context_mgr = ConversationContextManager(
        conversation_repo=conv_repo,
        settings=ai_settings,
    )
    conf_mgr = ConfirmationManager(timeout_seconds=60.0)

    processor = CommandProcessor(
        ai_provider=mock_ai,
        tool_registry=registry,
        security_manager=security_mgr,
        context_manager=context_mgr,
        confirmation_manager=conf_mgr,
        audit_repo=audit_repo,
    )

    yield {
        "processor": processor,
        "mock_ai": mock_ai,
        "registry": registry,
        "security_mgr": security_mgr,
        "context_mgr": context_mgr,
        "conf_mgr": conf_mgr,
        "conv_repo": conv_repo,
        "audit_repo": audit_repo,
        "db_mgr": db_mgr,
    }
    db_mgr.close()


# ---------------------------------------------------------------------------
# The 18 Mandatory Test Scenarios
# ---------------------------------------------------------------------------

def test_scenario_1_normal_conversation(test_env):
    """Scenario 1: Normal conversation without tools."""
    processor = test_env["processor"]
    response: CommandResponse = processor.process_command("Hello JARVIS, how are you today?")

    assert response.intent == AIIntent.CONVERSATION
    assert len(response.tool_calls) == 0
    assert "JARVIS" in response.content or "efficiency" in response.content.lower()


def test_scenario_2_user_question(test_env):
    """Scenario 2: User asking an informational question."""
    processor = test_env["processor"]
    response: CommandResponse = processor.process_command("What is Python?")

    assert response.intent == AIIntent.QUESTION
    assert len(response.tool_calls) == 0
    assert "programming language" in response.content.lower()


def test_scenario_3_tool_selection(test_env):
    """Scenario 3: Model recognizes intent and selects appropriate registered tool."""
    processor = test_env["processor"]

    response: CommandResponse = processor.process_command("Echo testing tool selection")

    assert response.intent == AIIntent.TOOL_ACTION
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].name == "echo"
    assert response.tool_calls[0].arguments["message"] == "testing tool selection"


def test_scenario_4_tool_execution(test_env):
    """Scenario 4: Registered tool executes safely through tool architecture."""
    processor = test_env["processor"]
    response: CommandResponse = processor.process_command("Run system info")

    assert response.intent == AIIntent.TOOL_ACTION
    assert response.tool_calls[0].name == "system_info"
    assert len(response.tool_results) == 1
    assert response.tool_results[0]["success"] is True


def test_scenario_5_tool_result_synthesized_by_ai(test_env):
    """Scenario 5: Structured tool result is returned and synthesized into natural response."""
    processor = test_env["processor"]
    response: CommandResponse = processor.process_command("Echo pipeline verification")

    assert response.intent == AIIntent.TOOL_ACTION
    assert response.tool_results[0]["success"] is True
    assert "pipeline verification" in response.content


def test_scenario_6_multiple_tool_calls(test_env):
    """Scenario 6: Multi-step request resulting in multiple tool calls."""
    processor = test_env["processor"]
    response: CommandResponse = processor.process_command("Open Chrome and search for FastAPI")

    assert response.intent == AIIntent.MULTI_STEP_REQUEST
    assert response.plan is not None
    assert len(response.plan.steps) >= 2


def test_scenario_7_tool_failure(test_env):
    """Scenario 7: Structured tool failure handled without exposing raw stack trace."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="failing_sensor", arguments={})],
            finish_reason="tool_calls",
        )
    )

    response: CommandResponse = processor.process_command("Read sensor status")

    assert response.intent == AIIntent.TOOL_ACTION
    assert response.tool_results[0]["success"] is False
    assert "Hardware sensor disconnected" in response.content
    assert "Traceback" not in response.content


def test_scenario_8_llm_failure(test_env):
    """Scenario 8: AI provider failure handled gracefully without crashing JARVIS."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    mock_ai.set_error(AIProviderError("Upstream cloud model offline."))
    response: CommandResponse = processor.process_command("Check status")

    assert response.intent == AIIntent.REFUSAL
    assert "error communicating with the AI" in response.content


def test_scenario_9_permission_denial(test_env):
    """Scenario 9: High-privilege ADMIN tool blocked by security manager policy."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="dangerous_admin_purge", arguments={})],
            finish_reason="tool_calls",
        )
    )

    response: CommandResponse = processor.process_command("Purge all system data")

    assert response.intent == AIIntent.REFUSAL
    assert "Access denied" in response.content or "ADMIN" in response.content


def test_scenario_10_confirmation_requirement_flow(test_env):
    """Scenario 10: Confirmation requirement paused for user input and confirmed/cancelled."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]
    conf_mgr = test_env["conf_mgr"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="network_alter", arguments={})],
            finish_reason="tool_calls",
        )
    )

    # 1. First turn: user requests the action -> system requests confirmation
    resp1: CommandResponse = processor.process_command("Reset the network adapter")
    assert resp1.intent == AIIntent.CONFIRMATION_REQUIRED
    assert resp1.requires_confirmation is True
    assert "requires confirmation" in resp1.content.lower()
    assert conf_mgr.has_pending() is True

    # 2. Second turn: user confirms via natural approval "Yes, proceed"
    resp2: CommandResponse = processor.process_command("Yes, proceed")
    assert resp2.intent == AIIntent.TOOL_ACTION
    assert resp2.tool_calls[0].name == "network_alter"
    assert resp2.tool_results[0]["success"] is True
    assert conf_mgr.has_pending() is False


def test_scenario_10_confirmation_cancellation(test_env):
    """Scenario 10b: Confirmation requirement cancelled upon negative user response."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]
    conf_mgr = test_env["conf_mgr"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="network_alter", arguments={})],
            finish_reason="tool_calls",
        )
    )

    processor.process_command("Reset the network adapter")
    assert conf_mgr.has_pending() is True

    # User cancels
    resp_cancel: CommandResponse = processor.process_command("No, cancel that")
    assert resp_cancel.intent == AIIntent.REFUSAL
    assert "cancelled" in resp_cancel.content.lower()
    assert conf_mgr.has_pending() is False


def test_scenario_11_conversation_context(test_env):
    """Scenario 11: Multi-turn contextual follow-up awareness."""
    processor = test_env["processor"]

    # Turn 1: Check CPU usage
    resp1 = processor.process_command("What's the CPU usage?")
    assert resp1.intent == AIIntent.TOOL_ACTION

    # Turn 2: Follow-up referencing "that"
    resp2 = processor.process_command("Is that normal?")
    assert resp2.intent == AIIntent.QUESTION
    assert "normal operating range" in resp2.content.lower()


def test_scenario_12_voice_to_ai_pipeline(test_env):
    """Scenario 12: End-to-end voice capture -> STT -> CommandProcessor -> TTS flow."""
    processor = test_env["processor"]
    settings = Settings()
    settings.voice.enabled = True

    audio_input = MockAudioInput()
    audio_output = MockAudioOutput()
    stt_provider = MockSTTProvider(default_text="Hello JARVIS, how are you?")
    tts_provider = MockTTSProvider()
    wakeword_provider = MockWakeWordProvider()

    def ai_voice_handler(prompt: str) -> str:
        resp = processor.process_command(prompt)
        return resp.content

    orchestrator = VoicePipelineOrchestrator(
        settings=settings,
        audio_input=audio_input,
        audio_output=audio_output,
        wakeword_provider=wakeword_provider,
        stt_provider=stt_provider,
        tts_provider=tts_provider,
        ai_handler=ai_voice_handler,
    )

    orchestrator.start()
    orchestrator.trigger_wake()

    # Allow worker thread time to complete pipeline
    time.sleep(0.4)

    assert len(tts_provider.spoken_texts) >= 1
    spoken = tts_provider.spoken_texts[0]
    assert "JARVIS" in spoken or "efficiency" in spoken.lower()
    orchestrator.stop()


def test_scenario_13_text_to_ai_pipeline(test_env):
    """Scenario 13: Direct text interaction through unified CommandProcessor."""
    processor = test_env["processor"]
    response: CommandResponse = processor.process_command("Open Notepad")

    assert response.intent == AIIntent.TOOL_ACTION
    assert response.tool_calls[0].name == "launch_app"
    assert response.tool_calls[0].arguments["app_name"] == "Notepad"


def test_scenario_14_streaming_generation(test_env):
    """Scenario 14: Streaming chunk generation with partial deltas."""
    mock_ai = test_env["mock_ai"]
    messages = [ChatMessage.user("Provide status")]

    chunks = list(mock_ai.generate_stream(messages))
    assert len(chunks) > 1

    content_deltas = [c.content_delta for c in chunks if c.content_delta]
    full_text = "".join(content_deltas)
    assert len(full_text) > 0
    assert chunks[-1].finish_reason == "stop"


def test_scenario_15_invalid_tool_call(test_env):
    """Scenario 15: AI requests unregistered tool -> handled gracefully with refusal."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    mock_ai.queue_response(
        ChatResponse(
            content=None,
            tool_calls=[ToolCall(name="phantom_tool_404", arguments={})],
            finish_reason="tool_calls",
        )
    )

    response: CommandResponse = processor.process_command("Use non-existent tool")
    assert response.intent == AIIntent.REFUSAL
    assert "not recognized or available" in response.content


def test_scenario_16_malformed_model_response(test_env):
    """Scenario 16: Model returns malformed or corrupted output -> handled safely."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    # Trigger malformed response simulation
    mock_ai.set_malformed(True)

    response: CommandResponse = processor.process_command("Test malformed trigger")
    assert response.intent == AIIntent.REFUSAL
    assert "not recognized or available" in response.content or "error" in response.content.lower()


def test_scenario_17_timeout_handling(test_env):
    """Scenario 17: Request timeout to AI provider caught and reported."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    mock_ai.set_error(AITimeoutError("Request timed out after 30 seconds."))
    response: CommandResponse = processor.process_command("Process complex inquiry")

    assert response.intent == AIIntent.REFUSAL
    assert "timed out" in response.content.lower()


def test_scenario_18_rate_limit_handling(test_env):
    """Scenario 18: Rate limit from AI provider caught and reported."""
    processor = test_env["processor"]
    mock_ai = test_env["mock_ai"]

    mock_ai.set_error(AIRateLimitError("Too many requests per minute."))
    response: CommandResponse = processor.process_command("Rapid query test")

    assert response.intent == AIIntent.REFUSAL
    assert "rate limit" in response.content.lower()
