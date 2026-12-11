"""Controlled Windows window management tools.

Provides safe operations for listing, focusing, minimizing, maximizing, restoring,
and closing application windows with safety checks and confirmation tiers.
"""

from datetime import datetime
import os
from pathlib import Path
import sys
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.window_manager")

# Windows API constants
SW_HIDE = 0
SW_MAXIMIZE = 3
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9
WM_CLOSE = 0x0010

# Protected critical system window titles and classes that must not be closed
PROTECTED_WINDOW_TITLES = {
    "program manager",
    "windows input experience",
    "shell_traywnd",
    "taskbar",
    "system settings",
    "start",
}


class WindowInfo(BaseModel):
    """Information representing an application window."""
    hwnd: int
    title: str
    process_id: Optional[int] = None
    process_name: Optional[str] = None
    is_visible: bool = True
    is_minimized: bool = False
    is_maximized: bool = False
    is_active: bool = False


class WindowManagerBackend:
    """Backend abstraction interfacing with Windows Win32 API with test-mock support."""

    _mock_windows: Optional[list[WindowInfo]] = None
    _mock_active_window: Optional[WindowInfo] = None
    _last_action: Optional[dict[str, Any]] = None

    @classmethod
    def set_mock_windows(cls, windows: Optional[list[WindowInfo]]) -> None:
        """Inject mock windows for deterministic offline testing."""
        cls._mock_windows = windows

    @classmethod
    def set_mock_active_window(cls, window: Optional[WindowInfo]) -> None:
        """Inject mock active window for deterministic offline testing."""
        cls._mock_active_window = window

    @classmethod
    def get_last_action(cls) -> Optional[dict[str, Any]]:
        """Retrieve the last window management action recorded (for testing)."""
        return cls._last_action

    @classmethod
    def clear_last_action(cls) -> None:
        cls._last_action = None

    @classmethod
    def list_windows(cls, filter_title: Optional[str] = None, visible_only: bool = True) -> list[WindowInfo]:
        """Enumerate top-level windows matching criteria."""
        if cls._mock_windows is not None:
            results = []
            for w in cls._mock_windows:
                if visible_only and not w.is_visible:
                    continue
                if filter_title and filter_title.lower() not in w.title.lower():
                    continue
                results.append(w)
            return results

        if sys.platform != "win32":
            return []

        try:
            import win32gui
            import win32process
            import psutil

            windows: list[WindowInfo] = []

            def enum_handler(hwnd: int, _lparam: Any) -> bool:
                if visible_only and not win32gui.IsWindowVisible(hwnd):
                    return True

                title = win32gui.GetWindowText(hwnd).strip()
                if not title:
                    return True

                if filter_title and filter_title.lower() not in title.lower():
                    return True

                pid = None
                pname = None
                try:
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    if pid:
                        pname = psutil.Process(pid).name()
                except Exception:
                    pass

                # Check placement
                placement = win32gui.GetWindowPlacement(hwnd)
                is_min = placement[1] == 2  # SW_SHOWMINIMIZED
                is_max = placement[1] == 3  # SW_SHOWMAXIMIZED

                windows.append(
                    WindowInfo(
                        hwnd=hwnd,
                        title=title,
                        process_id=pid,
                        process_name=pname,
                        is_visible=bool(win32gui.IsWindowVisible(hwnd)),
                        is_minimized=is_min,
                        is_maximized=is_max,
                    )
                )
                return True

            win32gui.EnumWindows(enum_handler, None)
            return windows

        except Exception as e:
            logger.warning(f"Error enumerating windows: {e}", event="enum_windows_error")
            return []

    @classmethod
    def find_target_window(cls, title: Optional[str] = None, hwnd: Optional[int] = None) -> Optional[WindowInfo]:
        """Locate a single target window by explicit HWND or title substring match."""
        all_windows = cls.list_windows(visible_only=False)
        if hwnd is not None:
            for w in all_windows:
                if w.hwnd == hwnd:
                    return w
            return None

        if title:
            needle = title.strip().lower()
            # Try exact match first
            for w in all_windows:
                if w.title.lower() == needle:
                    return w
            # Try substring match
            for w in all_windows:
                if needle in w.title.lower():
                    return w

            # Try process name match if no title match
            for w in all_windows:
                if w.process_name:
                    pname = w.process_name.lower()
                    if needle in pname or f"{needle}.exe" == pname or Path(pname).stem == needle:
                        return w

        return None


    @classmethod
    def get_active_window(cls) -> Optional[WindowInfo]:
        """Retrieve the currently focused/active desktop window."""
        if cls._mock_active_window is not None:
            return cls._mock_active_window
        if cls._mock_windows:
            for w in cls._mock_windows:
                if w.is_active:
                    return w
            return cls._mock_windows[0] if cls._mock_windows else None

        if sys.platform != "win32":
            return None

        try:
            import win32gui
            import win32process
            import psutil

            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return None

            title = win32gui.GetWindowText(hwnd).strip()
            pid = None
            pname = None
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid:
                    pname = psutil.Process(pid).name()
            except Exception:
                pass

            placement = win32gui.GetWindowPlacement(hwnd)
            is_min = placement[1] == 2
            is_max = placement[1] == 3

            return WindowInfo(
                hwnd=hwnd,
                title=title,
                process_id=pid,
                process_name=pname,
                is_visible=bool(win32gui.IsWindowVisible(hwnd)),
                is_minimized=is_min,
                is_maximized=is_max,
                is_active=True,
            )
        except Exception as e:
            logger.warning(f"Error getting active window: {e}", event="get_active_window_error")
            return None

    @classmethod
    def focus_window(cls, hwnd: int, dry_run: bool = False) -> bool:
        cls._last_action = {"action": "focus", "hwnd": hwnd, "dry_run": dry_run}
        if dry_run or cls._mock_windows is not None or sys.platform != "win32":
            return True

        try:
            import win32gui
            import win32con
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            return True
        except Exception as e:
            logger.warning(f"Could not focus window {hwnd}: {e}", event="focus_error")
            return False

    @classmethod
    def set_window_state(cls, hwnd: int, state: str, dry_run: bool = False) -> bool:
        cls._last_action = {"action": state, "hwnd": hwnd, "dry_run": dry_run}
        if dry_run or cls._mock_windows is not None or sys.platform != "win32":
            return True

        try:
            import win32gui
            cmd_map = {
                "minimize": SW_MINIMIZE,
                "maximize": SW_MAXIMIZE,
                "restore": SW_RESTORE,
            }
            cmd = cmd_map.get(state)
            if cmd is not None:
                win32gui.ShowWindow(hwnd, cmd)
                return True
            return False
        except Exception as e:
            logger.warning(f"Could not set window {hwnd} to {state}: {e}", event="set_state_error")
            return False

    @classmethod
    def close_window(cls, hwnd: int, dry_run: bool = False) -> bool:
        cls._last_action = {"action": "close", "hwnd": hwnd, "dry_run": dry_run}
        if dry_run or cls._mock_windows is not None or sys.platform != "win32":
            return True

        try:
            import win32gui
            win32gui.PostMessage(hwnd, WM_CLOSE, 0, 0)
            return True
        except Exception as e:
            logger.warning(f"Could not close window {hwnd}: {e}", event="close_error")
            return False


# --- Tool Input Schemas ---

class ListWindowsInput(BaseModel):
    """Input parameters for listing windows."""
    filter_title: Optional[str] = Field(default=None, description="Optional title substring to filter windows")
    visible_only: bool = Field(default=True, description="Whether to include only visible top-level windows")


class WindowActionInput(BaseModel):
    """Input parameters for target window actions (focus, minimize, maximize, restore, close)."""
    title: Optional[str] = Field(default=None, description="Title substring of the window to target")
    hwnd: Optional[int] = Field(default=None, description="Explicit HWND handle of the window to target")
    dry_run: bool = Field(default=False, description="Simulate the action without manipulating actual windows")


# --- Tool Implementations ---

class ListWindowsTool(BaseTool):
    """Lists visible or filtered top-level desktop windows."""

    @property
    def name(self) -> str:
        return "list_windows"

    @property
    def description(self) -> str:
        return "List open top-level application windows with their titles, window handles (HWND), and process IDs."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListWindowsInput

    def execute(self, params: ListWindowsInput) -> ToolResult:
        windows = WindowManagerBackend.list_windows(
            filter_title=params.filter_title,
            visible_only=params.visible_only,
        )
        return ToolResult.ok(
            data={
                "windows": [w.model_dump() for w in windows],
                "count": len(windows),
            },
            message=f"Found {len(windows)} open window(s).",
        )


class FocusWindowTool(BaseTool):
    """Brings an application window to the foreground."""

    @property
    def name(self) -> str:
        return "focus_window"

    @property
    def description(self) -> str:
        return "Bring a specific window to the foreground and focus it by title or window handle (HWND)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return WindowActionInput

    def execute(self, params: WindowActionInput) -> ToolResult:
        target = WindowManagerBackend.find_target_window(title=params.title, hwnd=params.hwnd)
        if not target:
            return ToolResult.fail(
                f"Window not found matching title='{params.title}' or hwnd={params.hwnd}."
            )

        success = WindowManagerBackend.focus_window(target.hwnd, dry_run=params.dry_run)
        if success:
            return ToolResult.ok(
                data={"hwnd": target.hwnd, "title": target.title, "action": "focus", "dry_run": params.dry_run},
                message=f"Focused window '{target.title}'.",
            )
        return ToolResult.fail(f"Failed to focus window '{target.title}'.")


class MinimizeWindowTool(BaseTool):
    """Minimizes an application window."""

    @property
    def name(self) -> str:
        return "minimize_window"

    @property
    def description(self) -> str:
        return "Minimize a specific application window to the taskbar by title or window handle (HWND)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return WindowActionInput

    def execute(self, params: WindowActionInput) -> ToolResult:
        target = WindowManagerBackend.find_target_window(title=params.title, hwnd=params.hwnd)
        if not target:
            return ToolResult.fail(
                f"Window not found matching title='{params.title}' or hwnd={params.hwnd}."
            )

        success = WindowManagerBackend.set_window_state(target.hwnd, "minimize", dry_run=params.dry_run)
        if success:
            return ToolResult.ok(
                data={"hwnd": target.hwnd, "title": target.title, "action": "minimize", "dry_run": params.dry_run},
                message=f"Minimized window '{target.title}'.",
            )
        return ToolResult.fail(f"Failed to minimize window '{target.title}'.")


class MaximizeWindowTool(BaseTool):
    """Maximizes an application window."""

    @property
    def name(self) -> str:
        return "maximize_window"

    @property
    def description(self) -> str:
        return "Maximize a specific application window to fill the screen by title or window handle (HWND)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return WindowActionInput

    def execute(self, params: WindowActionInput) -> ToolResult:
        target = WindowManagerBackend.find_target_window(title=params.title, hwnd=params.hwnd)
        if not target:
            return ToolResult.fail(
                f"Window not found matching title='{params.title}' or hwnd={params.hwnd}."
            )

        success = WindowManagerBackend.set_window_state(target.hwnd, "maximize", dry_run=params.dry_run)
        if success:
            return ToolResult.ok(
                data={"hwnd": target.hwnd, "title": target.title, "action": "maximize", "dry_run": params.dry_run},
                message=f"Maximized window '{target.title}'.",
            )
        return ToolResult.fail(f"Failed to maximize window '{target.title}'.")


class RestoreWindowTool(BaseTool):
    """Restores a minimized or maximized application window to its normal state."""

    @property
    def name(self) -> str:
        return "restore_window"

    @property
    def description(self) -> str:
        return "Restore a minimized or maximized window to its normal geometry by title or window handle (HWND)."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return WindowActionInput

    def execute(self, params: WindowActionInput) -> ToolResult:
        target = WindowManagerBackend.find_target_window(title=params.title, hwnd=params.hwnd)
        if not target:
            return ToolResult.fail(
                f"Window not found matching title='{params.title}' or hwnd={params.hwnd}."
            )

        success = WindowManagerBackend.set_window_state(target.hwnd, "restore", dry_run=params.dry_run)
        if success:
            return ToolResult.ok(
                data={"hwnd": target.hwnd, "title": target.title, "action": "restore", "dry_run": params.dry_run},
                message=f"Restored window '{target.title}'.",
            )
        return ToolResult.fail(f"Failed to restore window '{target.title}'.")


class CloseWindowTool(BaseTool):
    """Closes an application window gracefully (requires CONFIRM_REQUIRED permission)."""

    @property
    def name(self) -> str:
        return "close_window"

    @property
    def description(self) -> str:
        return "Close an open application window gracefully by posting a close message. Requires user confirmation."

    @property
    def required_permission(self) -> PermissionLevel:
        # Crucial security requirement: closing windows requires confirmation
        return PermissionLevel.CONFIRM_REQUIRED

    @property
    def input_schema(self) -> Type[BaseModel]:
        return WindowActionInput

    def execute(self, params: WindowActionInput) -> ToolResult:
        target = WindowManagerBackend.find_target_window(title=params.title, hwnd=params.hwnd)
        if not target:
            return ToolResult.fail(
                f"Window not found matching title='{params.title}' or hwnd={params.hwnd}."
            )

        # Safety check: Prevent closing critical system windows
        clean_title = target.title.strip().lower()
        if any(protected in clean_title for protected in PROTECTED_WINDOW_TITLES):
            msg = f"Cannot close critical system window '{target.title}'."
            logger.warning(msg, event="protected_window_close_blocked", title=target.title)
            return ToolResult.fail(msg)

        success = WindowManagerBackend.close_window(target.hwnd, dry_run=params.dry_run)
        if success:
            return ToolResult.ok(
                data={"hwnd": target.hwnd, "title": target.title, "action": "close", "dry_run": params.dry_run},
                message=f"Window '{target.title}' closed successfully.",
            )
        return ToolResult.fail(f"Failed to close window '{target.title}'.")


class GetActiveWindowInput(BaseModel):
    """Input parameters for retrieving the active foreground window."""
    pass


class GetActiveWindowTool(BaseTool):
    """Retrieves metadata of the currently focused/active desktop window."""

    @property
    def name(self) -> str:
        return "get_active_window"

    @property
    def description(self) -> str:
        return "Get detailed metadata (title, HWND, PID, process name, state) of the currently focused desktop window."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return GetActiveWindowInput

    def execute(self, params: GetActiveWindowInput) -> ToolResult:
        active = WindowManagerBackend.get_active_window()
        if not active:
            return ToolResult.fail("Could not detect any active foreground window.")

        return ToolResult.ok(
            data=active.model_dump(),
            message=f"Active window: '{active.title}' (HWND: {active.hwnd}, PID: {active.process_id}).",
        )
