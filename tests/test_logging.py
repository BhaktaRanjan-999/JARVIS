"""Unit tests for structured logging and sensitive data redaction."""

import json
import logging
from app.logging.logger import StructuredFormatter, setup_logging, get_logger
from app.logging.redaction import redact_sensitive_text, redact_sensitive_data


def test_redact_sensitive_api_keys():
    """Verify API keys and credentials are automatically masked."""
    # OpenAI key
    text1 = "Connecting with key sk-abcdef1234567890abcdef12345"
    assert "sk-abcdef1234567890" not in redact_sensitive_text(text1)
    assert "[REDACTED_API_KEY]" in redact_sensitive_text(text1)

    # Google key
    text2 = "API key AIzaSyD1234567890abcdef123456789012345 is valid"
    assert "AIzaSyD" not in redact_sensitive_text(text2)
    assert "[REDACTED_API_KEY]" in redact_sensitive_text(text2)

    # Anthropic key
    text3 = "Anthropic sk-ant-api03-abcdef1234567890abcdef"
    assert "sk-ant-" not in redact_sensitive_text(text3)
    assert "[REDACTED_API_KEY]" in redact_sensitive_text(text3)

    # Bearer token
    text4 = "Authorization: Bearer mySecretToken123456789"
    assert "mySecretToken123456789" not in redact_sensitive_text(text4)
    assert "Bearer [REDACTED_TOKEN]" in redact_sensitive_text(text4)


def test_redact_sensitive_dict():
    """Verify dictionary data masking for sensitive keys."""
    raw_dict = {
        "user": "admin",
        "password": "supersecretpassword",
        "api_key": "secret_key_123",
        "nested": {
            "token": "nested_token_value",
            "safe_field": 42,
        },
    }
    cleaned = redact_sensitive_data(raw_dict)
    assert cleaned["user"] == "admin"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["token"] == "[REDACTED]"
    assert cleaned["nested"]["safe_field"] == 42


def test_structured_formatter_json():
    """Verify StructuredFormatter generates valid JSON with metadata."""
    formatter = StructuredFormatter(json_format=True)
    record = logging.LogRecord(
        name="jarvis.test",
        level=logging.INFO,
        pathname="test.py",
        lineno=10,
        msg="Testing secret password=123456",
        args=(),
        exc_info=None,
    )
    setattr(record, "component", "test_comp")
    setattr(record, "event", "test_event")
    setattr(record, "extra_data", {"token": "secret_token_123"})

    formatted = formatter.format(record)
    parsed = json.loads(formatted)

    assert parsed["level"] == "INFO"
    assert parsed["component"] == "test_comp"
    assert parsed["event"] == "test_event"
    assert "123456" not in parsed["message"]
    assert parsed["data"]["token"] == "[REDACTED]"


def test_component_logger(test_settings):
    """Verify get_logger returns an adapter that correctly emits messages."""
    setup_logging(test_settings)
    comp_logger = get_logger("my_component")
    assert comp_logger.component == "my_component"
    # Should not raise
    comp_logger.info("Test message", event="test_init", custom_id=99)
