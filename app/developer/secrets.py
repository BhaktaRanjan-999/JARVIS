"""Secret protection, sensitive file detection, and output redaction for developer operations."""

import fnmatch
import os
from pathlib import Path
import re
from typing import Iterable, Optional

from app.logging import get_logger

logger = get_logger("developer.secrets")


class SecretProtector:
    """Detects sensitive files and redacts credentials from source content and terminal outputs."""

    DEFAULT_SENSITIVE_FILE_PATTERNS: tuple[str, ...] = (
        ".env",
        ".env.*",
        "*.env",
        "*.pem",
        "*.key",
        "*.pkcs12",
        "*.pfx",
        "*.p12",
        "id_rsa",
        "id_rsa.*",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "credentials.*",
        "secrets.*",
        "*secret*",
        "*password*",
        "*token*",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "service-account*.json",
    )

    SECRET_CONTENT_PATTERNS: tuple[tuple[str, re.Pattern], ...] = (
        ("OpenAI/Anthropic API Key", re.compile(r"\b(sk-[a-zA-Z0-9_\-]{20,})\b")),
        ("GitHub Personal Access Token", re.compile(r"\b(gh[pousr]_[a-zA-Z0-9]{36,})\b")),
        ("AWS Access Key ID", re.compile(r"\b(AKIA[0-9A-Z]{16})\b")),
        ("JSON Web Token (JWT)", re.compile(r"\b(eyJ[a-zA-Z0-9_\-]{10,}\.eyJ[a-zA-Z0-9_\-]{10,}\.[a-zA-Z0-9_\-]+)\b")),
        ("Private Key Block", re.compile(r"-----BEGIN [A-Z ]+ PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+ PRIVATE KEY-----")),
        ("Generic Password Assignment", re.compile(r"(?i)(password|secret|api_key|access_token|auth_token)\s*[:=]\s*['\"]([^'\"]{4,})['\"]")),
    )

    def __init__(self, additional_patterns: Optional[Iterable[str]] = None):
        self.sensitive_patterns = list(self.DEFAULT_SENSITIVE_FILE_PATTERNS)
        if additional_patterns:
            self.sensitive_patterns.extend(additional_patterns)

    def is_secret_file(self, file_path: str | Path) -> bool:
        """Return True if the given file matches sensitive or secret naming patterns."""
        p = Path(file_path)
        name = p.name.lower()

        for pattern in self.sensitive_patterns:
            if fnmatch.fnmatch(name, pattern.lower()):
                logger.debug(f"File '{p.name}' matched sensitive pattern '{pattern}'")
                return True

        # Check path components (e.g. .secrets/foo.txt)
        for part in p.parts:
            part_lower = part.lower()
            if part_lower in (".secrets", "secrets", ".credentials", "credentials"):
                return True

        return False

    def redact_secrets(self, text: str) -> str:
        """Redact known sensitive credential tokens and private keys from output strings."""
        if not text:
            return ""

        redacted = text
        for name, pattern in self.SECRET_CONTENT_PATTERNS:
            if name == "Generic Password Assignment":
                # Only mask the value group, keep key name
                redacted = pattern.sub(r'\1: "[REDACTED]"', redacted)
            else:
                redacted = pattern.sub(f"[REDACTED_{name.replace(' ', '_').upper()}]", redacted)

        return redacted

    def validate_file_access(self, file_path: str | Path) -> None:
        """Raise PermissionError if attempting to access a secret file."""
        if self.is_secret_file(file_path):
            p = Path(file_path)
            msg = f"Access to sensitive/secret file '{p.name}' is strictly blocked by secret protection policy."
            logger.warning(msg, event="secret_file_blocked")
            raise PermissionError(msg)
