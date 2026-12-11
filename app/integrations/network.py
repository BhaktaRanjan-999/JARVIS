"""Network security layer enforcing URL validation, SSRF avoidance, and credential masking."""

import re
from typing import Any, Optional
import urllib.parse
from app.logging import get_logger

logger = get_logger("integrations.network")

# Dangerous host patterns: loopback addresses and cloud metadata services
BLOCKED_IP_PATTERNS = [
    r"^127\.\d+\.\d+\.\d+$",
    r"^169\.254\.169\.254$",  # AWS/Azure/GCP metadata service
    r"^0\.0\.0\.0$",
    r"^::1$",
    r"^localhost$",
]


class NetworkSecurityError(Exception):
    """Raised when a network request violates security policies or SSRF rules."""
    pass


class SafeNetworkClient:
    """Safe HTTP client abstraction ensuring HTTPS validation and SSRF avoidance."""

    def __init__(self, timeout_seconds: float = 15.0, allow_http: bool = False):
        self.timeout_seconds = timeout_seconds
        self.allow_http = allow_http

    def validate_url(self, url: str) -> str:
        """Validate destination URL against protocol and SSRF constraints."""
        parsed = urllib.parse.urlparse(url)
        scheme = parsed.scheme.lower()

        if scheme not in ("https", "http"):
            raise NetworkSecurityError(f"Unsupported protocol scheme '{scheme}'. Only HTTP/HTTPS allowed.")

        if not self.allow_http and scheme != "https":
            raise NetworkSecurityError("Insecure HTTP connections are disabled. HTTPS is required.")

        hostname = (parsed.hostname or "").lower()
        if not hostname:
            raise NetworkSecurityError("Invalid URL: missing hostname.")

        for pat in BLOCKED_IP_PATTERNS:
            if re.match(pat, hostname):
                raise NetworkSecurityError(f"Network access to blocked destination '{hostname}' is denied (SSRF guard).")

        return url

    def sanitize_headers(self, headers: dict[str, str]) -> dict[str, str]:
        """Strip or mask sensitive authorization headers for safe logging."""
        sanitized = {}
        sensitive = {"authorization", "cookie", "x-api-key", "token", "secret"}
        for k, v in headers.items():
            if k.lower() in sensitive:
                sanitized[k] = "[REDACTED_CREDENTIAL]"
            else:
                sanitized[k] = v
        return sanitized
