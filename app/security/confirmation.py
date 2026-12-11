"""Generic confirmation management for protected operations and elevated actions."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
import time
from typing import Any, Optional
import uuid

from app.logging import get_logger
from app.security.permissions import PermissionLevel

logger = get_logger("security.confirmation")


@dataclass
class PendingConfirmation:
    """Represents an elevated tool execution paused waiting for explicit user approval."""
    id: str = field(default_factory=lambda: f"conf_{uuid.uuid4().hex[:8]}")
    action_name: str = ""
    tool_name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    permission_level: PermissionLevel = PermissionLevel.CONFIRM_REQUIRED
    description: str = ""
    created_at: float = field(default_factory=time.time)


class ConfirmationManager:
    """Manages pending confirmation requests across UI buttons, typed text, and voice commands."""

    AFFIRMATIVE_TERMS = {
        "yes", "confirm", "proceed", "sure", "ok", "okay", "y",
        "do it", "continue", "go ahead", "approve", "accept",
    }

    NEGATIVE_TERMS = {
        "no", "cancel", "stop", "abort", "n", "deny", "reject",
        "don't", "dont", "nevermind", "never mind", "refuse",
    }

    def __init__(self, timeout_seconds: float = 120.0):
        self.timeout_seconds = timeout_seconds
        self._pending: Optional[PendingConfirmation] = None

    def has_pending(self) -> bool:
        """Check if an active confirmation request is currently pending."""
        if not self._pending:
            return False
        # Check for expiry
        if time.time() - self._pending.created_at > self.timeout_seconds:
            logger.info(f"Pending confirmation {self._pending.id} expired.", event="confirmation_expired")
            self._pending = None
            return False
        return True

    def get_pending(self) -> Optional[PendingConfirmation]:
        """Return the current active pending confirmation if not expired."""
        if self.has_pending():
            return self._pending
        return None

    @staticmethod
    def _deduce_target_and_effects(tool_name: str, arguments: dict[str, Any]) -> tuple[str, str]:
        """Infer target resource and potential side-effects for elevated tools."""
        tool = tool_name.lower()
        if "terminal" in tool or "command" in tool:
            target = arguments.get("command") or arguments.get("cmd") or "terminal"
            effect = "Executes command within project workspace boundary"
        elif "code_edit" in tool or "apply_code" in tool:
            target = arguments.get("file_path") or arguments.get("target_file") or "workspace file"
            effect = "Modifies source code on disk (automated backup will be created)"
        elif "git_commit" in tool:
            target = arguments.get("message") or "staged changes"
            effect = "Creates a new Git commit in local repository"
        elif "create_file" in tool:
            target = arguments.get("file_path") or arguments.get("path") or "new file"
            effect = "Creates new text file on local filesystem"
        elif "create_folder" in tool:
            target = arguments.get("folder_path") or arguments.get("path") or "new folder"
            effect = "Creates new folder on local filesystem"
        elif "close_window" in tool:
            target = arguments.get("window_title") or arguments.get("app_name") or "desktop window"
            effect = "Closes application window (unsaved work may be lost)"
        elif "camera" in tool:
            target = "webcam / camera sensor"
            effect = "Captures an image frame using local camera hardware"
        elif "plugin" in tool:
            target = arguments.get("plugin_id") or "plugin"
            effect = "Modifies active plugin status and available tools"
        elif "backup" in tool:
            target = arguments.get("backup_path") or arguments.get("target_path") or "system backup"
            effect = "Modifies or restores persistent database and memory state"
        elif "automation" in tool:
            target = arguments.get("name") or arguments.get("title") or "automation rule"
            effect = "Schedules a persistent background action rule"
        else:
            target = str(arguments.get("path") or arguments.get("target") or "system resource")
            effect = "Performs elevated desktop or network operation"
        return str(target), effect

    def request_confirmation(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        permission_level: PermissionLevel = PermissionLevel.CONFIRM_REQUIRED,
        description: Optional[str] = None,
    ) -> str:
        """Create a pending confirmation request and format unambiguous structured prompt."""
        target, effect = self._deduce_target_and_effects(tool_name, arguments)
        action_title = tool_name.replace("_", " ").title()

        if not description:
            arg_str = ", ".join(f"{k}='{v}'" for k, v in arguments.items()) if arguments else "default parameters"
            description = f"{tool_name}({arg_str})"

        pending = PendingConfirmation(
            action_name=f"tool:{tool_name}",
            tool_name=tool_name,
            arguments=arguments,
            permission_level=permission_level,
            description=description,
        )
        self._pending = pending

        logger.info(
            f"Created confirmation request: {pending.id} for '{tool_name}' ({permission_level.name})",
            event="confirmation_requested",
        )

        param_summary = ", ".join(f"{k}={v}" for k, v in list(arguments.items())[:3]) if arguments else "none"

        return (
            f"JARVIS requires confirmation to proceed (explicit authorization):\n"
            f"• Action: {action_title} [{permission_level.name}]\n"
            f"• Target: {target}\n"
            f"• Parameters: {param_summary}\n"
            f"• Potential Side Effect: {effect}\n\n"
            f"Do you approve this action? (Confirm with 'yes' / 'approve' to proceed, or 'no' / 'cancel' to deny)"
        )

    def is_affirmative(self, text: str) -> bool:
        """Determine if user input expresses explicit approval."""
        clean = re.sub(r"[^\w\s]", "", text.strip().lower())
        words = clean.split()
        if not words:
            return False
        return clean in self.AFFIRMATIVE_TERMS or any(w in self.AFFIRMATIVE_TERMS for w in words)

    def is_negative(self, text: str) -> bool:
        """Determine if user input expresses explicit cancellation."""
        clean = re.sub(r"[^\w\s]", "", text.strip().lower())
        words = clean.split()
        if not words:
            return False
        return clean in self.NEGATIVE_TERMS or any(w in self.NEGATIVE_TERMS for w in words)

    def confirm_pending(self) -> Optional[PendingConfirmation]:
        """Consume and return pending confirmation upon affirmative user response."""
        if not self.has_pending():
            return None
        pending = self._pending
        self._pending = None
        logger.info(f"User approved confirmation {pending.id} for '{pending.tool_name}'", event="confirmation_approved")
        return pending

    def cancel_pending(self) -> Optional[PendingConfirmation]:
        """Cancel and clear pending confirmation upon negative user response or explicit cancel."""
        if not self._pending:
            return None
        pending = self._pending
        self._pending = None
        logger.info(f"User rejected confirmation {pending.id} for '{pending.tool_name}'", event="confirmation_cancelled")
        return pending
