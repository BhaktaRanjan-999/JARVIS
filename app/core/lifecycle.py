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
from app.security.policy import SecurityManager
from app.tools.builtin.system_info import SystemInfoTool
from app.tools.builtin.echo import EchoTool
from app.ai.providers.factory import get_ai_provider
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
        """Initialize permission policies and audit logging."""
        try:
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
        """Register built-in tools and instantiate AI provider with fallback."""
        try:
            # Register initial foundation tools
            self.container.tool_registry.register(SystemInfoTool())
            self.container.tool_registry.register(EchoTool())
            self.service_statuses["tools"] = f"OK ({len(self.container.tool_registry.list_tools())} tools)"

            # Initialize AI provider (falls back gracefully to MockAIProvider if unconfigured)
            try:
                self.container.ai_provider = get_ai_provider(self.settings.ai)
                self.service_statuses["ai"] = f"OK ({self.container.ai_provider.name})"
            except Exception as ai_err:
                logger.warning(f"AI provider failed to initialize: {ai_err}", event="ai_init_warning")
                self.service_statuses["ai"] = f"DEGRADED: {ai_err}"

            self._set_state(LifecycleState.SERVICES_INITIALIZED)
        except Exception as e:
            self.service_statuses["core_services"] = f"FAILED: {e}"
            logger.error("Failed initializing core services", event="services_error", exc_info=True)
            raise

    def _initialize_tray_and_ui(self) -> None:
        """Initialize PySide6 desktop window and system tray icon."""
        try:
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

            self.service_statuses["ui"] = "OK"
            self.service_statuses["tray"] = "OK"
            self._set_state(LifecycleState.TRAY_INITIALIZED)
        except Exception as e:
            # Graceful degradation if UI fails to initialize (e.g. headless without display server)
            logger.warning(f"UI/Tray initialization skipped or degraded: {e}", event="ui_degraded")
            self.service_statuses["ui"] = f"DEGRADED: {e}"
            self.service_statuses["tray"] = f"DEGRADED: {e}"

    def _initialize_wakeword(self) -> None:
        """Initialize wake-word detection engine."""
        try:
            wakeword = PlaceholderWakeWordService(self.settings.wakeword)
            if self.settings.wakeword.enabled:
                wakeword.start(on_wake=self._on_wakeword_detected)
            self.container.wakeword_service = wakeword
            self.service_statuses["wakeword"] = "OK" if self.settings.wakeword.enabled else "STANDBY"
            self._set_state(LifecycleState.WAKEWORD_INITIALIZED)
        except Exception as e:
            logger.warning(f"Wake-word service failed to initialize: {e}", event="wakeword_warning")
            self.service_statuses["wakeword"] = f"DEGRADED: {e}"

    def _on_wakeword_detected(self) -> None:
        logger.info("Wake-word detected! Bringing window to foreground.", event="wake_activated")
        if self.container.main_window:
            self.container.main_window.show_and_activate()

    def pause_listening(self) -> None:
        """Temporarily pause wake-word and voice listening."""
        if self.container.wakeword_service and self.container.wakeword_service.is_listening():
            self.container.wakeword_service.stop()
        self._set_state(LifecycleState.PAUSED)
        logger.info("JARVIS listening paused.", event="listening_paused")

    def resume_listening(self) -> None:
        """Resume wake-word listening."""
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

        # 1. Stop wake word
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

        # 3. Close Database
        if self.container.db_manager:
            try:
                self.container.db_manager.close()
            except Exception as e:
                logger.warning(f"Error closing database manager: {e}")

        # 4. Flush and close logs
        from app.logging import shutdown_logging
        shutdown_logging()

        self._set_state(LifecycleState.STOPPED)
        logger.info("JARVIS shutdown complete.", event="shutdown_complete")
