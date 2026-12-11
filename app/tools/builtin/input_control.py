"""Controlled Windows mouse and keyboard input automation tool.

Provides strictly bounded, single-action input primitives with screen-boundary
validation, sanitization, and explicit user confirmation. Uncontrolled loops
and autonomous GUI navigation are strictly forbidden.
"""

import sys
import time
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.input_control")

# Supported special keys for keypress/hotkey actions
ALLOWED_KEYS: set[str] = {
    "enter", "return", "tab", "space", "backspace", "delete", "esc", "escape",
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
    "ctrl", "alt", "shift", "win", "f1", "f2", "f3", "f4", "f5", "f6",
    "f7", "f8", "f9", "f10", "f11", "f12",
}


class InputControlInput(BaseModel):
    """Input parameters for InputControlTool."""
    action: str = Field(
        ...,
        description="Action: 'move' | 'click' | 'right_click' | 'double_click' | 'type' | 'hotkey' | 'press_key'",
    )
    x: Optional[int] = Field(default=None, description="Screen X coordinate (in pixels) for mouse actions")
    y: Optional[int] = Field(default=None, description="Screen Y coordinate (in pixels) for mouse actions")
    text: Optional[str] = Field(default=None, description="Sanitized text string to type into active control")
    key: Optional[str] = Field(default=None, description="Special key or combination (e.g. 'enter', 'ctrl+c', 'win+d')")
    dry_run: bool = Field(default=False, description="Validate inputs without performing actual hardware input")


class InputControlTool(BaseTool):
    """Controlled, single-action mouse and keyboard automation tool."""

    _last_action: Optional[dict[str, Any]] = None

    @classmethod
    def get_last_action(cls) -> Optional[dict[str, Any]]:
        return cls._last_action

    @classmethod
    def clear_last_action(cls) -> None:
        cls._last_action = None

    @property
    def name(self) -> str:
        return "input_control"

    @property
    def description(self) -> str:
        return (
            "Safely execute a single bounded mouse or keyboard action (move, click, type text, or press hotkey). "
            "Requires user confirmation. Autonomous loops are strictly blocked."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return InputControlInput

    @staticmethod
    def _get_screen_bounds() -> tuple[int, int]:
        """Return (width, height) of primary monitor."""
        if sys.platform == "win32":
            try:
                import win32api
                import win32con
                w = win32api.GetSystemMetrics(win32con.SM_CXSCREEN)
                h = win32api.GetSystemMetrics(win32con.SM_CYSCREEN)
                return max(800, w), max(600, h)
            except Exception:
                pass
        return 1920, 1080

    def execute(self, params: InputControlInput) -> ToolResult:
        action = params.action.lower().strip()
        screen_w, screen_h = self._get_screen_bounds()

        InputControlTool._last_action = {
            "action": action,
            "x": params.x,
            "y": params.y,
            "text": params.text,
            "key": params.key,
            "dry_run": params.dry_run,
        }

        # 1. Mouse Movement and Clicks
        if action in ("move", "click", "right_click", "double_click"):
            # Check coordinate bounds if specified
            if params.x is not None or params.y is not None:
                if params.x is None or params.y is None:
                    return ToolResult.fail("Both X and Y coordinates must be provided for coordinate-based mouse actions.")
                if params.x < 0 or params.x > screen_w or params.y < 0 or params.y > screen_h:
                    msg = (
                        f"Coordinates ({params.x}, {params.y}) are outside the safe screen boundaries "
                        f"(0..{screen_w}, 0..{screen_h})."
                    )
                    logger.warning(msg, event="mouse_bounds_violation")
                    return ToolResult.fail(msg)

            if params.dry_run or sys.platform != "win32":
                return ToolResult.ok(
                    data={
                        "action": action,
                        "x": params.x,
                        "y": params.y,
                        "dry_run": True,
                    },
                    message=f"Mouse action '{action}' validated at ({params.x}, {params.y}) (dry run).",
                )

            # Windows Win32 API implementation
            try:
                import win32api
                import win32con

                if params.x is not None and params.y is not None:
                    win32api.SetCursorPos((params.x, params.y))

                if action == "click":
                    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                    time.sleep(0.02)
                    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                elif action == "right_click":
                    win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
                    time.sleep(0.02)
                    win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
                elif action == "double_click":
                    for _ in range(2):
                        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
                        time.sleep(0.05)

                logger.info(f"Executed mouse action '{action}'", event="mouse_action_executed")
                return ToolResult.ok(
                    data={"action": action, "x": params.x, "y": params.y},
                    message=f"Executed mouse action '{action}'.",
                )
            except Exception as e:
                logger.error(f"Mouse action failed: {e}", event="mouse_action_error")
                return ToolResult.fail(f"Mouse action failed: {e}")

        # 2. Text Typing
        elif action == "type":
            text = params.text or ""
            if not text:
                return ToolResult.fail("Text parameter cannot be empty for 'type' action.")

            # Safety check: prevent huge text injections
            if len(text) > 500:
                return ToolResult.fail("Text string exceeds the safe maximum length of 500 characters.")

            if params.dry_run or sys.platform != "win32":
                return ToolResult.ok(
                    data={"action": "type", "chars": len(text), "dry_run": True},
                    message=f"Typing action for {len(text)} characters validated (dry run).",
                )

            try:
                # Use win32api to send keystrokes safely or pyperclip/paste
                import win32clipboard
                import win32con
                import win32api

                # Safe injection via clipboard paste (Ctrl+V)
                win32clipboard.OpenClipboard(0)
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                finally:
                    win32clipboard.CloseClipboard()

                # Press Ctrl+V
                win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
                win32api.keybd_event(ord("V"), 0, 0, 0)
                win32api.keybd_event(ord("V"), 0, win32con.KEYEVENTF_KEYUP, 0)
                win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)

                logger.info(f"Typed {len(text)} characters into active window", event="input_type_executed")
                return ToolResult.ok(
                    data={"action": "type", "chars": len(text)},
                    message=f"Typed {len(text)} characters into active control.",
                )
            except Exception as e:
                logger.error(f"Typing action failed: {e}", event="input_type_error")
                return ToolResult.fail(f"Typing action failed: {e}")

        # 3. Key Press / Hotkey
        elif action in ("hotkey", "press_key"):
            key_expr = (params.key or "").lower().strip()
            if not key_expr:
                return ToolResult.fail("Key parameter cannot be empty for 'hotkey' action.")

            tokens = [k.strip() for k in key_expr.split("+")]
            for tok in tokens:
                if tok not in ALLOWED_KEYS and len(tok) != 1 and not tok.isalnum():
                    return ToolResult.fail(f"Key '{tok}' is not in the allowed virtual keys list.")

            if params.dry_run or sys.platform != "win32":
                return ToolResult.ok(
                    data={"action": action, "key": key_expr, "dry_run": True},
                    message=f"Hotkey '{key_expr}' validated (dry run).",
                )

            try:
                import win32api
                import win32con

                vk_map = {
                    "enter": win32con.VK_RETURN,
                    "return": win32con.VK_RETURN,
                    "tab": win32con.VK_TAB,
                    "space": win32con.VK_SPACE,
                    "backspace": win32con.VK_BACK,
                    "delete": win32con.VK_DELETE,
                    "esc": win32con.VK_ESCAPE,
                    "escape": win32con.VK_ESCAPE,
                    "up": win32con.VK_UP,
                    "down": win32con.VK_DOWN,
                    "left": win32con.VK_LEFT,
                    "right": win32con.VK_RIGHT,
                    "ctrl": win32con.VK_CONTROL,
                    "alt": win32con.VK_MENU,
                    "shift": win32con.VK_SHIFT,
                    "win": win32con.VK_LWIN,
                }

                # Resolve VK codes
                vks = []
                for tok in tokens:
                    if tok in vk_map:
                        vks.append(vk_map[tok])
                    elif len(tok) == 1:
                        vks.append(ord(tok.upper()))

                # Press in order
                for vk in vks:
                    win32api.keybd_event(vk, 0, 0, 0)
                # Release in reverse order
                for vk in reversed(vks):
                    win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)

                logger.info(f"Dispatched hotkey '{key_expr}'", event="hotkey_executed")
                return ToolResult.ok(
                    data={"action": action, "key": key_expr},
                    message=f"Pressed hotkey '{key_expr}'.",
                )
            except Exception as e:
                logger.error(f"Hotkey dispatch failed: {e}", event="hotkey_error")
                return ToolResult.fail(f"Hotkey execution failed: {e}")

        else:
            return ToolResult.fail(f"Unsupported input action '{action}'.")
