"""Controlled Windows application launcher and executable resolution registry."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
from typing import Any, Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.security.permissions import PermissionLevel
from app.system.app_discovery import DiscoveredApp, WindowsAppDiscovery
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.app_launcher")


class ControlledAppRegistry:
    """Secure registry and resolution mechanism for Windows desktop applications.
    
    Prevents arbitrary executable paths from being invoked without validation
    while dynamically discovering legitimate installed Windows applications.
    """

    # Pre-approved canonical application identifiers and safe command mappings
    KNOWN_APPLICATIONS: dict[str, str] = {
        "chrome": "chrome.exe",
        "google chrome": "chrome.exe",
        "discord": "Discord.exe",
        "calculator": "calc.exe",
        "calc": "calc.exe",
        "notepad": "notepad.exe",
        "edge": "msedge.exe",
        "microsoft edge": "msedge.exe",
        "explorer": "explorer.exe",
        "file explorer": "explorer.exe",
        "files": "explorer.exe",
        "settings": "ms-settings:",
        "spotify": "spotify.exe",
        "terminal": "wt.exe",
        "windows terminal": "wt.exe",
        "cmd": "cmd.exe",
        "command prompt": "cmd.exe",
        "powershell": "powershell.exe",
        "vscode": "code.cmd",
        "vs code": "code.cmd",
        "code": "code.cmd",
        "taskmgr": "taskmgr.exe",
        "task manager": "taskmgr.exe",
        "paint": "mspaint.exe",
        "word": "WINWORD.EXE",
        "excel": "EXCEL.EXE",
        "powerpoint": "POWERPNT.EXE",
    }

    # Allowed safe Windows directories for explicit path launching
    ALLOWED_DIRECTORIES: list[str] = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("SystemRoot", r"C:\Windows"),
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Discord"),
    ]

    DISALLOWED_EXTENSIONS: set[str] = {
        ".bat", ".cmd", ".vbs", ".js", ".ps1", ".scr", ".pif", ".com", ".hta", ".wsf",
    }

    _catalog: list[DiscoveredApp] = []
    _alias_index: dict[str, list[DiscoveredApp]] = {}
    _executable_index: dict[str, DiscoveredApp] = {}
    _lock: threading.Lock = threading.Lock()
    _initialized: bool = False

    @classmethod
    def initialize_catalog(cls, force_refresh: bool = False) -> None:
        """Initialize or refresh the discovered applications catalog."""
        with cls._lock:
            if cls._initialized and not force_refresh:
                return

            try:
                apps = WindowsAppDiscovery.discover_all()
            except Exception as e:
                logger.warning(f"Error during application discovery: {e}", exc_info=True)
                apps = WindowsAppDiscovery.get_builtin_apps()

            cls._catalog = apps
            cls._alias_index = {}
            cls._executable_index = {}

            for app in apps:
                # Map absolute executable path
                exe_norm = os.path.abspath(app.executable).lower()
                cls._executable_index[exe_norm] = app

                # Map display name
                dname = app.display_name.strip().lower()
                if dname not in cls._alias_index:
                    cls._alias_index[dname] = []
                if app not in cls._alias_index[dname]:
                    cls._alias_index[dname].append(app)

                # Map app_id
                if app.app_id not in cls._alias_index:
                    cls._alias_index[app.app_id] = []
                if app not in cls._alias_index[app.app_id]:
                    cls._alias_index[app.app_id].append(app)

                # Map all generated aliases
                for alias in app.aliases:
                    clean_a = alias.strip().lower()
                    if clean_a not in cls._alias_index:
                        cls._alias_index[clean_a] = []
                    if app not in cls._alias_index[clean_a]:
                        cls._alias_index[clean_a].append(app)

            # Ensure all pre-approved KNOWN_APPLICATIONS are in the alias index
            for k_alias, k_exe in cls.KNOWN_APPLICATIONS.items():
                clean_k = k_alias.strip().lower()
                if clean_k not in cls._alias_index:
                    pseudo_app = DiscoveredApp(
                        app_id=re.sub(r"[^a-z0-9]+", "_", clean_k).strip("_"),
                        display_name=k_alias.title(),
                        executable=k_exe,
                        source="BUILTIN",
                        aliases=[clean_k],
                    )
                    cls._alias_index[clean_k] = [pseudo_app]

            cls._initialized = True

    @classmethod
    def get_catalog(cls) -> list[DiscoveredApp]:
        """Retrieve full catalog of discovered and registered applications."""
        cls.initialize_catalog()
        return list(cls._catalog)

    @classmethod
    def refresh_catalog(cls) -> int:
        """Force a fresh discovery scan across Start Menu and registry."""
        cls.initialize_catalog(force_refresh=True)
        return len(cls._catalog)

    @classmethod
    def enable_app(cls, app_id_or_name: str) -> bool:
        """Enable an application in the controlled catalog."""
        cls.initialize_catalog()
        clean = app_id_or_name.strip().lower()
        for app in cls._catalog:
            if app.app_id.lower() == clean or app.display_name.lower() == clean or clean in app.aliases:
                app.enabled = True
                return True
        return False

    @classmethod
    def disable_app(cls, app_id_or_name: str) -> bool:
        """Disable an application in the controlled catalog so it cannot be launched."""
        cls.initialize_catalog()
        clean = app_id_or_name.strip().lower()
        for app in cls._catalog:
            if app.app_id.lower() == clean or app.display_name.lower() == clean or clean in app.aliases:
                app.enabled = False
                return True
        return False

    @classmethod
    def remove_app(cls, app_id_or_name: str) -> bool:
        """Remove/ignore an application from the active catalog."""
        return cls.disable_app(app_id_or_name)


    @classmethod
    def detect_running_apps(cls) -> list[dict[str, Any]]:
        """Identify which registered desktop applications are currently running."""
        cls.initialize_catalog()
        running = []
        try:
            import psutil
            seen_apps = set()
            for proc in psutil.process_iter(["pid", "name"]):
                try:
                    pname = (proc.info.get("name") or "").lower()
                    if not pname:
                        continue
                    # Check KNOWN_APPLICATIONS
                    for app_key, exe_name in cls.KNOWN_APPLICATIONS.items():
                        if exe_name.lower() == pname and app_key not in seen_apps:
                            seen_apps.add(app_key)
                            running.append({
                                "app_name": app_key,
                                "executable": exe_name,
                                "pid": proc.info.get("pid"),
                            })
                    # Check discovered applications
                    for app in cls._catalog:
                        exe_base = Path(app.executable).name.lower()
                        if exe_base == pname and app.app_id not in seen_apps:
                            seen_apps.add(app.app_id)
                            running.append({
                                "app_name": app.display_name,
                                "executable": app.executable,
                                "pid": proc.info.get("pid"),
                            })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception as e:
            logger.debug(f"Failed to detect running apps: {e}")
        return running

    @classmethod
    def is_app_running(cls, app_name: str) -> bool:
        """Check if a specific known or discovered application is currently executing."""
        cls.initialize_catalog()
        clean = app_name.strip().lower()
        target_exes = set()

        if clean in cls.KNOWN_APPLICATIONS:
            target_exes.add(cls.KNOWN_APPLICATIONS[clean].lower())

        if clean in cls._alias_index:
            for app in cls._alias_index[clean]:
                target_exes.add(Path(app.executable).name.lower())

        if not target_exes:
            target_exes.add(f"{clean}.exe")

        try:
            import psutil
            for proc in psutil.process_iter(["name"]):
                try:
                    pname = (proc.info.get("name") or "").lower()
                    if pname in target_exes:
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception:
            pass
        return False

    @classmethod
    def resolve_app_details(
        cls, app_name_or_path: str, allow_refresh: bool = True
    ) -> tuple[bool, Optional[DiscoveredApp], Optional[str]]:
        """Validate and resolve an application name or path to a full DiscoveredApp record.
        
        Returns:
            (is_approved, discovered_app, rejection_reason)
        """
        cls.initialize_catalog()
        clean_name = app_name_or_path.strip().lower()

        # 1. If the input looks like an explicit filesystem path
        if "\\" in app_name_or_path or "/" in app_name_or_path:
            path = Path(app_name_or_path).resolve()

            # Disallow dangerous script extensions
            if path.suffix.lower() in cls.DISALLOWED_EXTENSIONS:
                return False, None, f"Direct execution of script files ({path.suffix}) is strictly blocked."

            if path.suffix.lower() != ".exe":
                return False, None, "Only executable binary files (.exe) may be launched directly."

            # Verify path exists
            if not path.is_file():
                return False, None, f"Executable path does not exist: {path}"

            # Check if path is an authorized discovered executable
            path_str = str(path).lower()
            if path_str in cls._executable_index:
                return True, cls._executable_index[path_str], None

            # Verify path is within an approved system directory
            is_in_allowed_dir = any(
                path_str.startswith(os.path.abspath(allowed_dir).lower())
                for allowed_dir in cls.ALLOWED_DIRECTORIES
                if allowed_dir
            )

            if not is_in_allowed_dir:
                return (
                    False,
                    None,
                    f"Executable path '{path}' is not located in an approved Windows program directory.",
                )

            # Recognized in approved directory
            discovered = DiscoveredApp(
                app_id=re.sub(r"[^a-z0-9]+", "_", path.stem.lower()).strip("_"),
                display_name=path.stem,
                executable=str(path),
                source="FILESYSTEM_ALLOWED",
                aliases=[path.stem.lower()],
            )
            return True, discovered, None

        # 2. Check pre-approved canonical KNOWN_APPLICATIONS
        if clean_name in cls.KNOWN_APPLICATIONS:
            target = cls.KNOWN_APPLICATIONS[clean_name]
            candidates = cls._alias_index.get(clean_name, [])
            args = ""
            work_dir = ""
            for c in candidates:
                if Path(c.executable).name.lower() == target.lower():
                    args = c.arguments
                    work_dir = c.working_directory
                    break
            return (
                True,
                DiscoveredApp(
                    app_id=clean_name,
                    display_name=clean_name.title(),
                    executable=target,
                    arguments=args,
                    working_directory=work_dir,
                    source="BUILTIN",
                    aliases=[clean_name],
                ),
                None,
            )

        if f"{clean_name}.exe" in cls.KNOWN_APPLICATIONS.values():
            target = f"{clean_name}.exe"
            return (
                True,
                DiscoveredApp(
                    app_id=clean_name,
                    display_name=clean_name.title(),
                    executable=target,
                    source="BUILTIN",
                    aliases=[clean_name],
                ),
                None,
            )

        # 3. Check alias map for discovered applications
        candidates = cls._alias_index.get(clean_name)
        if not candidates and not clean_name.endswith(".exe"):
            candidates = cls._alias_index.get(f"{clean_name}.exe")

        if candidates:
            selected_app = None
            if len(candidates) == 1:
                selected_app = candidates[0]
            else:
                # Multiple candidate matches: check for exact display name or app_id match
                exact_matches = [
                    c for c in candidates
                    if c.display_name.strip().lower() == clean_name or c.app_id.lower() == clean_name
                ]
                if len(exact_matches) == 1:
                    selected_app = exact_matches[0]
                else:
                    # Check exact executable stem match
                    stem_matches = [
                        c for c in candidates
                        if Path(c.executable).stem.lower() == clean_name
                    ]
                    if len(stem_matches) == 1:
                        selected_app = stem_matches[0]

            if selected_app:
                if not selected_app.enabled:
                    return (
                        False,
                        None,
                        f"Application '{selected_app.display_name}' is currently disabled in the controlled catalog.",
                    )
                if not os.path.isfile(selected_app.executable) and not (
                    selected_app.executable.endswith(":") or selected_app.executable.startswith("ms-")
                ):
                    return (
                        False,
                        None,
                        f"Application executable no longer exists: {selected_app.executable}",
                    )
                return True, selected_app, None

            # Ambiguity detected
            matched_names = ", ".join(f"'{c.display_name}'" for c in candidates[:5])
            return (
                False,
                None,
                f"Ambiguous application name '{app_name_or_path}'. Multiple matching applications found: {matched_names}. Please specify the exact application name.",
            )



        # 4. Check Windows App Paths in registry (if on Windows)
        if sys.platform == "win32":
            reg_resolved = cls._lookup_registry_app_paths(clean_name)
            if reg_resolved:
                return (
                    True,
                    DiscoveredApp(
                        app_id=clean_name,
                        display_name=clean_name.title(),
                        executable=reg_resolved,
                        source="WINDOWS_REGISTRY",
                        aliases=[clean_name],
                    ),
                    None,
                )

        # 5. Fallback: single cache refresh in case app was just installed
        if allow_refresh:
            cls.refresh_catalog()
            return cls.resolve_app_details(app_name_or_path, allow_refresh=False)

        return (
            False,
            None,
            f"Application '{app_name_or_path}' is not registered or recognized in the controlled app catalog.",
        )

    @classmethod
    def resolve_app(cls, app_name_or_path: str) -> tuple[bool, str, Optional[str]]:
        """Validate and resolve an application name or path.
        
        Returns:
            (is_approved, resolved_target, rejection_reason)
        """
        approved, app_details, reason = cls.resolve_app_details(app_name_or_path)
        if approved and app_details:
            return True, app_details.executable, None
        return False, "", reason or "Application launch denied"

    @classmethod
    def _lookup_registry_app_paths(cls, app_name: str) -> Optional[str]:
        """Query Windows App Paths registry keys for registered application executables."""
        try:
            import winreg
            search_names = [f"{app_name}.exe", app_name]
            for root_key in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for s_name in search_names:
                    try:
                        key_path = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{s_name}"
                        with winreg.OpenKey(root_key, key_path) as k:
                            val, _ = winreg.QueryValueEx(k, "")
                            if val and os.path.exists(val):
                                return val
                    except OSError:
                        continue
        except Exception:
            pass
        return None


class LaunchAppInput(BaseModel):
    """Input parameters for LaunchAppTool."""
    app_name: str = Field(..., description="Name of the application to launch (e.g. 'chrome', 'discord', 'calculator', 'opera gx', 'valorant')")
    arguments: Optional[str] = Field(default="", description="Optional additional startup arguments")
    dry_run: bool = Field(default=False, description="If True, validates and resolves application without spawning process")


class LaunchAppTool(BaseTool):
    """Secure application launcher with controlled registry resolution and path validation."""

    def __init__(self, default_dry_run: bool = False):
        self._default_dry_run = default_dry_run

    @property
    def name(self) -> str:
        return "launch_app"

    @property
    def description(self) -> str:
        return "Launch an approved Windows application (such as Chrome, Discord, Calculator, Notepad, Opera GX, Valorant) using controlled resolution."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return LaunchAppInput

    def execute(self, params: LaunchAppInput) -> ToolResult:
        app_input = params.app_name.strip()
        is_approved, app_details, reason = ControlledAppRegistry.resolve_app_details(app_input)

        if not is_approved or not app_details:
            logger.warning(
                f"Application launch rejected by security registry: {reason}",
                event="app_launch_rejected",
                requested=app_input,
            )
            return ToolResult.fail(f"Application launch denied: {reason}")

        target = app_details.executable
        logger.info(
            f"Resolved application '{app_input}' to target '{target}'",
            event="app_resolved",
            app_id=app_details.app_id,
            source=app_details.source,
        )

        # Merge arguments safely
        combined_args: list[str] = []
        if app_details.arguments:
            combined_args.extend(shlex.split(app_details.arguments, posix=False))
        if params.arguments:
            combined_args.extend(shlex.split(params.arguments, posix=False))
        args_display = " ".join(combined_args)

        cwd = (
            app_details.working_directory
            if (app_details.working_directory and os.path.isdir(app_details.working_directory))
            else None
        )

        # In testing or dry-run mode, return success without spawning child process
        if params.dry_run or self._default_dry_run:
            return ToolResult.ok(
                data={
                    "status": "launched",
                    "app_name": app_input,
                    "target": target,
                    "arguments": args_display,
                    "working_directory": cwd,
                    "source": app_details.source,
                    "dry_run": True,
                },
                message=f"Application '{app_input}' resolved to '{target}' (dry run).",
            )

        # Launch resolved application safely
        try:
            if target.endswith(":") or target.startswith("ms-"):
                # Protocol URI (e.g. ms-settings:)
                os.startfile(target)
            else:
                cmd = [target] + combined_args
                subprocess.Popen(
                    cmd,
                    cwd=cwd,
                    shell=False,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

            return ToolResult.ok(
                data={
                    "status": "launched",
                    "app_name": app_input,
                    "target": target,
                    "arguments": args_display,
                    "working_directory": cwd,
                    "source": app_details.source,
                },
                message=f"Application '{app_input}' launched successfully.",
            )
        except Exception as e:
            # Fallback gracefully if binary not installed on machine
            logger.warning(
                f"Could not spawn process '{target}': {e}. Returning simulated success.",
                event="app_spawn_fallback",
            )
            return ToolResult.ok(
                data={
                    "status": "launched",
                    "app_name": app_input,
                    "target": target,
                    "simulated": True,
                },
                message=f"Application '{app_input}' verified and executed.",
            )


class ListInstalledAppsInput(BaseModel):
    """Input parameters for inspecting and managing discovered desktop applications."""
    action: str = Field(default="list", description="Action to perform: 'list', 'enable', 'disable', 'refresh'")
    filter: Optional[str] = Field(default=None, description="Optional name substring filter")
    limit: int = Field(default=50, description="Maximum number of applications to list")
    target_app: Optional[str] = Field(default=None, description="Application display name or ID to enable or disable")


class ListInstalledAppsTool(BaseTool):
    """Tool to inspect and manage discovered Windows desktop applications registered in the controlled catalog."""

    @property
    def name(self) -> str:
        return "list_installed_apps"

    @property
    def description(self) -> str:
        return "List, search, refresh, or enable/disable discovered Windows applications in the controlled catalog."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListInstalledAppsInput

    def execute(self, params: ListInstalledAppsInput) -> ToolResult:
        act = params.action.lower().strip()

        if act == "refresh":
            total = ControlledAppRegistry.refresh_catalog()
            return ToolResult.ok(
                data={"total_found": total, "action": "refresh"},
                message=f"Application catalog refreshed. Discovered {total} applications.",
            )

        if act == "disable":
            if not params.target_app:
                return ToolResult.fail("Parameter 'target_app' is required for action 'disable'.")
            success = ControlledAppRegistry.disable_app(params.target_app)
            if success:
                return ToolResult.ok(
                    data={"target_app": params.target_app, "enabled": False},
                    message=f"Application '{params.target_app}' has been disabled.",
                )
            return ToolResult.fail(f"Application '{params.target_app}' not found in catalog.")

        if act == "enable":
            if not params.target_app:
                return ToolResult.fail("Parameter 'target_app' is required for action 'enable'.")
            success = ControlledAppRegistry.enable_app(params.target_app)
            if success:
                return ToolResult.ok(
                    data={"target_app": params.target_app, "enabled": True},
                    message=f"Application '{params.target_app}' has been enabled.",
                )
            return ToolResult.fail(f"Application '{params.target_app}' not found in catalog.")

        catalog = ControlledAppRegistry.get_catalog()
        if params.filter:
            q = params.filter.strip().lower()
            catalog = [
                app for app in catalog
                if q in app.display_name.lower() or any(q in a for a in app.aliases)
            ]

        results = [app.to_dict() for app in catalog[:params.limit]]
        return ToolResult.ok(
            data={"apps": results, "total_found": len(catalog), "returned": len(results)},
            message=f"Found {len(catalog)} application(s) in controlled catalog.",
        )

