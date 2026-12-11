"""Builtin tools for JARVIS."""

from app.tools.builtin.app_control import LaunchAppTool, ListInstalledAppsTool
from app.tools.builtin.app_launcher import ControlledAppRegistry
from app.tools.builtin.browser import BrowserNavigateTool, BrowserSearchTool
from app.tools.builtin.browser_interact import (
    ClickPageElementTool,
    FillTextFieldTool,
    PressBrowserKeyTool,
)
from app.tools.builtin.browser_nav import (
    BrowserBackTool,
    BrowserForwardTool,
    BrowserReloadTool,
    GetPageInfoTool,
)
from app.tools.builtin.download_file import DownloadFileTool
from app.tools.builtin.open_website import OpenWebsiteTool
from app.tools.builtin.read_webpage import ReadWebpageTool
from app.tools.builtin.web_search import WebSearchTool
from app.tools.builtin.memory_tools import (
    ForgetMemoryTool,
    ListMemoriesTool,
    RecallMemoryTool,
    RememberFactTool,
)
from app.tools.builtin.clipboard import ClipboardTool
from app.tools.builtin.directory_nav import DirectoryNavigationTool, OpenFolderTool
from app.tools.builtin.echo import EchoTool
from app.tools.builtin.file_ops import CreateFileTool, CreateFolderTool
from app.tools.builtin.file_search import FileSearchTool
from app.tools.builtin.input_control import InputControlTool
from app.tools.builtin.process_info import ProcessInfoTool
from app.tools.builtin.screenshot import ScreenshotTool
from app.tools.builtin.system_info import SystemInfoTool
from app.tools.builtin.volume_control import VolumeControlTool
from app.tools.builtin.automation_tools import (
    CancelReminderTool,
    CancelTimerTool,
    CreateAutomationTool,
    CreateReminderTool,
    CreateTaskTool,
    ListAutomationsTool,
    ListRemindersTool,
    ListTasksTool,
    ListTimersTool,
    SetTimerTool,
    UpdateTaskTool,
)
from app.tools.builtin.developer_tools import (
    AnalyzeProjectTool,
    ApplyCodeEditTool,
    DiagnoseErrorTool,
    FindDefinitionsTool,
    GetWorkspaceInfoTool,
    GitCommitTool,
    GitDiffTool,
    GitLogTool,
    GitStatusTool,
    OpenWorkspaceTool,
    PreviewCodeEditTool,
    ReadSourceFileTool,
    RevertCodeEditTool,
    RunProjectTestsTool,
    RunTerminalCommandTool,
    SearchCodeTool,
)
from app.tools.builtin.window_manager import (
    CloseWindowTool,
    FocusWindowTool,
    GetActiveWindowTool,
    ListWindowsTool,
    MaximizeWindowTool,
    MinimizeWindowTool,
    RestoreWindowTool,
    WindowManagerBackend,
)
from app.tools.builtin.vision_tools import (
    AnalyzeClipboardImageTool,
    AnalyzeErrorScreenshotTool,
    AnalyzeImageTool,
    AnalyzeScreenTool,
    CaptureCameraFrameTool,
    DetectScreenElementsTool,
    ReadImageTextTool,
)
from app.tools.builtin.plugin_tools import (
    ControlMediaTool,
    DisablePluginTool,
    EnablePluginTool,
    GetMediaStatusTool,
    GetPluginInfoTool,
    ListPluginsTool,
    ReloadPluginsTool,
)
from app.tools.builtin.backup_tools import (
    CreateBackupTool,
    RestoreBackupTool,
)

__all__ = [
    "SystemInfoTool",
    "EchoTool",
    "LaunchAppTool",
    "ListInstalledAppsTool",
    "ControlledAppRegistry",
    "BrowserNavigateTool",
    "BrowserSearchTool",
    "OpenWebsiteTool",
    "WebSearchTool",
    "ReadWebpageTool",
    "BrowserBackTool",
    "BrowserForwardTool",
    "BrowserReloadTool",
    "GetPageInfoTool",
    "ClickPageElementTool",
    "FillTextFieldTool",
    "PressBrowserKeyTool",
    "DownloadFileTool",
    "RememberFactTool",
    "RecallMemoryTool",
    "ForgetMemoryTool",
    "ListMemoriesTool",
    "CreateTaskTool",
    "ListTasksTool",
    "UpdateTaskTool",
    "CreateReminderTool",
    "ListRemindersTool",
    "CancelReminderTool",
    "SetTimerTool",
    "ListTimersTool",
    "CancelTimerTool",
    "CreateAutomationTool",
    "ListAutomationsTool",
    "ListWindowsTool",
    "GetActiveWindowTool",
    "FocusWindowTool",
    "MinimizeWindowTool",
    "MaximizeWindowTool",
    "RestoreWindowTool",
    "CloseWindowTool",
    "WindowManagerBackend",
    "ScreenshotTool",
    "FileSearchTool",
    "ProcessInfoTool",
    "OpenFolderTool",
    "DirectoryNavigationTool",
    "CreateFolderTool",
    "CreateFileTool",
    "ClipboardTool",
    "InputControlTool",
    "VolumeControlTool",
    "OpenWorkspaceTool",
    "GetWorkspaceInfoTool",
    "AnalyzeProjectTool",
    "ReadSourceFileTool",
    "SearchCodeTool",
    "FindDefinitionsTool",
    "RunTerminalCommandTool",
    "PreviewCodeEditTool",
    "ApplyCodeEditTool",
    "RevertCodeEditTool",
    "RunProjectTestsTool",
    "DiagnoseErrorTool",
    "GitStatusTool",
    "GitDiffTool",
    "GitLogTool",
    "GitCommitTool",
    "AnalyzeScreenTool",
    "AnalyzeImageTool",
    "ReadImageTextTool",
    "DetectScreenElementsTool",
    "AnalyzeErrorScreenshotTool",
    "AnalyzeClipboardImageTool",
    "CaptureCameraFrameTool",
    "ListPluginsTool",
    "GetPluginInfoTool",
    "EnablePluginTool",
    "DisablePluginTool",
    "ReloadPluginsTool",
    "GetMediaStatusTool",
    "ControlMediaTool",
    "CreateBackupTool",
    "RestoreBackupTool",
]
