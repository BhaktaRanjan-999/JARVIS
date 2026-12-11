"""Strict URL validator and security filter for browser navigation and web fetching.

Ensures that all URLs accessed by JARVIS are well-formed, use approved web protocols
(HTTP/HTTPS), reject dangerous schemes (e.g., javascript:, file:, data:), and prevent
Server-Side Request Forgery (SSRF) to cloud metadata and sensitive local services.
"""

import ipaddress
import re
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

from app.logging import get_logger

logger = get_logger("browser.validator")

# Schemes strictly permitted for web operations
ALLOWED_SCHEMES = {"http", "https"}

# Dangerous schemes that must be strictly rejected
BLOCKED_SCHEMES = {
    "javascript",
    "file",
    "data",
    "vbscript",
    "blob",
    "about",
    "chrome",
    "edge",
    "ms-browser",
    "view-source",
    "ws",
    "wss",
    "gopher",
    "ftp",
}

# Cloud metadata addresses to protect against SSRF
BLOCKED_HOSTS = {
    "169.254.169.254",  # AWS/GCP/Azure instance metadata
    "metadata.google.internal",
    "instance-data",
}


class URLValidationError(Exception):
    """Raised when a URL violates security or formatting policies."""
    pass


class URLValidator:
    """Security validator enforcing safe web protocols and host containment."""

    @classmethod
    def normalize_url(cls, raw_url: str) -> str:
        """Strip whitespace and supply default https:// scheme if missing."""
        clean = raw_url.strip()
        # Remove surrounding quotes if passed by LLM
        clean = clean.strip("\"'")

        # If scheme is omitted (e.g. 'github.com/fastapi'), default to https://
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+\-.]*://", clean):
            clean = f"https://{clean}"

        return clean

    @classmethod
    def validate_url(
        cls,
        raw_url: str,
        allow_local: bool = False,
    ) -> tuple[bool, str, Optional[str]]:
        """Validate a target URL for browser navigation or web fetching.
        
        Args:
            raw_url: User or AI supplied URL string.
            allow_local: Whether to allow localhost or private IP addresses (e.g., local dev).

        Returns:
            (is_valid, normalized_url, rejection_reason)
        """
        if not raw_url or not raw_url.strip():
            return False, "", "URL cannot be empty."

        clean = raw_url.strip()
        if "\0" in clean:
            return False, "", "URL contains invalid null byte characters."

        # Pre-check for explicit dangerous scheme tokens
        lower_raw = clean.lower()
        for scheme in BLOCKED_SCHEMES:
            if lower_raw.startswith(f"{scheme}:"):
                msg = f"URL scheme '{scheme}:' is strictly prohibited for security reasons."
                logger.warning(msg, event="blocked_url_scheme", requested_scheme=scheme)
                return False, clean, msg

        normalized = cls.normalize_url(clean)

        try:
            parsed = urlsplit(normalized)
        except Exception as e:
            return False, normalized, f"Malformed URL format: {e}"

        scheme = (parsed.scheme or "").lower()
        if scheme not in ALLOWED_SCHEMES:
            msg = f"Unsupported URL protocol '{scheme}'. Only HTTP and HTTPS are permitted."
            logger.warning(msg, event="unsupported_url_scheme", scheme=scheme)
            return False, normalized, msg

        hostname = (parsed.hostname or "").lower()
        if not hostname:
            return False, normalized, "URL must include a valid host name."

        # Check blocked cloud metadata endpoints
        if hostname in BLOCKED_HOSTS:
            msg = f"Access to cloud metadata host '{hostname}' is strictly blocked."
            logger.warning(msg, event="ssrf_host_blocked", host=hostname)
            return False, normalized, msg

        # Check local / private IP addresses if local access is disabled
        if not allow_local:
            if hostname in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
                msg = f"Access to local host '{hostname}' is restricted by browser security policy."
                logger.warning(msg, event="localhost_access_blocked", host=hostname)
                return False, normalized, msg

            try:
                ip = ipaddress.ip_address(hostname)
                if ip.is_private or ip.is_loopback or ip.is_link_local:
                    msg = f"Access to private IP address '{hostname}' is blocked to prevent internal network scanning."
                    logger.warning(msg, event="private_ip_blocked", ip=str(ip))
                    return False, normalized, msg
            except ValueError:
                # Hostname is a domain name, not an IP literal
                pass

        # Reconstruct canonical URL
        reconstructed = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, parsed.fragment))
        return True, reconstructed, None
