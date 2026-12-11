"""Privacy-first sensitive data inspection and filtering layer for long-term memory."""

import re
from typing import Optional

from app.logging import get_logger

logger = get_logger("memory.privacy")

# Regex detectors for credentials, keys, and payment data
SENSITIVE_PATTERNS = [
    # API Keys & Secrets
    (r"(?i)\b(?:sk-[a-zA-Z0-9_-]{20,}|ghp_[a-zA-Z0-9]{36}|xox[baprs]-[0-9a-zA-Z]{10,}|AKIA[0-9A-Z]{16})\b", "API Key / Access Token"),
    (r"(?i)\b(?:api_key|apikey|secret_key|private_key|auth_token)\s*[:=]\s*['\"]?[a-zA-Z0-9_\-\.]{16,}['\"]?", "API Secret Key"),
    # JWT & Bearer tokens
    (r"ey[A-Za-z0-9_-]{10,}\.ey[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", "JWT Token"),
    (r"(?i)bearer\s+[a-zA-Z0-9_\-\.]{20,}", "Bearer Token"),
    # Passwords & PINs
    (r"(?i)\b(?:password|passwd|pwd)\s*(?:is|[:=])\s*['\"]?[^\s,;'\"]{4,}['\"]?", "Password / Credential"),
    (r"(?i)\b(?:pin|security code|passcode)\s*(?:is|[:=])\s*\d{4,8}\b", "PIN / Security Code"),
    # Credit / Debit Cards (13 to 19 digits with optional spaces/dashes)
    (r"\b(?:\d{4}[ -]?){3}\d{4}\b|\b(?:\d{4}[ -]?){2}\d{5}\b", "Credit/Debit Card Number"),
    (r"(?i)\b(?:cvv|cvc|security code)(?:\s+code)?\s*(?:is|[:=])?\s*\d{3,4}\b", "Card Security Code (CVV)"),
    # Private Keys (RSA / OpenSSH / PGP)
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "Cryptographic Private Key"),
]

# Sensitive keywords indicating confidential credential requests
SENSITIVE_KEYWORDS = {
    "my password is", "my api key is", "my secret is", "my private key is",
    "my credit card is", "card number is", "cvv is", "pin number is",
    "bank account is", "ssn is", "social security is",
}


class MemoryPrivacyFilter:
    """Detects, prevents, and filters sensitive personal and credential information from memory persistence."""

    @classmethod
    def contains_sensitive_data(cls, text: str) -> tuple[bool, Optional[str]]:
        """Evaluate if text contains credentials, financial information, or secrets.
        
        Returns:
            (is_sensitive, violation_reason)
        """
        if not text:
            return False, None

        # Check regex patterns
        for pattern, label in SENSITIVE_PATTERNS:
            if re.search(pattern, text):
                reason = f"Detected sensitive content matching '{label}'."
                logger.warning(f"Memory blocked by privacy filter: {label}", event="privacy_violation_regex")
                return True, reason

        # Check sensitive keywords
        text_lower = text.lower()
        for kw in SENSITIVE_KEYWORDS:
            if kw in text_lower:
                reason = f"Detected prohibited sensitive phrase matching '{kw}'."
                logger.warning(f"Memory blocked by privacy filter: {kw}", event="privacy_violation_keyword")
                return True, reason

        # Check for raw binary / audio stream representations
        if text.startswith("RIFF") or text.startswith("\x00\x01") or "data:audio/" in text:
            return True, "Detected raw audio / binary payload, which cannot be stored in text memory."

        return False, None

    @classmethod
    def is_safe_for_storage(cls, text: str) -> bool:
        """Convenience boolean check for storage safety."""
        is_sensitive, _ = cls.contains_sensitive_data(text)
        return not is_sensitive

    @classmethod
    def sanitize_for_audit(cls, text: str) -> str:
        """Produce a safe, redacted representation of text for logging purposes."""
        if not text:
            return ""
        sanitized = text
        for pattern, label in SENSITIVE_PATTERNS:
            sanitized = re.sub(pattern, f"[REDACTED_{label.upper().replace(' ', '_')}]", sanitized)
        return sanitized
