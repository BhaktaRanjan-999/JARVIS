"""Context management for session history, active window, and system state."""

from typing import Any, Optional
from app.ai.models import ChatMessage
from app.database.repositories.conversations import ConversationRepository


class ContextManager:
    """Manages active conversation window and context token budget."""

    def __init__(self, conversation_repo: ConversationRepository):
        self.conversation_repo = conversation_repo
        self.active_conversation_id: Optional[str] = None

    def get_or_create_active_conversation(self) -> str:
        if not self.active_conversation_id:
            self.active_conversation_id = self.conversation_repo.create_conversation("Default Session")
        return self.active_conversation_id

    def add_message(self, role: str, content: str) -> None:
        conv_id = self.get_or_create_active_conversation()
        self.conversation_repo.add_message(conv_id, role, content)

    def get_recent_messages(self, limit: int = 20) -> list[ChatMessage]:
        if not self.active_conversation_id:
            return []
        raw_msgs = self.conversation_repo.get_messages(self.active_conversation_id)
        recent = raw_msgs[-limit:] if len(raw_msgs) > limit else raw_msgs
        return [ChatMessage(role=m["role"], content=m["content"]) for m in recent]
