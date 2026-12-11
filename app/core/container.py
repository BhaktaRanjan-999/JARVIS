"""Dependency injection and service container for JARVIS."""

from typing import Any, Optional
from app.config.settings import Settings
from app.database.connection import DatabaseManager
from app.database.repositories.audit import AuditRepository
from app.database.repositories.conversations import ConversationRepository
from app.database.repositories.memory import MemoryRepository
from app.database.repositories.settings import SettingsRepository
from app.database.repositories.tasks import TaskRepository
from app.security.policy import SecurityManager
from app.tools.registry import ToolRegistry
from app.ai.base import BaseAIProvider
from app.voice.base import BaseWakeWordService


class ServiceContainer:
    """Central container managing all initialized singleton services and subsystems."""

    def __init__(self, settings: Settings):
        self.settings: Settings = settings

        # Database & Repositories
        self.db_manager: Optional[DatabaseManager] = None
        self.conversation_repo: Optional[ConversationRepository] = None
        self.audit_repo: Optional[AuditRepository] = None
        self.memory_repo: Optional[MemoryRepository] = None
        self.settings_repo: Optional[SettingsRepository] = None
        self.task_repo: Optional[TaskRepository] = None
        self.reminder_repo: Optional[Any] = None
        self.automation_repo: Optional[Any] = None
        self.notification_repo: Optional[Any] = None
        self.timer_repo: Optional[Any] = None
        self.workspace_repo: Optional[Any] = None

        # Memory Subsystem
        self.memory_store: Optional[Any] = None
        self.memory_manager: Optional[Any] = None

        # Notifications & Automation (Phase 11)
        self.notification_service: Optional[Any] = None
        self.task_manager: Optional[Any] = None
        self.reminder_manager: Optional[Any] = None
        self.timer_manager: Optional[Any] = None
        self.automation_engine: Optional[Any] = None
        self.scheduler_service: Optional[Any] = None

        # Developer / Coding Agent Subsystem (Phase 12)
        self.secret_protector: Optional[Any] = None
        self.workspace_manager: Optional[Any] = None
        self.code_reader: Optional[Any] = None
        self.controlled_terminal: Optional[Any] = None
        self.code_editor: Optional[Any] = None
        self.test_runner: Optional[Any] = None
        self.git_manager: Optional[Any] = None
        self.project_analyzer: Optional[Any] = None

        # Vision & Screen Understanding Subsystem (Phase 13)
        self.vision_provider: Optional[Any] = None
        self.ocr_provider: Optional[Any] = None
        self.vision_input_handler: Optional[Any] = None
        self.vision_privacy_protector: Optional[Any] = None
        self.screen_analyzer: Optional[Any] = None
        self.visual_error_analyzer: Optional[Any] = None
        self.browser_vision_service: Optional[Any] = None
        self.camera_service: Optional[Any] = None

        # Plugins, Skills & Integrations Subsystem (Phase 14)
        self.event_bus: Optional[Any] = None
        self.plugin_manager: Optional[Any] = None
        self.media_provider: Optional[Any] = None
        self.github_provider: Optional[Any] = None
        self.email_provider: Optional[Any] = None
        self.calendar_provider: Optional[Any] = None
        self.chat_provider: Optional[Any] = None
        self.smarthome_provider: Optional[Any] = None
        self.gameserver_provider: Optional[Any] = None
        self.companion_manager: Optional[Any] = None

        # Security
        self.security_manager: Optional[SecurityManager] = None
        self.confirmation_manager: Optional[Any] = None

        # Tools
        self.tool_registry: ToolRegistry = ToolRegistry()

        # AI & Reasoning
        self.ai_provider: Optional[BaseAIProvider] = None
        self.context_manager: Optional[Any] = None
        self.tool_router: Optional[Any] = None
        self.command_processor: Optional[Any] = None

        # Voice
        self.wakeword_service: Optional[BaseWakeWordService] = None
        self.voice_orchestrator: Optional[Any] = None

        # UI & Windows Tray
        self.ui_app: Optional[Any] = None
        self.tray_manager: Optional[Any] = None
        self.main_window: Optional[Any] = None

        # System & Backup (Phase 15)
        self.backup_manager: Optional[Any] = None
