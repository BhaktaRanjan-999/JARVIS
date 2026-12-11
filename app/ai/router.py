"""Central Tool Router for JARVIS.

Coordinates the complete interaction loop:
User command -> AI reasoning -> Tool call -> Permission check -> Confirmation -> Tool execution -> Tool result -> AI -> Final response.
Inherits from the unified CommandProcessor.
"""

from typing import Any, Callable, Optional
from app.ai.base import BaseAIProvider
from app.ai.command_processor import CommandProcessor
from app.ai.context import ConversationContextManager
from app.ai.models import (
    AIIntent,
    ChatMessage,
    ChatResponse,
    CommandResponse,
    RouterResponse,
    ToolCall,
)
from app.database.repositories.audit import AuditRepository
from app.logging import get_logger
from app.security.confirmation import ConfirmationManager
from app.security.permissions import PermissionLevel
from app.security.policy import SecurityManager
from app.tools.registry import ToolRegistry

logger = get_logger("ai.router")


class ToolRouter(CommandProcessor):
    """Central router coordinating AI reasoning, safety policies, tool execution, and planning."""

    def __init__(
        self,
        ai_provider: BaseAIProvider,
        tool_registry: ToolRegistry,
        security_manager: Optional[SecurityManager] = None,
        context_manager: Optional[ConversationContextManager] = None,
        confirmation_manager: Optional[ConfirmationManager] = None,
        audit_repo: Optional[AuditRepository] = None,
        confirmation_callback: Optional[Callable[[str, PermissionLevel, dict[str, Any]], bool]] = None,
    ):
        super().__init__(
            ai_provider=ai_provider,
            tool_registry=tool_registry,
            security_manager=security_manager,
            context_manager=context_manager,
            confirmation_manager=confirmation_manager,
            audit_repo=audit_repo,
            confirmation_callback=confirmation_callback,
        )

    def route_command(self, user_command: str) -> RouterResponse:
        """Route user input through AI reasoning, safety checks, tools, or multi-step plans."""
        return self.process_command(user_command)
