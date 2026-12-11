"""Memory storage interface and SQLite database implementation."""

from abc import ABC, abstractmethod
import json
from typing import List, Optional

from app.database.repositories.memory import MemoryRepository
from app.logging import get_logger
from app.memory.models import MemoryCategory, MemoryItem

logger = get_logger("memory.store")


class BaseMemoryStore(ABC):
    """Abstract interface defining operations for persistent memory storage."""

    @abstractmethod
    def save(self, item: MemoryItem) -> MemoryItem:
        """Persist or update a memory item."""
        pass

    @abstractmethod
    def get(self, mem_id: str) -> Optional[MemoryItem]:
        """Fetch memory item by ID."""
        pass

    @abstractmethod
    def get_by_key(self, key: str, active_only: bool = True) -> Optional[MemoryItem]:
        """Fetch memory item by key."""
        pass

    @abstractmethod
    def list(
        self,
        category: Optional[MemoryCategory] = None,
        active_only: bool = True,
        limit: int = 100,
    ) -> List[MemoryItem]:
        """List memory items."""
        pass

    @abstractmethod
    def search(
        self,
        query: str,
        category: Optional[MemoryCategory] = None,
        active_only: bool = True,
        limit: int = 20,
    ) -> List[MemoryItem]:
        """Search memory items by query string."""
        pass

    @abstractmethod
    def delete(self, key_or_id: str, hard: bool = False) -> bool:
        """Deactivate or remove a memory item."""
        pass

    @abstractmethod
    def touch(self, key_or_id: str) -> None:
        """Update last_accessed_at timestamp."""
        pass

    @abstractmethod
    def count(self, active_only: bool = True) -> int:
        """Count memory items."""
        pass


class DatabaseMemoryStore(BaseMemoryStore):
    """SQLite-backed implementation of BaseMemoryStore using MemoryRepository."""

    def __init__(self, repository: MemoryRepository):
        self.repository = repository

    def save(self, item: MemoryItem) -> MemoryItem:
        meta_str = json.dumps(item.metadata) if item.metadata else "{}"
        self.repository.set_memory(
            key=item.key,
            value=item.content,
            category=item.category.value,
            confidence=item.confidence,
            importance=item.importance,
            source=item.source,
            metadata_json=meta_str,
            is_active=1 if item.is_active else 0,
            mem_id=item.id,
        )
        return item

    def get(self, mem_id: str) -> Optional[MemoryItem]:
        row = self.repository.get_by_id(mem_id)
        if not row:
            return None
        return MemoryItem.from_db_row(row)

    def get_by_key(self, key: str, active_only: bool = True) -> Optional[MemoryItem]:
        row = self.repository.get_memory(key, active_only=active_only)
        if not row:
            return None
        return MemoryItem.from_db_row(row)

    def list(
        self,
        category: Optional[MemoryCategory] = None,
        active_only: bool = True,
        limit: int = 100,
    ) -> List[MemoryItem]:
        cat_str = category.value if category else None
        rows = self.repository.list_memories(category=cat_str, active_only=active_only, limit=limit)
        return [MemoryItem.from_db_row(r) for r in rows]

    def search(
        self,
        query: str,
        category: Optional[MemoryCategory] = None,
        active_only: bool = True,
        limit: int = 20,
    ) -> List[MemoryItem]:
        cat_str = category.value if category else None
        rows = self.repository.search_memories(
            query_text=query,
            category=cat_str,
            active_only=active_only,
            limit=limit,
        )
        return [MemoryItem.from_db_row(r) for r in rows]

    def delete(self, key_or_id: str, hard: bool = False) -> bool:
        # Check by key first
        res = self.repository.delete_memory(key_or_id, hard=hard)
        if not res:
            res = self.repository.deactivate_memory(key_or_id)
        return res

    def touch(self, key_or_id: str) -> None:
        self.repository.touch_memory(key_or_id)

    def count(self, active_only: bool = True) -> int:
        return self.repository.count_memories(active_only=active_only)
