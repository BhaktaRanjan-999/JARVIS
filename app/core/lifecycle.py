"""Application lifecycle manager for JARVIS.

Coordinates startup sequence, state transitions, fault-tolerant degradation,
background execution, and clean shutdown.
"""

from enum import Enum, auto
from typing import Any, Callable, Optional
from app.config.loader import get_settings, ensure_application_directories
from app.config.settings import Settings
from app.core.container import ServiceContainer
from app.database.connection import DatabaseManager
from app.database.schema import initialize_database_schema
from app.database.repositories.audit import AuditRepository
from app.database.repositories.conversations import ConversationRepository
from app.database.repositories.memory import MemoryRepository
from app.database.repositories.settings import SettingsRepository
from app.database.repositories.tasks import TaskRepository
from app.logging import get_logger, setup_logging
from app.security.confirmation import ConfirmationManager
from app.security.policy import SecurityManager
from app.tools.builtin import (
    BrowserNavigateTool,
    BrowserSearchTool,
    BrowserBackTool,
    BrowserForwardTool,
    BrowserReloadTool,
    GetPageInfoTool,
    ClickPageElementTool,
    FillTextFieldTool,
    PressBrowserKeyTool,
    OpenWebsiteTool,
    WebSearchTool,
    ReadWebpageTool,
    DownloadFileTool,
    ClipboardTool,
    CloseWindowTool,
    CreateFileTool,
    CreateFolderTool,
    EchoTool,
    FileSearchTool,
    FocusWindowTool,
    GetActiveWindowTool,
    InputControlTool,
    LaunchAppTool,
    ListInstalledAppsTool,
    ListWindowsTool,
    MaximizeWindowTool,
    MinimizeWindowTool,
    OpenFolderTool,
    ProcessInfoTool,
    RestoreWindowTool,
    ScreenshotTool,
    SystemInfoTool,
    VolumeControlTool,
    RememberFactTool,
    RecallMemoryTool,
    ForgetMemoryTool,
    ListMemoriesTool,
    CreateTaskTool,
    ListTasksTool,
    UpdateTaskTool,
    CreateReminderTool,
    ListRemindersTool,
    CancelReminderTool,
    SetTimerTool,
    ListTimersTool,
    CancelTimerTool,
    CreateAutomationTool,
    ListAutomationsTool,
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
    AnalyzeClipboardImageTool,
    AnalyzeErrorScreenshotTool,
    AnalyzeImageTool,
    AnalyzeScreenTool,
    CaptureCameraFrameTool,
    DetectScreenElementsTool,
    ReadImageTextTool,
    ControlMediaTool,
    DisablePluginTool,
    EnablePluginTool,
    GetMediaStatusTool,
    GetPluginInfoTool,
    ListPluginsTool,
    ReloadPluginsTool,
    CreateBackupTool,
    RestoreBackupTool,
)
from app.system.backup import BackupManager
from app.plugins import EventBus, PluginManager
from app.integrations import (
    CalendarProvider,
    ChatMessagingProvider,
    CompanionDeviceManager,
    EmailProvider,
    GameServerProvider,
    GitHubProvider,
    SmartHomeProvider,
    WindowsMediaProvider,
)
from app.vision import (
    CameraService,
    ImageInputHandler,
    ScreenAnalyzer,
    VisionPrivacyProtector,
    VisualErrorAnalyzer,
    get_ocr_provider,
    get_vision_provider,
)
from app.vision.browser_vision import BrowserVisionService
from app.database.repositories.reminders import ReminderRepository
from app.database.repositories.automations import AutomationRepository
from app.database.repositories.notifications import NotificationRepository
from app.database.repositories.timers import TimerRepository
from app.database.repositories.workspaces import WorkspaceRepository
from app.developer import (
    CodeEditor,
    CodeReader,
    ControlledTerminal,
    GitManager,
    ProjectAnalyzer,
    SecretProtector,
    TestRunner,
    WorkspaceManager,
)
from app.notifications.service import NotificationService
from app.automation.tasks import TaskManager
from app.automation.reminders import ReminderManager
from app.automation.timers import TimerManager
from app.automation.actions import ActionDispatcher
from app.automation.engine import AutomationEngine
from app.automation.scheduler import BackgroundSchedulerService
from app.memory.store import DatabaseMemoryStore
from app.memory.manager import MemoryManager
from app.ai.providers.factory import get_ai_provider
from app.ai.context import ConversationContextManager
from app.ai.command_processor import CommandProcessor
from app.ai.router import ToolRouter
from app.voice.orchestrator import VoicePipelineOrchestrator
from app.voice.states import VoiceState
from app.voice.wakeword.service import PlaceholderWakeWordService

logger = get_logger("lifecycle")


class LifecycleState(Enum):
    """Formal states of the JARVIS application runtime."""
    UNINITIALIZED = auto()
    CONFIGURING = auto()
    LOGGING_INITIALIZED = auto()
    DATABASE_INITIALIZED = auto()
    SECURITY_INITIALIZED = auto()
    SERVICES_INITIALIZED = auto()
    TRAY_INITIALIZED = auto()
    WAKEWORD_INITIALIZED = auto()
    READY = auto()
    PAUSED = auto()
    SHUTTING_DOWN = auto()
    STOPPED = auto()
    ERROR = auto()


class ApplicationLifecycle:
    """Orchestrates initialization, runtime management, and graceful shutdown of JARVIS."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.container = ServiceContainer(self.settings)
        self.state = LifecycleState.UNINITIALIZED
        self.service_statuses: dict[str, str] = {}
        self._state_callbacks: list[Callable[[LifecycleState], None]] = []
        self._is_headless = False
        self.is_duplicate_instance = False

    def register_state_listener(self, callback: Callable[[LifecycleState], None]) -> None:
        """Register a callback for lifecycle state changes."""
        self._state_callbacks.append(callback)

    def _set_state(self, new_state: LifecycleState) -> None:
        self.state = new_state
        logger.info(f"Lifecycle state transitioned to: {new_state.name}", event="state_change")
        for cb in self._state_callbacks:
            try:
                cb(new_state)
            except Exception as e:
                logger.error(f"Error in lifecycle state callback: {e}", event="callback_error")

    def initialize(self, headless: bool = False) -> bool:
        """Execute the full startup sequence.

        Sequence:
        Configuration -> Logging -> Database -> Security -> Core Services ->
        Tray/UI -> Wake-Word -> READY.
        """
        self._is_headless = headless
        try:
            # 1. Configuration
            self._set_state(LifecycleState.CONFIGURING)
            ensure_application_directories(self.settings)
            self.service_statuses["config"] = "OK"

            # 2. Logging
            setup_logging(self.settings)
            self._set_state(LifecycleState.LOGGING_INITIALIZED)
            self.service_statuses["logging"] = "OK"
            logger.info("Initializing JARVIS core architecture...", event="startup_begin")

            # 3. Database
            self._initialize_database()

            # 4. Security
            self._initialize_security()

            # 5. Core Services & Tools
            self._initialize_core_services()

            # 6. Tray & UI Application Shell
            if not headless:
                self._initialize_tray_and_ui()
                if self.is_duplicate_instance:
                    return True
            else:
                self.service_statuses["ui"] = "HEADLESS"
                self.service_statuses["tray"] = "HEADLESS"

            # 7. Wake-Word Service
            self._initialize_wakeword()

            # 8. Mark Ready
            self._set_state(LifecycleState.READY)
            logger.info("JARVIS is READY and listening in background.", event="startup_ready")
            return True

        except Exception as e:
            self._set_state(LifecycleState.ERROR)
            logger.critical("Fatal error during JARVIS lifecycle startup", event="startup_fatal", exc_info=True)
            self.service_statuses["system"] = f"ERROR: {str(e)}"
            return False

    def _initialize_database(self) -> None:
        """Initialize SQLite database connection and run versioned migrations."""
        db_mgr = None
        try:
            db_mgr = DatabaseManager(self.settings.database)
            self.container.db_manager = db_mgr
            with db_mgr.transaction() as conn:
                initialize_database_schema(conn)

            self.container.conversation_repo = ConversationRepository(db_mgr)
            self.container.audit_repo = AuditRepository(db_mgr)
            self.container.memory_repo = MemoryRepository(db_mgr)
            self.container.settings_repo = SettingsRepository(db_mgr)
            self.container.task_repo = TaskRepository(db_mgr)
            self.container.reminder_repo = ReminderRepository(db_mgr)
            self.container.automation_repo = AutomationRepository(db_mgr)
            self.container.notification_repo = NotificationRepository(db_mgr)
            self.container.timer_repo = TimerRepository(db_mgr)
            self.container.workspace_repo = WorkspaceRepository(db_mgr)

            self.service_statuses["database"] = "OK"
            self._set_state(LifecycleState.DATABASE_INITIALIZED)
            logger.info("Database and migrations initialized successfully.", event="database_ready")
        except Exception as e:
            if db_mgr:
                try:
                    db_mgr.close()
                except Exception:
                    pass
            self.service_statuses["database"] = f"FAILED: {e}"
            logger.error("Failed to initialize database", event="database_error", exc_info=True)
            raise

    def _initialize_security(self) -> None:
        """Initialize permission policies, confirmation manager, and audit logging."""
        try:
            self.container.confirmation_manager = ConfirmationManager()
            self.container.security_manager = SecurityManager(
                settings=self.settings.security,
                audit_repo=self.container.audit_repo,
            )
            self.service_statuses["security"] = "OK"
            self._set_state(LifecycleState.SECURITY_INITIALIZED)
            logger.info("Security manager and permission framework active.", event="security_ready")
        except Exception as e:
            self.service_statuses["security"] = f"FAILED: {e}"
            logger.error("Failed to initialize security manager", event="security_error", exc_info=True)
            raise

    def _initialize_core_services(self) -> None:
        """Register built-in tools, context manager, command processor, and instantiate AI provider."""
        try:
            # Register initial foundation tools
            self.container.tool_registry.register(SystemInfoTool())
            self.container.tool_registry.register(EchoTool())
            self.container.tool_registry.register(LaunchAppTool())
            self.container.tool_registry.register(ListInstalledAppsTool())
            self.container.tool_registry.register(BrowserNavigateTool())
            self.container.tool_registry.register(BrowserSearchTool())
            self.container.tool_registry.register(OpenWebsiteTool())
            self.container.tool_registry.register(WebSearchTool())
            self.container.tool_registry.register(ReadWebpageTool())
            self.container.tool_registry.register(BrowserBackTool())
            self.container.tool_registry.register(BrowserForwardTool())
            self.container.tool_registry.register(BrowserReloadTool())
            self.container.tool_registry.register(GetPageInfoTool())
            self.container.tool_registry.register(ClickPageElementTool())
            self.container.tool_registry.register(FillTextFieldTool())
            self.container.tool_registry.register(PressBrowserKeyTool())
            self.container.tool_registry.register(DownloadFileTool())
            self.container.tool_registry.register(ListWindowsTool())
            self.container.tool_registry.register(GetActiveWindowTool())
            self.container.tool_registry.register(FocusWindowTool())
            self.container.tool_registry.register(MinimizeWindowTool())
            self.container.tool_registry.register(MaximizeWindowTool())
            self.container.tool_registry.register(RestoreWindowTool())
            self.container.tool_registry.register(CloseWindowTool())
            self.container.tool_registry.register(ScreenshotTool())
            self.container.tool_registry.register(FileSearchTool())
            self.container.tool_registry.register(ProcessInfoTool())
            self.container.tool_registry.register(OpenFolderTool())
            self.container.tool_registry.register(CreateFolderTool())
            self.container.tool_registry.register(CreateFileTool())
            self.container.tool_registry.register(ClipboardTool())
            self.container.tool_registry.register(InputControlTool())
            self.container.tool_registry.register(VolumeControlTool())

            # Initialize Persistent Long-Term Memory Subsystem (Phase 10)
            self.container.memory_store = DatabaseMemoryStore(self.container.memory_repo)
            self.container.memory_manager = MemoryManager(
                store=self.container.memory_store,
                settings=self.settings.memory,
                audit_repo=self.container.audit_repo,
            )
            self.container.tool_registry.register(RememberFactTool(self.container.memory_manager))
            self.container.tool_registry.register(RecallMemoryTool(self.container.memory_manager))
            self.container.tool_registry.register(ForgetMemoryTool(self.container.memory_manager))
            self.container.tool_registry.register(ListMemoriesTool(self.container.memory_manager))

            # Initialize Notification Subsystem & Automation (Phase 11)
            self.container.notification_service = NotificationService(
                repository=self.container.notification_repo,
            )
            self.container.task_manager = TaskManager(repository=self.container.task_repo)
            self.container.reminder_manager = ReminderManager(
                repository=self.container.reminder_repo,
                notification_service=self.container.notification_service,
            )
            self.container.timer_manager = TimerManager(
                repository=self.container.timer_repo,
                notification_service=self.container.notification_service,
            )
            action_dispatcher = ActionDispatcher(
                tool_registry=self.container.tool_registry,
                security_manager=self.container.security_manager,
                notification_service=self.container.notification_service,
            )
            self.container.automation_engine = AutomationEngine(
                repository=self.container.automation_repo,
                action_dispatcher=action_dispatcher,
            )
            self.container.scheduler_service = BackgroundSchedulerService(
                reminder_manager=self.container.reminder_manager,
                timer_manager=self.container.timer_manager,
                automation_engine=self.container.automation_engine,
            )
            self.container.scheduler_service.start()

            # Register Phase 11 Automation Tools
            self.container.tool_registry.register(CreateTaskTool(self.container.task_manager))
            self.container.tool_registry.register(ListTasksTool(self.container.task_manager))
            self.container.tool_registry.register(UpdateTaskTool(self.container.task_manager))
            self.container.tool_registry.register(CreateReminderTool(self.container.reminder_manager))
            self.container.tool_registry.register(ListRemindersTool(self.container.reminder_manager))
            self.container.tool_registry.register(CancelReminderTool(self.container.reminder_manager))
            self.container.tool_registry.register(SetTimerTool(self.container.timer_manager))
            self.container.tool_registry.register(ListTimersTool(self.container.timer_manager))
            self.container.tool_registry.register(CancelTimerTool(self.container.timer_manager))
            self.container.tool_registry.register(CreateAutomationTool(self.container.automation_engine))
            self.container.tool_registry.register(ListAutomationsTool(self.container.automation_engine))

            # Initialize Developer / Coding Agent Subsystem (Phase 12)
            self.container.secret_protector = SecretProtector()
            self.container.workspace_manager = WorkspaceManager(
                repository=self.container.workspace_repo,
                secret_protector=self.container.secret_protector,
            )
            try:
                cwd_path = Path.cwd().resolve()
                cwd_str = str(cwd_path).lower()
                forbidden = [f.lower() for f in PathValidator.get_forbidden_system_roots()]
                if not any(cwd_str == f or cwd_str.startswith(f + "\\") for f in forbidden):
                    self.container.workspace_manager.open_workspace(cwd_path)
            except Exception as ws_err:
                logger.debug(f"Default workspace not auto-opened: {ws_err}")

            self.container.code_reader = CodeReader(self.container.workspace_manager)
            self.container.controlled_terminal = ControlledTerminal(
                workspace_manager=self.container.workspace_manager,
                secret_protector=self.container.secret_protector,
            )
            self.container.code_editor = CodeEditor(self.container.workspace_manager)
            self.container.test_runner = TestRunner(
                workspace_manager=self.container.workspace_manager,
                terminal=self.container.controlled_terminal,
            )
            self.container.git_manager = GitManager(
                workspace_manager=self.container.workspace_manager,
                terminal=self.container.controlled_terminal,
            )
            self.container.project_analyzer = ProjectAnalyzer(
                workspace_manager=self.container.workspace_manager,
                code_reader=self.container.code_reader,
            )

            # Register Phase 12 Developer Tools
            self.container.tool_registry.register(OpenWorkspaceTool(self.container.workspace_manager))
            self.container.tool_registry.register(GetWorkspaceInfoTool(self.container.workspace_manager))
            self.container.tool_registry.register(AnalyzeProjectTool(self.container.project_analyzer))
            self.container.tool_registry.register(ReadSourceFileTool(self.container.code_reader))
            self.container.tool_registry.register(SearchCodeTool(self.container.code_reader))
            self.container.tool_registry.register(FindDefinitionsTool(self.container.code_reader))
            self.container.tool_registry.register(RunTerminalCommandTool(self.container.controlled_terminal))
            self.container.tool_registry.register(PreviewCodeEditTool(self.container.code_editor))
            self.container.tool_registry.register(ApplyCodeEditTool(self.container.code_editor))
            self.container.tool_registry.register(RevertCodeEditTool(self.container.code_editor))
            self.container.tool_registry.register(RunProjectTestsTool(self.container.test_runner))
            self.container.tool_registry.register(DiagnoseErrorTool(self.container.project_analyzer))
            self.container.tool_registry.register(GitStatusTool(self.container.git_manager))
            self.container.tool_registry.register(GitDiffTool(self.container.git_manager))
            self.container.tool_registry.register(GitLogTool(self.container.git_manager))
            self.container.tool_registry.register(GitCommitTool(self.container.git_manager))

            # Initialize Vision & Screen Understanding Subsystem (Phase 13)
            self.container.vision_privacy_protector = VisionPrivacyProtector(
                enabled=self.settings.vision.redact_secrets,
            )
            self.container.vision_input_handler = ImageInputHandler(self.settings.vision)
            self.container.vision_provider = get_vision_provider(
                vision_settings=self.settings.vision,
                ai_settings=self.settings.ai,
            )
            self.container.ocr_provider = get_ocr_provider(
                provider_type=self.settings.vision.ocr_provider,
            )
            self.container.screen_analyzer = ScreenAnalyzer(
                vision_provider=self.container.vision_provider,
                ocr_provider=self.container.ocr_provider,
                input_handler=self.container.vision_input_handler,
                privacy_protector=self.container.vision_privacy_protector,
                settings=self.settings.vision,
            )
            self.container.visual_error_analyzer = VisualErrorAnalyzer(
                screen_analyzer=self.container.screen_analyzer,
                vision_provider=self.container.vision_provider,
                workspace_manager=self.container.workspace_manager,
                code_reader=self.container.code_reader,
                project_analyzer=self.container.project_analyzer,
                privacy_protector=self.container.vision_privacy_protector,
            )
            self.container.browser_vision_service = BrowserVisionService(
                screen_analyzer=self.container.screen_analyzer,
                privacy_protector=self.container.vision_privacy_protector,
            )
            self.container.camera_service = CameraService(
                vision_provider=self.container.vision_provider,
                input_handler=self.container.vision_input_handler,
                settings=self.settings.vision,
            )

            # Register Phase 13 Vision Tools
            self.container.tool_registry.register(AnalyzeScreenTool(self.container.screen_analyzer))
            self.container.tool_registry.register(AnalyzeImageTool(self.container.screen_analyzer))
            self.container.tool_registry.register(ReadImageTextTool(self.container.screen_analyzer))
            self.container.tool_registry.register(DetectScreenElementsTool(self.container.screen_analyzer))
            self.container.tool_registry.register(AnalyzeErrorScreenshotTool(self.container.visual_error_analyzer))
            self.container.tool_registry.register(AnalyzeClipboardImageTool(self.container.screen_analyzer))
            self.container.tool_registry.register(CaptureCameraFrameTool(self.container.camera_service))

            # Initialize Event Bus & Plugin Subsystem (Phase 14)
            self.container.event_bus = EventBus()
            self.container.plugin_manager = PluginManager(
                settings=self.settings.plugins,
                tool_registry=self.container.tool_registry,
                event_bus=self.container.event_bus,
                notification_service=self.container.notification_service,
                audit_repo=self.container.audit_repo,
            )

            # Initialize Integration Adapters (Phase 14)
            self.container.media_provider = WindowsMediaProvider()
            self.container.github_provider = GitHubProvider()
            self.container.email_provider = EmailProvider()
            self.container.calendar_provider = CalendarProvider()
            self.container.chat_provider = ChatMessagingProvider()
            self.container.smarthome_provider = SmartHomeProvider()
            self.container.gameserver_provider = GameServerProvider()
            self.container.companion_manager = CompanionDeviceManager()

            # Register Phase 14 Built-in Plugin & Integration Tools
            self.container.tool_registry.register(ListPluginsTool(self.container.plugin_manager))
            self.container.tool_registry.register(GetPluginInfoTool(self.container.plugin_manager))
            self.container.tool_registry.register(EnablePluginTool(self.container.plugin_manager))
            self.container.tool_registry.register(DisablePluginTool(self.container.plugin_manager))
            self.container.tool_registry.register(ReloadPluginsTool(self.container.plugin_manager))
            self.container.tool_registry.register(GetMediaStatusTool(self.container.media_provider))
            self.container.tool_registry.register(ControlMediaTool(self.container.media_provider))

            # Initialize Backup Manager & Tools (Phase 15)
            self.container.backup_manager = BackupManager()
            self.container.tool_registry.register(CreateBackupTool(self.container.backup_manager))
            self.container.tool_registry.register(RestoreBackupTool(self.container.backup_manager))
            self.service_statuses["backup"] = "OK"

            # Initialize & auto-enable discovered plugins from persisted state
            try:
                self.container.plugin_manager.initialize_all()
            except Exception as pl_err:
                logger.warning(f"Error auto-enabling plugins: {pl_err}", event="plugins_init_warning")

            self.service_statuses["memory"] = "OK"
            self.service_statuses["notifications"] = "OK"
            self.service_statuses["scheduler"] = "OK"
            self.service_statuses["automation"] = "OK"
            self.service_statuses["developer"] = "OK"
            self.service_statuses["vision"] = f"OK ({self.container.vision_provider.name})"
            self.service_statuses["plugins"] = f"OK ({len(self.container.plugin_manager.registry.list_all())} plugins)"
            self.service_statuses["tools"] = f"OK ({len(self.container.tool_registry.list_tools())} tools)"

            # Initialize AI provider (falls back gracefully to MockAIProvider if unconfigured)
            try:
                self.container.ai_provider = get_ai_provider(self.settings.ai)
                self.service_statuses["ai"] = f"OK ({self.container.ai_provider.name})"
            except Exception as ai_err:
                logger.warning(f"AI provider failed to initialize: {ai_err}", event="ai_init_warning")
                self.service_statuses["ai"] = f"DEGRADED: {ai_err}"

            # Initialize Context Manager and Central Command Processor / Tool Router
            self.container.context_manager = ConversationContextManager(
                conversation_repo=self.container.conversation_repo,
                settings=self.settings.ai,
                memory_manager=self.container.memory_manager,
            )
            if self.container.ai_provider:
                self.container.tool_router = ToolRouter(
                    ai_provider=self.container.ai_provider,
                    tool_registry=self.container.tool_registry,
                    security_manager=self.container.security_manager,
                    context_manager=self.container.context_manager,
                    confirmation_manager=self.container.confirmation_manager,
                    audit_repo=self.container.audit_repo,
                )
                self.container.command_processor = self.container.tool_router

            self._set_state(LifecycleState.SERVICES_INITIALIZED)
        except Exception as e:
            self.service_statuses["core_services"] = f"FAILED: {e}"
            logger.error("Failed initializing core services", event="services_error", exc_info=True)
            raise

    def _initialize_tray_and_ui(self) -> None:
        """Initialize PySide6 desktop window and system tray icon."""
        try:
            from app.core.windows_compat import configure_windows_dll_search
            configure_windows_dll_search()

            from app.ui.app import JarvisApp
            ui_app = JarvisApp(self)
            is_primary = ui_app.initialize()
            if not is_primary:
                self.is_duplicate_instance = True
                self.service_statuses["ui"] = "DUPLICATE_EXIT"
                self.service_statuses["tray"] = "DUPLICATE_EXIT"
                logger.info("Secondary instance detected. Exiting gracefully.", event="duplicate_instance_detected")
                return

            self.container.ui_app = ui_app
            self.container.tray_manager = ui_app.tray_manager
            self.container.main_window = ui_app.main_window
            if self.container.notification_service:
                self.container.notification_service.set_tray_manager(ui_app.tray_manager)

            self.service_statuses["ui"] = "OK"
            self.service_statuses["tray"] = "OK"
            self._set_state(LifecycleState.TRAY_INITIALIZED)
        except Exception as e:
            # Graceful degradation if UI fails to initialize (e.g. headless without display server)
            logger.warning(f"UI/Tray initialization skipped or degraded: {e}", event="ui_degraded")
            self.service_statuses["ui"] = f"DEGRADED: {e}"
            self.service_statuses["tray"] = f"DEGRADED: {e}"

    def _initialize_wakeword(self) -> None:
        """Initialize wake-word detection engine and voice orchestrator safely without blocking startup."""
        try:
            # Wire AI handler through central tool router for full tool-calling flow
            def ai_handler(prompt: str) -> str:
                router = getattr(self.container, "tool_router", None) or getattr(self.container, "command_processor", None)
                if router:
                    if hasattr(router, "route_command"):
                        resp = router.route_command(prompt)
                    else:
                        resp = router.process_command(prompt)
                    return resp.content
                elif self.container.ai_provider:
                    from app.ai.models import ChatMessage
                    resp = self.container.ai_provider.generate([ChatMessage.user(prompt)])
                    return resp.content or ""
                return f"Received command: '{prompt}'"

            # Connect voice interaction listener to main window conversation display
            def on_voice_interaction(user_prompt: str, assistant_response: str) -> None:
                if self.container.main_window and hasattr(self.container.main_window, "append_chat"):
                    try:
                        self.container.main_window.append_chat("user", user_prompt)
                        self.container.main_window.append_chat("assistant", assistant_response)
                    except Exception as err:
                        logger.debug(f"Error appending voice interaction to chat: {err}")

            wakeword = PlaceholderWakeWordService(self.settings.wakeword)
            self.container.wakeword_service = wakeword

            orchestrator = VoicePipelineOrchestrator(
                settings=self.settings,
                ai_handler=ai_handler,
            )
            self.container.voice_orchestrator = orchestrator
            orchestrator.add_state_listener(self._on_voice_state_changed)
            orchestrator.add_interaction_listener(on_voice_interaction)

            if self.container.notification_service:
                self.container.notification_service.set_tts_provider(orchestrator.tts_provider)

            # If voice and wake-word are both disabled, keep in standby mode immediately
            if not self.settings.voice.enabled and not self.settings.wakeword.enabled:
                self.service_statuses["wakeword"] = "STANDBY"
                self.service_statuses["voice"] = "STANDBY"
                self._set_state(LifecycleState.WAKEWORD_INITIALIZED)
                return

            if self.settings.wakeword.enabled:
                wakeword.start(on_wake=self._on_wakeword_detected)

            # Start voice orchestrator asynchronously in a background thread so audio hardware never blocks GUI startup
            def _start_voice_async():
                try:
                    orchestrator.start()
                    logger.info("Voice orchestrator started in background.", event="voice_async_started")
                except Exception as err:
                    logger.warning(f"Voice orchestrator startup error in background: {err}", event="voice_async_error")
                    self.service_statuses["voice"] = f"DEGRADED: {err}"

            import threading
            voice_thread = threading.Thread(target=_start_voice_async, name="JARVIS-VoiceAsyncInit", daemon=True)
            voice_thread.start()

            self.service_statuses["wakeword"] = "OK" if self.settings.wakeword.enabled else "STANDBY"
            self.service_statuses["voice"] = "OK" if self.settings.voice.enabled else "STANDBY"
            self._set_state(LifecycleState.WAKEWORD_INITIALIZED)
        except Exception as e:
            logger.warning(f"Voice service failed to initialize: {e}", event="voice_warning")
            self.service_statuses["wakeword"] = f"DEGRADED: {e}"
            self.service_statuses["voice"] = f"DEGRADED: {e}"
            # Voice hardware failure must never prevent lifecycle startup
            self._set_state(LifecycleState.WAKEWORD_INITIALIZED)

    def _on_voice_state_changed(self, new_state: VoiceState) -> None:
        """Handle voice state transition; foreground UI window when listening for command."""
        if new_state == VoiceState.LISTENING:
            self._on_wakeword_detected()
        if self.container.ui_app and hasattr(self.container.ui_app, "on_voice_state_changed"):
            self.container.ui_app.on_voice_state_changed(new_state)

    def _on_wakeword_detected(self) -> None:
        logger.info("Wake-word detected! Bringing window to foreground.", event="wake_activated")
        if self.container.main_window:
            self.container.main_window.show_and_activate()

    def pause_listening(self) -> None:
        """Temporarily pause wake-word and voice listening."""
        if self.container.voice_orchestrator:
            self.container.voice_orchestrator.pause()
        if self.container.wakeword_service and self.container.wakeword_service.is_listening():
            self.container.wakeword_service.stop()
        self._set_state(LifecycleState.PAUSED)
        logger.info("JARVIS listening paused.", event="listening_paused")

    def resume_listening(self) -> None:
        """Resume wake-word listening."""
        if self.container.voice_orchestrator:
            self.container.voice_orchestrator.resume()
        if self.container.wakeword_service and not self.container.wakeword_service.is_listening():
            self.container.wakeword_service.start(on_wake=self._on_wakeword_detected)
        self._set_state(LifecycleState.READY)
        logger.info("JARVIS listening resumed.", event="listening_resumed")

    def shutdown(self) -> None:
        """Gracefully shut down all background threads, databases, and UI components."""
        if self.state in (LifecycleState.SHUTTING_DOWN, LifecycleState.STOPPED):
            return

        self._set_state(LifecycleState.SHUTTING_DOWN)
        logger.info("Initiating graceful shutdown of JARVIS...", event="shutdown_begin")

        # Stop background scheduler
        if self.container.scheduler_service:
            try:
                self.container.scheduler_service.stop()
            except Exception as e:
                logger.warning(f"Error stopping scheduler service: {e}")

        # 1. Stop voice orchestrator and wake word
        if self.container.voice_orchestrator:
            try:
                self.container.voice_orchestrator.stop()
            except Exception as e:
                logger.warning(f"Error stopping voice orchestrator: {e}")
        if self.container.wakeword_service:
            try:
                self.container.wakeword_service.stop()
            except Exception as e:
                logger.warning(f"Error stopping wakeword service: {e}")

        # 2. Close UI
        if self.container.ui_app:
            try:
                self.container.ui_app.quit()
            except Exception as e:
                logger.warning(f"Error stopping UI application: {e}")

        # 3. Shutdown plugins
        if self.container.plugin_manager:
            try:
                self.container.plugin_manager.shutdown_all()
            except Exception as e:
                logger.warning(f"Error shutting down plugins: {e}")

        # 4. Close Database
        if self.container.db_manager:
            try:
                self.container.db_manager.close()
            except Exception as e:
                logger.warning(f"Error closing database manager: {e}")

        # 4. Clean up temporary vision images
        if self.container.vision_input_handler:
            try:
                self.container.vision_input_handler.cleanup_expired_temp_files(max_age_seconds=0)
            except Exception as e:
                logger.debug(f"Error cleaning temporary vision files: {e}")

        # 5. Flush and close logs
        from app.logging import shutdown_logging
        shutdown_logging()

        self._set_state(LifecycleState.STOPPED)
        logger.info("JARVIS shutdown complete.", event="shutdown_complete")
