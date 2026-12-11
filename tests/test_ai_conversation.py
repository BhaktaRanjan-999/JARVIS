"""Tests for normal conversation, clarification questions, and streaming responses."""

import pytest
from app.ai.base import BaseAIProvider
from app.ai.models import AIIntent, ChatMessage, ChatResponse, RouterResponse
from app.ai.providers.mock import MockAIProvider
from app.ai.router import ToolRouter
from app.tools.registry import ToolRegistry


def test_normal_conversational_response():
    """Verify normal conversation flows directly from AI without invoking tools."""
    mock_ai = MockAIProvider(default_reply="I am ready to assist.")
    registry = ToolRegistry()
    router = ToolRouter(ai_provider=mock_ai, tool_registry=registry)

    response: RouterResponse = router.route_command("Hello JARVIS, are systems operational?")

    assert response.intent == AIIntent.CONVERSATION
    assert "JARVIS" in response.content
    assert "I am ready to assist." in response.content
    assert len(response.tool_calls) == 0


def test_clarification_question_handling():
    """Verify router identifies clarification requests when input is ambiguous."""
    mock_ai = MockAIProvider()
    registry = ToolRegistry()
    router = ToolRouter(ai_provider=mock_ai, tool_registry=registry)

    # Trigger ambiguous command defined in MockAIProvider rules
    response: RouterResponse = router.route_command("Can you open it for me?")

    assert response.intent == AIIntent.CLARIFICATION
    assert "clarify" in response.content.lower()
    assert len(response.tool_calls) == 0


def test_empty_input_handling():
    """Verify router handles whitespace or empty inputs gracefully."""
    mock_ai = MockAIProvider()
    router = ToolRouter(ai_provider=mock_ai, tool_registry=ToolRegistry())

    response: RouterResponse = router.route_command("   ")
    assert response.intent == AIIntent.CONVERSATION
    assert "did not detect any input" in response.content


def test_streaming_generation():
    """Verify streaming generator yields valid partial deltas."""
    mock_ai = MockAIProvider(default_reply="Streaming test response.")
    messages = [ChatMessage.user("Generate status")]

    chunks = list(mock_ai.generate_stream(messages))
    assert len(chunks) > 1

    reconstructed_text = "".join(c.content_delta for c in chunks if c.content_delta)
    assert "JARVIS" in reconstructed_text
    assert "Streaming test response." in reconstructed_text
    assert chunks[-1].finish_reason == "stop"
