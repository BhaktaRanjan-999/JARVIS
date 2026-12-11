"""Built-in tools for explicit AI memory operations."""

from typing import Optional, Type
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.memory.manager import MemoryManager
from app.memory.models import MemoryCategory
from app.security.permissions import PermissionLevel
from app.tools.base import BaseTool, ToolResult

logger = get_logger("tools.memory")


class RememberFactInput(BaseModel):
    """Input parameters for RememberFactTool."""
    key: str = Field(..., description="Unique semantic key (e.g. 'project:location', 'preference:response_style')")
    content: str = Field(..., description="Fact or preference content to remember permanently")
    category: Optional[str] = Field(default="USER_FACT", description="Memory category: USER_PREFERENCE | USER_FACT | PROJECT | DEVICE | LOCATION_REFERENCE | WORKFLOW")
    importance: Optional[float] = Field(default=0.8, ge=0.0, le=1.0, description="Importance weighting")


class RememberFactTool(BaseTool):
    """Persists a fact, preference, or project detail to long-term memory."""

    def __init__(self, memory_manager: Optional[MemoryManager] = None):
        self._manager = memory_manager

    @property
    def manager(self) -> Optional[MemoryManager]:
        return self._manager

    def set_manager(self, manager: MemoryManager) -> None:
        self._manager = manager

    @property
    def name(self) -> str:
        return "remember_fact"

    @property
    def description(self) -> str:
        return "Store an explicit user fact, preference, or project information into persistent long-term memory."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return RememberFactInput

    def execute(self, params: RememberFactInput) -> ToolResult:
        if not self._manager:
            return ToolResult.fail("MemoryManager is not configured.")

        try:
            cat = MemoryCategory(params.category.upper())
        except ValueError:
            cat = MemoryCategory.USER_FACT

        success, msg, item = self._manager.remember(
            key=params.key,
            content=params.content,
            category=cat,
            importance=params.importance or 0.8,
            confidence=1.0,
            source="explicit",
        )
        if not success:
            return ToolResult.fail(msg)

        return ToolResult.ok(
            data={"key": params.key, "content": params.content, "category": cat.value},
            message=msg,
        )


class RecallMemoryInput(BaseModel):
    """Input parameters for RecallMemoryTool."""
    query: str = Field(..., description="Keywords or search query to look up in stored memory")
    category: Optional[str] = Field(default=None, description="Optional category filter")


class RecallMemoryTool(BaseTool):
    """Searches and recalls stored facts from long-term memory."""

    def __init__(self, memory_manager: Optional[MemoryManager] = None):
        self._manager = memory_manager

    @property
    def manager(self) -> Optional[MemoryManager]:
        return self._manager

    def set_manager(self, manager: MemoryManager) -> None:
        self._manager = manager

    @property
    def name(self) -> str:
        return "recall_memory"

    @property
    def description(self) -> str:
        return "Search and retrieve relevant personalized memories, facts, or preferences based on a query."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return RecallMemoryInput

    def execute(self, params: RecallMemoryInput) -> ToolResult:
        if not self._manager:
            return ToolResult.fail("MemoryManager is not configured.")

        cat = None
        if params.category:
            try:
                cat = MemoryCategory(params.category.upper())
            except ValueError:
                cat = None

        results = self._manager.retriever.retrieve_relevant(query=params.query, category=cat, limit=5)
        formatted = [
            {"key": r.key, "content": r.content, "category": r.category.value, "importance": r.importance}
            for r in results
        ]
        return ToolResult.ok(
            data={"query": params.query, "count": len(formatted), "results": formatted},
            message=f"Found {len(formatted)} relevant memory items.",
        )


class ForgetMemoryInput(BaseModel):
    """Input parameters for ForgetMemoryTool."""
    query: str = Field(..., description="Key or keywords of the memory to remove or forget")


class ForgetMemoryTool(BaseTool):
    """Deactivates/removes memories matching a key or topic."""

    def __init__(self, memory_manager: Optional[MemoryManager] = None):
        self._manager = memory_manager

    @property
    def manager(self) -> Optional[MemoryManager]:
        return self._manager

    def set_manager(self, manager: MemoryManager) -> None:
        self._manager = manager

    @property
    def name(self) -> str:
        return "forget_memory"

    @property
    def description(self) -> str:
        return "Remove or deactivate stored memories matching a specific topic, key, or preference."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.SAFE_EXECUTE

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ForgetMemoryInput

    def execute(self, params: ForgetMemoryInput) -> ToolResult:
        if not self._manager:
            return ToolResult.fail("MemoryManager is not configured.")

        success, msg, count = self._manager.forget(params.query)
        if not success:
            return ToolResult.fail(msg)

        return ToolResult.ok(data={"query": params.query, "count": count, "count_deleted": count}, message=msg)


class ListMemoriesInput(BaseModel):
    """Input parameters for ListMemoriesTool."""
    category: Optional[str] = Field(default=None, description="Optional category filter")
    limit: Optional[int] = Field(default=20, ge=1, le=100, description="Max memories to return")


class ListMemoriesTool(BaseTool):
    """Lists stored active memories for user inspection."""

    def __init__(self, memory_manager: Optional[MemoryManager] = None):
        self._manager = memory_manager

    @property
    def manager(self) -> Optional[MemoryManager]:
        return self._manager

    def set_manager(self, manager: MemoryManager) -> None:
        self._manager = manager

    @property
    def name(self) -> str:
        return "list_memories"

    @property
    def description(self) -> str:
        return "List all stored user memories and preferences, optionally filtered by category."

    @property
    def required_permission(self) -> PermissionLevel:
        return PermissionLevel.READ

    @property
    def input_schema(self) -> Type[BaseModel]:
        return ListMemoriesInput

    def execute(self, params: ListMemoriesInput) -> ToolResult:
        if not self._manager:
            return ToolResult.fail("MemoryManager is not configured.")

        cat = None
        if params.category:
            try:
                cat = MemoryCategory(params.category.upper())
            except ValueError:
                cat = None

        items = self._manager.review(category=cat, limit=params.limit or 20)
        formatted = [
            {"key": m.key, "content": m.content, "category": m.category.value, "importance": m.importance, "created_at": m.created_at}
            for m in items
        ]
        return ToolResult.ok(
            data={"count": len(formatted), "memories": formatted},
            message=f"Retrieved {len(formatted)} memory records.",
        )
