"""Windows system volume and multimedia audio control tool.

Provides safe system volume stepping (up/down) and mute toggling using
Windows multimedia virtual key events.
"""

import sys
import time
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.volume_control")

# Windows virtual key codes for volume control
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF


class VolumeControlInput(BaseModel):
    """Input parameters for VolumeControlTool."""
    action: str = Field(
        default="up",
        description="Volume action: 'up' (increase) | 'down' (decrease) | 'mute' | 'unmute' | 'toggle_mute'",
    )
    steps: int = Field(
        default=2,
        ge=1,
        le=20,
        description="Number of volume increment/decrement steps (each step is typically ~2%).",
    )
    dry_run: bool = Field(
        default=False,
        description="Validate parameters without altering actual audio levels.",
    )


class VolumeControlTool(BaseTool):
    """Safe Windows system volume and mute control tool."""

    _last_action: Optional[dict[str, Any]] = None

    @classmethod
    def get_last_action(cls) -> Optional[dict[str, Any]]:
        return cls._last_action

    @classmethod
    def clear_last_action(cls) -> None:
        cls._last_action = None

    @property
    def name(self) -> str:
        return "volume_control"

    @property
    def description(self) -> str:
        return (
            "Adjust system audio volume: increase volume, decrease volume, or mute/unmute audio."
        )

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return VolumeControlInput

    def execute(self, params: VolumeControlInput) -> ToolResult:
        action = params.action.lower().strip()
        steps = params.steps

        VolumeControlTool._last_action = {
            "action": action,
            "steps": steps,
            "dry_run": params.dry_run,
        }

        if action not in ("up", "down", "mute", "unmute", "toggle_mute"):
            return ToolResult.fail(
                f"Invalid volume action '{action}'. Must be 'up', 'down', 'mute', 'unmute', or 'toggle_mute'."
            )

        if params.dry_run or sys.platform != "win32":
            return ToolResult.ok(
                data={"action": action, "steps": steps, "dry_run": True},
                message=f"Volume action '{action}' validated (dry run).",
            )

        try:
            import win32api
            import win32con

            if action == "up":
                for _ in range(steps):
                    win32api.keybd_event(VK_VOLUME_UP, 0, 0, 0)
                    win32api.keybd_event(VK_VOLUME_UP, 0, win32con.KEYEVENTF_KEYUP, 0)
                    time.sleep(0.02)
                msg = f"Increased volume by {steps} step(s)."

            elif action == "down":
                for _ in range(steps):
                    win32api.keybd_event(VK_VOLUME_DOWN, 0, 0, 0)
                    win32api.keybd_event(VK_VOLUME_DOWN, 0, win32con.KEYEVENTF_KEYUP, 0)
                    time.sleep(0.02)
                msg = f"Decreased volume by {steps} step(s)."

            elif action in ("mute", "unmute", "toggle_mute"):
                win32api.keybd_event(VK_VOLUME_MUTE, 0, 0, 0)
                win32api.keybd_event(VK_VOLUME_MUTE, 0, win32con.KEYEVENTF_KEYUP, 0)
                msg = "Toggled system audio mute state."

            logger.info(f"Volume action executed: {action} (steps={steps})", event="volume_adjusted")
            return ToolResult.ok(
                data={"action": action, "steps": steps},
                message=msg,
            )

        except Exception as e:
            logger.error(f"Failed to adjust volume: {e}", event="volume_error")
            return ToolResult.fail(f"Could not adjust system volume: {e}")
