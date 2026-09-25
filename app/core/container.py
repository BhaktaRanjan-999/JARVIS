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

        # Security
        self.security_manager: Optional[SecurityManager] = None

        # Tools
        self.tool_registry: ToolRegistry = ToolRegistry()

        # AI
        self.ai_provider: Optional[BaseAIProvider] = None

        # Voice
        self.wakeword_service: Optional[BaseWakeWordService] = None

        # UI & Windows Tray
        self.ui_app: Optional[Any] = None
        self.tray_manager: Optional[Any] = None
        self.main_window: Optional[Any] = None
