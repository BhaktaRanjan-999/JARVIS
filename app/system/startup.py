"""Windows auto-startup manager using HKEY_CURRENT_USER Run registry key.

Operates with standard user permissions without requiring administrator rights.
Ensures silent startup on Windows login without console window flashes.
"""

from pathlib import Path
import sys
from typing import Optional
from app.config.paths import get_resource_dir
from app.logging import get_logger

logger = get_logger("system.startup")

REG_RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


class WindowsStartupManager:
    """Manages Windows startup registry entry under HKCU (Current User)."""

    def __init__(self, app_name: str = "JARVIS", script_path: Optional[Path] = None):
        self.app_name = app_name
        self.script_path = (script_path or (get_resource_dir() / "main.py")).resolve()

    def _get_python_executable(self) -> str:
        """Determine appropriate Python binary (prefers pythonw.exe to prevent console flash)."""
        current_exe = Path(sys.executable)
        pythonw_exe = current_exe.parent / "pythonw.exe"
        if pythonw_exe.exists():
            return str(pythonw_exe)
        return str(current_exe)

    def get_launch_command(self, extra_args: str = "--minimized") -> str:
        """Construct quoted launch command line for Windows registry."""
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}"'
        else:
            python_exe = self._get_python_executable()
            cmd = f'"{python_exe}" "{self.script_path}"'
        if extra_args:
            cmd += f" {extra_args}"
        return cmd

    def is_startup_enabled(self) -> bool:
        """Check whether JARVIS is configured to launch with Windows."""
        if sys.platform != "win32":
            logger.debug("Non-Windows platform detected; startup is disabled", event="startup_check")
            return False

        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, self.app_name)
                return bool(val)
        except FileNotFoundError:
            return False
        except OSError as e:
            logger.warning(f"Failed to query startup registry key: {e}", event="startup_query_failed")
            return False

    def get_startup_command(self) -> Optional[str]:
        """Retrieve registered startup command string if present."""
        if sys.platform != "win32":
            return None

        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_READ) as key:
                val, _ = winreg.QueryValueEx(key, self.app_name)
                return str(val)
        except (FileNotFoundError, OSError):
            return None

    def enable_startup(self, extra_args: str = "--minimized") -> bool:
        """Register JARVIS under HKCU Run key for current Windows user."""
        if sys.platform != "win32":
            logger.warning("Auto-startup can only be configured on Windows.", event="startup_unsupported")
            return False

        import winreg
        command = self.get_launch_command(extra_args)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, self.app_name, 0, winreg.REG_SZ, command)
            logger.info(f"Registered Windows auto-startup: {command}", event="startup_enabled")
            return True
        except OSError as e:
            logger.error(f"Failed to enable Windows auto-startup: {e}", event="startup_enable_failed")
            return False

    def disable_startup(self) -> bool:
        """Remove JARVIS from HKCU Run key."""
        if sys.platform != "win32":
            return False

        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_RUN_PATH, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, self.app_name)
            logger.info("Removed Windows auto-startup entry.", event="startup_disabled")
            return True
        except FileNotFoundError:
            logger.debug("Startup registry entry was not present.", event="startup_already_disabled")
            return True
        except OSError as e:
            logger.error(f"Failed to disable Windows auto-startup: {e}", event="startup_disable_failed")
            return False

    def toggle_startup(self, extra_args: str = "--minimized") -> bool:
        """Toggle startup state and return new state."""
        if self.is_startup_enabled():
            self.disable_startup()
            return False
        else:
            self.enable_startup(extra_args)
            return True
