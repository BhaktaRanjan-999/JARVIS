"""Privacy controls and secret redaction for Vision & Screen Understanding (Phase 13).

Protects sensitive visual data (credentials, API keys, passwords, tokens, payment
information) from being permanently stored, logged, or inadvertently exposed.
"""

from pathlib import Path
import re
from typing import Any, Optional

from app.logging import get_logger
from app.vision.models import TextBlock, VisionResult

logger = get_logger("vision.privacy")


class VisionPrivacyProtector:
    """Detects, redacts, and protects sensitive visual data from leakage."""

    # Regex patterns for sensitive tokens and personal data
    PATTERNS: list[tuple[str, re.Pattern]] = [
        # OpenAI / Anthropic / Common API Keys
        ("API_KEY", re.compile(r"sk-[a-zA-Z0-9_\-]{20,}", re.IGNORECASE)),
        # GitHub Personal Access Tokens
        ("GITHUB_TOKEN", re.compile(r"ghp_[a-zA-Z0-9]{36}", re.IGNORECASE)),
        # AWS Access Key IDs
        ("AWS_KEY", re.compile(r"AKIA[0-9A-Z]{16}")),
        # GitLab Personal Access Tokens
        ("GITLAB_TOKEN", re.compile(r"glpat-[0-9a-zA-Z_\-]{20,}")),
        # JSON Web Tokens
        ("JWT_TOKEN", re.compile(r"eyJ[a-zA-Z0-9_\-]{10,}\.eyJ[a-zA-Z0-9_\-]{10,}\.[a-zA-Z0-9_\-]+")),
        # Private Key blocks
        ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]+ PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+ PRIVATE KEY-----")),
        # Credit / Debit card patterns (13 to 19 digits with dashes or spaces)
        ("PAYMENT_CARD", re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b")),
        # Passwords in URLs or common key-value formats
        ("PASSWORD", re.compile(r"(?:password|passwd|pwd|secret)\s*[:=]\s*['\"]?([^\s'\",]+)['\"]?", re.IGNORECASE)),
        # Email addresses
        ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b")),
        # Phone numbers (US/international formats)
        ("PHONE", re.compile(r"\b(?:\+\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
    ]

    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    def redact_text(self, text: Optional[str]) -> str:
        """Redact known secret patterns and credentials from a text string."""
        if not text or not self.enabled:
            return text or ""

        cleaned = str(text)
        for name, pattern in self.PATTERNS:
            if name == "PASSWORD":
                # Special replacement preserving key name
                cleaned = pattern.sub(r"password: [REDACTED_PASSWORD]", cleaned)
            else:
                cleaned = pattern.sub(f"[REDACTED_{name}]", cleaned)

        return cleaned

    def redact_vision_result(self, result: VisionResult) -> VisionResult:
        """Return a copy of VisionResult with all extracted texts, descriptions, and errors redacted."""
        if not self.enabled:
            return result

        result.description = self.redact_text(result.description)

        # Redact extracted text lines
        result.extracted_text = [self.redact_text(t) for t in result.extracted_text]

        # Redact structured text blocks
        redacted_blocks = []
        for block in result.text_blocks:
            redacted_blocks.append(
                TextBlock(
                    text=self.redact_text(block.text),
                    bounding_box=block.bounding_box,
                    confidence=block.confidence,
                    language=block.language,
                )
            )
        result.text_blocks = redacted_blocks

        # Redact errors, warnings, observations
        result.errors = [self.redact_text(e) for e in result.errors]
        result.warnings = [self.redact_text(w) for w in result.warnings]
        result.observations = [self.redact_text(o) for o in result.observations]

        # Redact element texts and labels
        for elem in result.detected_elements:
            if elem.label:
                elem.label = self.redact_text(elem.label)
            if elem.text:
                elem.text = self.redact_text(elem.text)

        return result

    def sanitize_metadata_for_logging(self, data: dict[str, Any]) -> dict[str, Any]:
        """Sanitize result dictionary before logging to prevent credential leakage."""
        sanitized = {}
        for k, v in data.items():
            if k in ("raw_bytes", "base64_image", "screenshot_data"):
                sanitized[k] = f"[IMAGE_BINARY_{len(str(v))}_CHARS]"
            elif isinstance(v, str):
                sanitized[k] = self.redact_text(v)
            elif isinstance(v, list):
                sanitized[k] = [self.redact_text(item) if isinstance(item, str) else item for item in v]
            elif isinstance(v, dict):
                sanitized[k] = self.sanitize_metadata_for_logging(v)
            else:
                sanitized[k] = v
        return sanitized
