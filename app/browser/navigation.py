"""Controlled browser navigation subsystem."""

from typing import Any, Optional
from app.browser.manager import BrowserManager
from app.browser.validator import URLValidator
from app.logging import get_logger

logger = get_logger("browser.navigation")


class BrowserNavigation:
    """Provides high-level, validated browser navigation operations."""

    def __init__(self, manager: BrowserManager):
        self.manager = manager

    def goto(self, raw_url: str, timeout_ms: int = 30000) -> dict[str, Any]:
        """Validate URL and navigate the browser session."""
        is_valid, validated_url, failure_reason = URLValidator.validate_url(raw_url)
        if not is_valid:
            logger.warning(f"Navigation rejected: {failure_reason}", event="navigation_url_rejected", raw_url=raw_url)
            return {
                "success": False,
                "error": f"Invalid URL: {failure_reason}",
                "url": raw_url,
            }

        session = self.manager.get_or_create_session()
        try:
            result = session.navigate(validated_url, timeout_ms=timeout_ms)
            return {
                "success": True,
                "url": session.get_url(),
                "title": session.get_title(),
                "status": result.get("status", 200),
            }
        except Exception as e:
            logger.error(f"Navigation execution failed: {e}", event="navigation_error")
            return {
                "success": False,
                "error": f"Navigation failed: {str(e)}",
                "url": validated_url,
            }

    def back(self) -> dict[str, Any]:
        """Navigate backwards in page history."""
        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session to navigate back."}

        success = session.go_back()
        msg = "Navigated back." if success else "No previous page in history."
        return {
            "success": success,
            "url": session.get_url() if success else None,
            "title": session.get_title() if success else None,
            "message": msg,
            "error": None if success else msg,
        }

    def forward(self) -> dict[str, Any]:
        """Navigate forwards in page history."""
        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session to navigate forward."}

        success = session.go_forward()
        msg = "Navigated forward." if success else "No forward page in history."
        return {
            "success": success,
            "url": session.get_url() if success else None,
            "title": session.get_title() if success else None,
            "message": msg,
            "error": None if success else msg,
        }

    def reload(self) -> dict[str, Any]:
        """Reload the currently active page."""
        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session to reload."}

        success = session.reload()
        return {
            "success": success,
            "url": session.get_url(),
            "title": session.get_title(),
            "message": "Page reloaded successfully." if success else "Reload failed.",
        }

    def get_info(self) -> dict[str, Any]:
        """Retrieve current URL and page title."""
        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "is_open": False, "error": "No active browser session."}

        return {
            "success": True,
            "is_open": True,
            "url": session.get_url(),
            "title": session.get_title(),
        }
