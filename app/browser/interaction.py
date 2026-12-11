"""Controlled browser page element interaction and safety verification."""

from typing import Any, Optional
from app.browser.manager import BrowserManager
from app.logging import get_logger

logger = get_logger("browser.interaction")

# Sensitivity keyword detectors (ordered deterministically)
SENSITIVE_FIELD_KEYWORDS = [
    "password", "passwd", "pwd", "pin", "cvv", "cvc",
    "creditcard", "cardnumber", "card_number", "billing", "payment", "secret",
]

SENSITIVE_ACTION_KEYWORDS = {
    "login", "signin", "sign_in", "log_in", "checkout", "buy", "purchase",
    "pay", "order", "transfer", "delete_account", "delete", "destroy",
    "send_email", "authorise", "authorize",
}


class BrowserInteraction:
    """Manages bounded DOM interactions with sensitive-element classification and safety guards."""

    def __init__(self, manager: BrowserManager):
        self.manager = manager

    @classmethod
    def check_sensitivity(cls, target: str, action: str, value: Optional[str] = None) -> tuple[bool, Optional[str]]:
        """Evaluate if an interactive action targets a sensitive form or dangerous submission.
        
        Returns:
            (is_sensitive, explanation)
        """
        combined = f"{target} {action} {value or ''}".lower()

        # Check for password or financial inputs
        for kw in SENSITIVE_FIELD_KEYWORDS:
            if kw in combined:
                msg = (
                    f"Action targets a sensitive security/financial field matching '{kw}'. "
                    "Automated credential and financial data submission requires explicit user confirmation."
                )
                logger.warning(msg, event="sensitive_field_detected", keyword=kw)
                return True, msg

        # Check for transactional or destructive actions
        for kw in SENSITIVE_ACTION_KEYWORDS:
            if kw in combined:
                msg = (
                    f"Action involves a sensitive transaction or account operation matching '{kw}'. "
                    "This action requires explicit user confirmation before proceeding."
                )
                logger.warning(msg, event="sensitive_action_detected", keyword=kw)
                return True, msg

        return False, None

    def click(self, target: str, timeout_ms: int = 5000) -> dict[str, Any]:
        """Click an element on the active page with safety checks."""
        is_sensitive, reason = self.check_sensitivity(target, action="click")
        if is_sensitive:
            return {
                "success": False,
                "is_sensitive": True,
                "requires_confirmation": True,
                "error": reason,
                "target": target,
                "action": "click",
            }

        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session to interact with."}

        try:
            success = session.click(target, timeout_ms=timeout_ms)
            return {
                "success": success,
                "target": target,
                "action": "click",
                "message": f"Clicked element '{target}'." if success else f"Could not click '{target}'.",
            }
        except Exception as e:
            logger.error(f"Click interaction failed for '{target}': {e}", event="click_failed")
            return {"success": False, "error": f"Click failed: {e}", "target": target}

    def fill(self, target: str, value: str, timeout_ms: int = 5000) -> dict[str, Any]:
        """Fill an input field on the active page with safety checks."""
        is_sensitive, reason = self.check_sensitivity(target, action="fill", value=value)
        if is_sensitive:
            return {
                "success": False,
                "is_sensitive": True,
                "requires_confirmation": True,
                "error": reason,
                "target": target,
                "action": "fill",
            }

        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session to interact with."}

        try:
            success = session.fill(target, value=value, timeout_ms=timeout_ms)
            return {
                "success": success,
                "target": target,
                "action": "fill",
                "message": f"Filled field '{target}' successfully." if success else f"Could not fill '{target}'.",
            }
        except Exception as e:
            logger.error(f"Fill interaction failed for '{target}': {e}", event="fill_failed")
            return {"success": False, "error": f"Fill failed: {e}", "target": target}

    def press_key(self, key: str) -> dict[str, Any]:
        """Press a keyboard key in the active page context."""
        session = self.manager.get_active_session()
        if not session:
            return {"success": False, "error": "No active browser session."}

        clean_key = key.strip()
        try:
            success = session.press_key(clean_key)
            return {
                "success": success,
                "key": clean_key,
                "action": "press_key",
                "message": f"Pressed key '{clean_key}'.",
            }
        except Exception as e:
            return {"success": False, "error": f"Key press failed: {e}", "key": clean_key}
