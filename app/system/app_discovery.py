"""Automatic Windows application discovery service.

Discovers legitimate installed applications from Windows Start Menu shortcuts
and Registry App Paths, extracts launch targets and arguments, generates deterministic
aliases, and filters out dangerous scripts, uninstallers, and utilities.
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import sys
from typing import Any, Optional

from app.logging import get_logger

logger = get_logger("system.app_discovery")

# Disallowed file extensions for launch safety
DISALLOWED_EXTENSIONS: set[str] = {
    ".bat", ".cmd", ".vbs", ".js", ".ps1", ".scr", ".pif", ".com",
    ".hta", ".wsf", ".url", ".txt", ".pdf", ".chm", ".html", ".htm",
    ".log", ".ini", ".cfg", ".doc", ".docx", ".rtf", ".inf", ".reg",
}

# Uninstaller and documentation keywords to filter out during discovery
UNINSTALLER_KEYWORDS: set[str] = {
    "uninstall", "unins", "remove ", "deinstall", "setup", "documentation",
    "release notes", "readme", "license", "manual", "help", "website",
}

# Administrative / destructive tools blocked from raw path launching
DANGEROUS_SYSTEM_TOOLS: set[str] = {
    "format.com", "diskpart.exe", "regedit.exe", "bcdedit.exe", "vssadmin.exe",
    "cipher.exe", "takeown.exe", "icacls.exe",
}

GENERIC_SUFFIX_REGEX = re.compile(
    r"\s+(?:browser|application|desktop|client|launcher|64-bit|32-bit|x64|x86|edition|community|professional|enterprise|v\d+[\d\.]*)$",
    re.IGNORECASE,
)


@dataclass
class DiscoveredApp:
    """Represents a discovered and validated Windows desktop application."""
    app_id: str
    display_name: str
    executable: str
    arguments: str = ""
    working_directory: str = ""
    source: str = "UNKNOWN"
    shortcut_path: str = ""
    aliases: list[str] = field(default_factory=list)
    is_ambiguous: bool = False
    enabled: bool = True

    @property
    def name(self) -> str:
        """Alias for display_name."""
        return self.display_name

    def to_dict(self) -> dict[str, Any]:
        """Convert discovered application to serializable dictionary."""
        return {
            "name": self.display_name,
            "app_id": self.app_id,
            "display_name": self.display_name,
            "executable": self.executable,
            "arguments": self.arguments,
            "working_directory": self.working_directory,
            "source": self.source,
            "shortcut_path": self.shortcut_path,
            "aliases": list(self.aliases),
            "is_ambiguous": self.is_ambiguous,
            "enabled": self.enabled,
        }



class WindowsAppDiscovery:
    """Service for discovering and registering Windows applications."""

    @classmethod
    def clean_text(cls, text: str) -> str:
        """Normalize string to lowercase alphanumeric words separated by single spaces."""
        text = re.sub(r"[_\-]+", " ", text)
        return " ".join(text.strip().lower().split())

    @classmethod
    def is_valid_target(cls, target_path: str, display_name: str = "") -> tuple[bool, str]:
        """Validate whether an executable target is safe, exists, and is legitimate."""
        target_clean = target_path.strip(' \t\r\n"')
        if not target_clean:
            return False, "Target path is empty"

        # Allow protocol URIs (e.g. ms-settings:)
        if target_clean.endswith(":") or target_clean.startswith("ms-"):
            return True, ""

        path_obj = Path(target_clean)
        suffix = path_obj.suffix.lower()

        if suffix in DISALLOWED_EXTENSIONS:
            return False, f"Disallowed executable extension: {suffix}"

        if suffix != ".exe":
            return False, f"Only executable binaries (.exe) may be registered (got: {suffix})"

        stem = path_obj.stem.lower()
        if path_obj.name.lower() in DANGEROUS_SYSTEM_TOOLS:
            return False, f"Administrative system utility blocked: {path_obj.name}"

        # Uninstaller checks
        if stem.startswith(("unins", "uninstall", "remove")):
            return False, "Uninstaller executable rejected"
        if stem.endswith(("_uninstall", "-uninstall")):
            return False, "Uninstaller executable rejected"

        name_lower = display_name.lower()
        if any(keyword in name_lower for keyword in UNINSTALLER_KEYWORDS):
            return False, f"Uninstaller or non-app shortcut ignored: {display_name}"

        # File existence verification
        if not os.path.isfile(target_clean):
            return False, f"Target file does not exist on disk: {target_clean}"

        return True, ""

    @classmethod
    def generate_aliases(cls, display_name: str, executable_path: str) -> list[str]:
        """Generate deterministic aliases and search tokens for an application."""
        aliases = set()
        clean_name = cls.clean_text(display_name)
        if clean_name:
            aliases.add(clean_name)

        # Base name with common generic suffixes removed
        base_name = GENERIC_SUFFIX_REGEX.sub("", clean_name).strip()
        if base_name and base_name != clean_name:
            aliases.add(base_name)

        exe_path = executable_path.strip(' \t\r\n"')
        exe_stem = Path(exe_path).stem.lower() if exe_path else ""
        GENERIC_EXE_STEMS = {
            "cmd", "powershell", "pwsh", "python", "pythonw", "node", "rundll32",
            "javaw", "java", "wscript", "cscript", "conhost", "explorer", "application",
            "client", "launcher", "setup",
        }
        if exe_stem and exe_stem not in GENERIC_EXE_STEMS:
            aliases.add(exe_stem)


        words = set(clean_name.split())

        # Opera / Opera GX
        if base_name == "opera gx" or (clean_name.startswith("opera gx") and not any(w in words for w in ["wallpaper", "assistant"])):
            aliases.update(["opera gx", "opera", "opera gx browser", "opera browser"])
        elif base_name == "opera" or exe_stem == "opera":
            aliases.update(["opera", "opera browser"])

        # Visual Studio Code
        if base_name in ("visual studio code", "vs code", "vscode") or (exe_stem == "code" and "mysql" not in words):
            aliases.update(["code", "vscode", "vs code", "visual studio code"])

        # Google Chrome
        if base_name in ("google chrome", "chrome") or exe_stem == "chrome":
            aliases.update(["chrome", "google chrome"])

        # VALORANT
        if "valorant" in words or exe_stem == "valorant":
            aliases.update(["valorant"])

        # Discord
        if "discord" in words or exe_stem == "discord":
            aliases.update(["discord"])

        # Steam
        if "steam" in words or exe_stem == "steam":
            aliases.update(["steam"])

        # Spotify
        if "spotify" in words or exe_stem == "spotify":
            aliases.update(["spotify"])

        # Notepad
        if base_name == "notepad" or exe_stem == "notepad":
            aliases.update(["notepad"])

        # Calculator
        if base_name in ("calculator", "calc") or exe_stem == "calc":
            aliases.update(["calc", "calculator"])

        # Microsoft Edge
        if base_name in ("microsoft edge", "edge") or exe_stem == "msedge":
            aliases.update(["edge", "microsoft edge", "msedge"])

        # Windows Terminal
        if base_name in ("windows terminal", "terminal") or exe_stem == "wt":
            aliases.update(["terminal", "windows terminal", "wt"])

        # Task Manager
        if base_name in ("task manager", "taskmgr") or exe_stem == "taskmgr":
            aliases.update(["task manager", "taskmgr"])

        # Command Prompt
        if base_name in ("command prompt", "cmd") or clean_name == "command prompt":
            aliases.update(["cmd", "command prompt"])

        # PowerShell
        if base_name in ("powershell", "windows powershell") or clean_name == "powershell":
            aliases.update(["powershell", "windows powershell"])

        # File Explorer
        if base_name in ("file explorer", "explorer", "files") or exe_stem == "explorer":
            aliases.update(["explorer", "file explorer", "files"])

        return sorted([a for a in aliases if a])


    @classmethod
    def resolve_lnk(cls, lnk_path: Path, shell: Optional[Any] = None) -> Optional[tuple[str, str, str]]:
        """Safely parse a Windows .lnk shortcut without executing it.
        
        Returns:
            (target_path, arguments, working_directory) or None
        """
        if sys.platform != "win32":
            return None

        co_init = False
        if shell is None:
            try:
                import pythoncom
                pythoncom.CoInitialize()
                co_init = True
            except Exception:
                pass

        try:
            if shell is None:
                import win32com.client
                shell = win32com.client.Dispatch("WScript.Shell")

            shortcut = shell.CreateShortCut(str(lnk_path))
            target = os.path.expandvars(shortcut.TargetPath or "").strip(' \t\r\n"')
            args = (shortcut.Arguments or "").strip()
            work_dir = os.path.expandvars(shortcut.WorkingDirectory or "").strip(' \t\r\n"')
            return target, args, work_dir
        except Exception as e:
            logger.debug(f"Failed to resolve shortcut '{lnk_path}': {e}")
            return None
        finally:
            if co_init:
                try:
                    import pythoncom
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    @classmethod
    def discover_start_menu_shortcuts(cls) -> list[DiscoveredApp]:
        """Discover desktop applications from user and system Start Menus."""
        discovered: list[DiscoveredApp] = []
        if sys.platform != "win32":
            return discovered

        locations = [
            (
                Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
                "START_MENU_USER",
            ),
            (
                Path(os.environ.get("ProgramData", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
                "START_MENU_SYSTEM",
            ),
        ]

        co_init = False
        try:
            import pythoncom
            pythoncom.CoInitialize()
            co_init = True
        except Exception:
            pass

        shell = None
        try:
            import win32com.client
            shell = win32com.client.Dispatch("WScript.Shell")
        except Exception:
            pass

        try:
            for folder, source in locations:
                if not folder.exists():
                    continue
                try:
                    for lnk in folder.rglob("*.lnk"):
                        resolved = cls.resolve_lnk(lnk, shell=shell)
                        if not resolved:
                            continue
                        target, args, work_dir = resolved
                        name = lnk.stem.strip()

                        is_valid, _ = cls.is_valid_target(target, name)
                        if not is_valid:
                            continue

                        app_id = re.sub(r"[^a-z0-9]+", "_", cls.clean_text(name)).strip("_")
                        aliases = cls.generate_aliases(name, target)

                        discovered.append(
                            DiscoveredApp(
                                app_id=app_id,
                                display_name=name,
                                executable=target,
                                arguments=args,
                                working_directory=work_dir,
                                source=source,
                                shortcut_path=str(lnk),
                                aliases=aliases,
                            )
                        )

                except Exception as e:
                    logger.warning(f"Error scanning Start Menu path '{folder}': {e}")
        finally:
            del shell
            if co_init:
                try:
                    import pythoncom
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

        return discovered



    @classmethod
    def discover_registry_app_paths(cls) -> list[DiscoveredApp]:
        """Discover registered executables in Windows App Paths registry keys."""
        discovered: list[DiscoveredApp] = []
        if sys.platform != "win32":
            return discovered

        try:
            import winreg
            hives = [
                (winreg.HKEY_CURRENT_USER, "WINDOWS_REGISTRY_HKCU"),
                (winreg.HKEY_LOCAL_MACHINE, "WINDOWS_REGISTRY_HKLM"),
            ]

            key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
            for root_hive, source_name in hives:
                try:
                    with winreg.OpenKey(root_hive, key_path) as k:
                        count = winreg.QueryInfoKey(k)[0]
                        for i in range(count):
                            try:
                                subkey_name = winreg.EnumKey(k, i)
                                with winreg.OpenKey(k, subkey_name) as sk:
                                    target_raw, _ = winreg.QueryValueEx(sk, "")
                                    target = os.path.expandvars(target_raw or "").strip(' \t\r\n"')
                                    work_dir = ""
                                    try:
                                        path_raw, _ = winreg.QueryValueEx(sk, "Path")
                                        work_dir = os.path.expandvars(path_raw or "").strip(' \t\r\n"')
                                    except OSError:
                                        pass

                                    display_name = Path(subkey_name).stem
                                    is_valid, _ = cls.is_valid_target(target, display_name)
                                    if not is_valid:
                                        continue

                                    app_id = re.sub(r"[^a-z0-9]+", "_", cls.clean_text(display_name)).strip("_")
                                    aliases = cls.generate_aliases(display_name, target)

                                    discovered.append(
                                        DiscoveredApp(
                                            app_id=app_id,
                                            display_name=display_name,
                                            executable=target,
                                            arguments="",
                                            working_directory=work_dir,
                                            source=source_name,
                                            aliases=aliases,
                                        )
                                    )
                            except OSError:
                                continue
                except OSError:
                    continue
        except Exception as e:
            logger.warning(f"Error scanning Windows registry App Paths: {e}")

        return discovered

    @classmethod
    def get_builtin_apps(cls) -> list[DiscoveredApp]:
        """Canonical fallback applications ensuring baseline coverage across all environments."""
        builtins = [
            ("chrome", "Google Chrome", "chrome.exe", ["chrome", "google chrome"]),
            ("discord", "Discord", "Discord.exe", ["discord"]),
            ("calculator", "Calculator", "calc.exe", ["calculator", "calc"]),
            ("notepad", "Notepad", "notepad.exe", ["notepad"]),
            ("edge", "Microsoft Edge", "msedge.exe", ["edge", "microsoft edge", "msedge"]),
            ("explorer", "File Explorer", "explorer.exe", ["explorer", "file explorer", "files"]),
            ("settings", "Windows Settings", "ms-settings:", ["settings", "windows settings"]),
            ("spotify", "Spotify", "spotify.exe", ["spotify"]),
            ("terminal", "Windows Terminal", "wt.exe", ["terminal", "windows terminal", "wt"]),
            ("cmd", "Command Prompt", "cmd.exe", ["cmd", "command prompt"]),
            ("powershell", "PowerShell", "powershell.exe", ["powershell", "windows powershell"]),
            ("vscode", "Visual Studio Code", "code.cmd", ["vscode", "vs code", "code", "visual studio code"]),
            ("taskmgr", "Task Manager", "taskmgr.exe", ["taskmgr", "task manager"]),
            ("paint", "Paint", "mspaint.exe", ["paint", "mspaint"]),
            ("word", "Microsoft Word", "WINWORD.EXE", ["word", "microsoft word"]),
            ("excel", "Microsoft Excel", "EXCEL.EXE", ["excel", "microsoft excel"]),
            ("powerpoint", "Microsoft PowerPoint", "POWERPNT.EXE", ["powerpoint", "microsoft powerpoint"]),
        ]

        result = []
        for app_id, display_name, exe, aliases in builtins:
            result.append(
                DiscoveredApp(
                    app_id=app_id,
                    display_name=display_name,
                    executable=exe,
                    source="BUILTIN",
                    aliases=aliases,
                )
            )
        return result

    @classmethod
    def discover_all(cls) -> list[DiscoveredApp]:
        """Perform full discovery across Start Menu shortcuts, Windows Registry, and builtins.
        
        Deduplicates entries, prioritizes rich metadata (arguments and working directories),
        and merges generated aliases.
        """
        combined: dict[tuple[str, str], DiscoveredApp] = {}

        # 1. Start Menu shortcuts have highest priority for arguments and working directory
        for app in cls.discover_start_menu_shortcuts():
            key = (app.executable.lower(), app.arguments.lower())
            if key not in combined:
                combined[key] = app
            else:
                # Merge aliases
                for a in app.aliases:
                    if a not in combined[key].aliases:
                        combined[key].aliases.append(a)

        # 2. Registry App Paths
        for app in cls.discover_registry_app_paths():
            key = (app.executable.lower(), "")
            if key not in combined:
                # Check if executable alone is already present with arguments
                matching = [k for k in combined if k[0] == app.executable.lower()]
                if not matching:
                    combined[key] = app
                else:
                    # Merge aliases into existing shortcut entry
                    for m in matching:
                        for a in app.aliases:
                            if a not in combined[m].aliases:
                                combined[m].aliases.append(a)
            else:
                for a in app.aliases:
                    if a not in combined[key].aliases:
                        combined[key].aliases.append(a)

        # 3. Builtin fallback applications
        for app in cls.get_builtin_apps():
            key = (app.executable.lower(), "")
            # Check if an actual discovered executable matches the builtin
            matching = [k for k in combined if Path(k[0]).name.lower() == app.executable.lower()]
            if not matching:
                combined[key] = app
            else:
                # Merge builtin aliases into discovered app
                for m in matching:
                    for a in app.aliases:
                        if a not in combined[m].aliases:
                            combined[m].aliases.append(a)

        catalog = list(combined.values())
        logger.info(f"Discovered {len(catalog)} Windows desktop applications.", event="app_discovery_complete")
        return catalog
