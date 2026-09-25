"""Sensitive information redaction utilities for logs and audit records.

Ensures API keys, tokens, passwords, and sensitive parameters are never printed in plaintext.
"""

import re
from typing import Any

# Patterns matching sensitive keys and tokens
SENSITIVE_PATTERNS = [
    # OpenAI style keys (sk-...)
    (re.compile(r"sk-[a-zA-Z0-9_-]{20,}", re.IGNORECASE), "[REDACTED_API_KEY]"),
    # Google API keys (AIza...)
    (re.compile(r"AIza[a-zA-Z0-9_-]{30,}", re.IGNORECASE), "[REDACTED_API_KEY]"),
    # Anthropic style keys (sk-ant-...)
    (re.compile(r"sk-ant-[a-zA-Z0-9_-]{20,}", re.IGNORECASE), "[REDACTED_API_KEY]"),
    # Generic Bearer tokens
    (re.compile(r"Bearer\s+[a-zA-Z0-9_\-\.]{15,}", re.IGNORECASE), "Bearer [REDACTED_TOKEN]"),
    # Key-value patterns: password=..., token=..., secret=...
    (
        re.compile(r"(password|passwd|secret|token|api[_-]?key|auth[_-]?key)\s*[:=]\s*['\"]?([^'\"\s,;]+)['\"]?", re.IGNORECASE),
        r"\1=[REDACTED]",
    ),
]

SENSITIVE_FIELD_NAMES = {
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "authorization",
    "openai_api_key",
    "anthropic_api_key",
    "gemini_api_key",
}


def redact_sensitive_text(text: str) -> str:
    """Scan and redact any known sensitive patterns within a text string."""
    if not isinstance(text, str):
        return text

    sanitized = text
    for pattern, replacement in SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def redact_sensitive_data(data: Any) -> Any:
    """Recursively redact dictionary, list, or primitive values containing sensitive information."""
    if isinstance(data, dict):
        cleaned = {}
        for key, value in data.items():
            if str(key).lower() in SENSITIVE_FIELD_NAMES:
                cleaned[key] = "[REDACTED]"
            else:
                cleaned[key] = redact_sensitive_data(value)
        return cleaned
    elif isinstance(data, (list, tuple, set)):
        return [redact_sensitive_data(item) for item in data]
    elif isinstance(data, str):
        return redact_sensitive_text(data)
    return data
