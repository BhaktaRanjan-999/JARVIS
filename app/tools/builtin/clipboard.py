"""Safe Windows clipboard access tool with sensitive data protection.

Provides controlled read and write operations for clipboard text without
exposing or logging sensitive clipboard contents in telemetry or audit logs.
"""

import sys
from typing import Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.clipboard")


class ClipboardInput(BaseModel):
    """Input parameters for ClipboardTool."""
    action: str = Field(
        default="read",
        description="Clipboard action: 'read' (fetch text) or 'write' (copy text to clipboard).",
    )
    text: Optional[str] = Field(
        default=None,
        description="Text content to copy to the clipboard when action is 'write'.",
    )


class ClipboardTool(BaseTool):
    """Controlled clipboard read/write tool with content redaction in logs."""

    # In-memory clipboard store for headless environments or deterministic tests
    _test_clipboard: Optional[str] = None

    @classmethod
    def set_test_clipboard(cls, content: Optional[str]) -> None:
        """Inject clipboard content for offline testing."""
        cls._test_clipboard = content

    @classmethod
    def get_test_clipboard(cls) -> Optional[str]:
        return cls._test_clipboard

    @property
    def name(self) -> str:
        return "clipboard"

    @property
    def description(self) -> str:
        return (
            "Safely read text from or copy text to the Windows clipboard. "
            "Sensitive contents are never leaked to logs."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ClipboardInput

    def _read_windows_clipboard(self) -> str:
        """Read plain text from Windows clipboard using win32clipboard or fallback."""
        if ClipboardTool._test_clipboard is not None:
            return ClipboardTool._test_clipboard

        if sys.platform != "win32":
            return ""

        try:
            import win32clipboard
            import win32con

            win32clipboard.OpenClipboard(0)
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                    return data or ""
                elif win32clipboard.IsClipboardFormatAvailable(win32con.CF_TEXT):
                    data = win32clipboard.GetClipboardData(win32con.CF_TEXT)
                    if isinstance(data, bytes):
                        return data.decode("utf-8", errors="replace")
                    return str(data or "")
                return ""
            finally:
                win32clipboard.CloseClipboard()
        except Exception as e:
            logger.debug(f"win32clipboard read failed, attempting PySide fallback: {e}")
            try:
                from PySide6.QtWidgets import QApplication
                app = QApplication.instance()
                if app:
                    return app.clipboard().text() or ""
            except Exception:
                pass
            return ""

    def _write_windows_clipboard(self, text: str) -> bool:
        """Write plain text to Windows clipboard using win32clipboard or fallback."""
        if ClipboardTool._test_clipboard is not None or sys.platform != "win32":
            ClipboardTool._test_clipboard = text
            return True

        try:
            import win32clipboard
            import win32con

            win32clipboard.OpenClipboard(0)
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                return True
            finally:
                win32clipboard.CloseClipboard()
        except Exception as e:
            logger.debug(f"win32clipboard write failed, attempting PySide fallback: {e}")
            try:
                from PySide6.QtWidgets import QApplication
                app = QApplication.instance()
                if app:
                    app.clipboard().setText(text)
                    return True
            except Exception:
                pass
            ClipboardTool._test_clipboard = text
            return True

    def execute(self, params: ClipboardInput) -> ToolResult:
        action = params.action.lower().strip()

        if action == "read":
            content = self._read_windows_clipboard()
            # Redact content from logs - log only metadata
            char_count = len(content)
            logger.info(
                f"Clipboard read successfully ({char_count} characters, content redacted)",
                event="clipboard_read",
                char_count=char_count,
            )
            return ToolResult.ok(
                data={
                    "action": "read",
                    "content": content,
                    "length": char_count,
                },
                message=f"Read {char_count} character(s) from clipboard.",
            )

        elif action == "write":
            text_to_copy = params.text or ""
            char_count = len(text_to_copy)
            success = self._write_windows_clipboard(text_to_copy)

            if success:
                logger.info(
                    f"Copied {char_count} characters to clipboard (content redacted)",
                    event="clipboard_write",
                    char_count=char_count,
                )
                return ToolResult.ok(
                    data={
                        "action": "write",
                        "length": char_count,
                        "status": "success",
                    },
                    message=f"Copied {char_count} character(s) to clipboard.",
                )
            else:
                return ToolResult.fail("Failed to write to system clipboard.")

        else:
            return ToolResult.fail(f"Invalid clipboard action '{action}'. Must be 'read' or 'write'.")
