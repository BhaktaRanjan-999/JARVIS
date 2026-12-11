"""Central MemoryManager orchestrating persistence, privacy, retrieval, and conflict resolution."""

from datetime import datetime, timezone
import json
from typing import Any, Optional

from app.config.settings import MemorySettings
from app.database.repositories.audit import AuditRepository
from app.logging import get_logger
from app.memory.extractor import ExtractedMemory, MemoryExtractor, MemoryOperationType
from app.memory.models import MemoryCategory, MemoryItem, ProjectMemory
from app.memory.privacy import MemoryPrivacyFilter
from app.memory.retriever import MemoryRetriever
from app.memory.store import BaseMemoryStore

logger = get_logger("memory.manager")


class MemoryManager:
    """Manages the lifecycle, privacy verification, context injection, and conflict resolution of agent memories."""

    def __init__(
        self,
        store: BaseMemoryStore,
        settings: Optional[MemorySettings] = None,
        retriever: Optional[MemoryRetriever] = None,
        extractor: Optional[MemoryExtractor] = None,
        audit_repo: Optional[AuditRepository] = None,
    ):
        self.store = store
        self.settings = settings or MemorySettings()
        self.retriever = retriever or MemoryRetriever(store)
        self.extractor = extractor or MemoryExtractor()
        self.audit_repo = audit_repo

    def _audit_log(self, action: str, details: dict[str, Any]) -> None:
        """Record non-sensitive memory actions to audit repository."""
        if not self.audit_repo:
            return
        safe_details = {k: MemoryPrivacyFilter.sanitize_for_audit(str(v)) for k, v in details.items()}
        try:
            self.audit_repo.log_event(
                component="memory",
                action=action,
                permission_level="SAFE_EXECUTE",
                status="SUCCESS",
                details=safe_details,
            )
        except Exception as e:
            logger.debug(f"Audit log failed: {e}")

    def remember(
        self,
        key: str,
        content: str,
        category: MemoryCategory = MemoryCategory.USER_FACT,
        importance: float = 0.8,
        confidence: float = 1.0,
        source: str = "explicit",
        metadata: Optional[dict[str, Any]] = None,
    ) -> tuple[bool, str, Optional[MemoryItem]]:
        """Safely record a factual or preference memory item.
        
        Returns:
            (success, message, created_or_updated_item)
        """
        if not self.settings.enabled:
            return False, "Memory storage is currently disabled in settings.", None

        # 1. Privacy Filter Check
        is_sensitive, reason = MemoryPrivacyFilter.contains_sensitive_data(content)
        if is_sensitive:
            logger.warning(f"Memory persistence rejected by privacy guard: {reason}")
            self._audit_log("MEMORY_REJECTED_PRIVACY", {"reason": reason, "category": category.value})
            return False, f"Cannot store memory: {reason}", None

        # 2. Check for Existing Memory by Key (Conflict / Supersede resolution)
        existing = self.store.get_by_key(key, active_only=False)
        now_str = datetime.now(timezone.utc).isoformat()

        if existing:
            # Update and supersede old memory
            existing.content = content
            existing.category = category
            existing.importance = max(existing.importance, importance)
            existing.confidence = confidence
            existing.source = source
            existing.is_active = True
            existing.updated_at = now_str
            if metadata:
                existing.metadata.update(metadata)

            saved = self.store.save(existing)
            logger.info(f"Superseded memory '{key}': {content[:50]}...", event="memory_updated")
            self._audit_log("MEMORY_UPDATED", {"key": key, "category": category.value})
            return True, "I've updated that in my memory.", saved

        # 3. Duplicate Detection across Content
        similar = self.store.search(content[:30], category=category, active_only=True, limit=5)
        for cand in similar:
            if cand.content.lower().strip() == content.lower().strip():
                # Exact duplicate content exists, refresh it
                cand.updated_at = now_str
                cand.importance = max(cand.importance, importance)
                saved = self.store.save(cand)
                logger.info(f"Refreshed duplicate memory '{cand.key}'", event="memory_duplicate_refreshed")
                return True, "I already remember that.", saved

        # 4. Check Maximum Memory Count
        if self.store.count(active_only=True) >= self.settings.max_memories:
            return False, f"Memory capacity limit reached ({self.settings.max_memories} items).", None

        # 5. Create New Memory
        item = MemoryItem(
            key=key,
            content=content,
            category=category,
            importance=importance,
            confidence=confidence,
            source=source,
            is_active=True,
            metadata=metadata or {},
        )
        saved = self.store.save(item)
        logger.info(f"Stored memory [{category.value}] '{key}': {content[:50]}...", event="memory_created")
        self._audit_log("MEMORY_CREATED", {"key": key, "category": category.value})
        return True, "I'll remember that.", saved

    def forget(self, query_or_key: str) -> tuple[bool, str, int]:
        """Deactivate memories matching a key, prefix, or search terms.
        
        Returns:
            (success, message, count_deleted)
        """
        if not self.settings.enabled:
            return False, "Memory subsystem is disabled.", 0

        clean = query_or_key.strip()
        count = 0

        # Try direct key match first
        existing = self.store.get_by_key(clean, active_only=True)
        if existing:
            self.store.delete(existing.key)
            count += 1
        else:
            # Search by substring or semantic terms
            candidates = self.store.search(clean, active_only=True, limit=10)
            for c in candidates:
                self.store.delete(c.key)
                count += 1

        if count > 0:
            logger.info(f"Deactivated {count} memory records matching '{clean}'", event="memory_forgotten")
            self._audit_log("MEMORY_DELETED", {"query": clean, "count": count})
            return True, f"I've forgotten that ({count} item(s) removed).", count

        return False, f"I couldn't find any memories matching '{clean}'.", 0

    def review(
        self,
        category: Optional[MemoryCategory] = None,
        query: Optional[str] = None,
        limit: int = 50,
    ) -> list[MemoryItem]:
        """Retrieve active memories for user inspection."""
        if not self.settings.enabled:
            return []

        if query:
            return self.store.search(query, category=category, active_only=True, limit=limit)
        return self.store.list(category=category, active_only=True, limit=limit)

    def update_memory(
        self,
        key_or_id: str,
        new_content: str,
        new_category: Optional[MemoryCategory] = None,
        importance: Optional[float] = None,
    ) -> tuple[bool, str, Optional[MemoryItem]]:
        """Update an existing memory record."""
        if not self.settings.enabled:
            return False, "Memory is disabled.", None

        is_sensitive, reason = MemoryPrivacyFilter.contains_sensitive_data(new_content)
        if is_sensitive:
            return False, f"Update rejected: {reason}", None

        item = self.store.get(key_or_id) or self.store.get_by_key(key_or_id)
        if not item:
            return False, f"Memory item '{key_or_id}' not found.", None

        item.content = new_content
        if new_category:
            item.category = new_category
        if importance is not None:
            item.importance = importance
        item.updated_at = datetime.now(timezone.utc).isoformat()
        saved = self.store.save(item)

        self._audit_log("MEMORY_UPDATED", {"key": item.key})
        return True, "Memory updated successfully.", saved

    def get_relevant_context(self, user_query: str) -> str:
        """Query and format relevant long-term memory to inject into AI system instructions."""
        if not self.settings.enabled:
            return ""

        relevant = self.retriever.retrieve_relevant(
            query=user_query,
            limit=self.settings.max_retrieved_memories,
        )
        if not relevant:
            return ""

        self._audit_log("MEMORY_RETRIEVED", {"query": user_query[:40], "count": len(relevant)})
        return self.retriever.format_for_context(relevant)

    def search(
        self,
        query: str,
        category: Optional[MemoryCategory] = None,
        active_only: bool = True,
        limit: int = 20,
    ) -> list[MemoryItem]:
        """Search active or all memories matching a query string."""
        if not self.settings.enabled:
            return []
        return self.store.search(query=query, category=category, active_only=active_only, limit=limit)

    def save_project(self, project: ProjectMemory) -> MemoryItem:
        """Helper to save a structured ProjectMemory."""
        item = project.to_memory_item()
        _, _, saved = self.remember(
            key=item.key,
            content=item.content,
            category=MemoryCategory.PROJECT,
            importance=item.importance,
            confidence=1.0,
            metadata=item.metadata,
        )
        return saved or item

    def process_command(self, user_text: str) -> Optional[dict[str, Any]]:
        """Evaluate if user text is a direct memory command and execute it.
        
        Returns:
            Dictionary with result payload if handled, else None.
        """
        extracted = self.extractor.extract_from_message(user_text)

        if extracted.op_type == MemoryOperationType.REMEMBER and extracted.content and extracted.key:
            success, msg, item = self.remember(
                key=extracted.key,
                content=extracted.content,
                category=extracted.category,
                importance=extracted.importance,
                confidence=extracted.confidence,
            )
            return {
                "handled": True,
                "success": success,
                "message": msg,
                "item": item.model_dump() if item else None,
            }

        elif extracted.op_type == MemoryOperationType.FORGET and extracted.target_query:
            success, msg, count = self.forget(extracted.target_query)
            return {
                "handled": True,
                "success": success,
                "message": msg,
                "count": count,
            }

        elif extracted.op_type == MemoryOperationType.REVIEW:
            memories = self.review(category=extracted.category)
            if not memories:
                msg = "I don't have any stored memories recorded yet."
            else:
                items_str = "\n".join([f"• [{m.category.value}] {m.content}" for m in memories[:10]])
                msg = f"Here is what I remember:\n{items_str}"
            return {
                "handled": True,
                "success": True,
                "message": msg,
                "memories": [m.model_dump() for m in memories],
            }

        elif extracted.op_type == MemoryOperationType.EDIT and extracted.content and extracted.key:
            success, msg, item = self.remember(
                key=extracted.key,
                content=extracted.content,
                category=extracted.category,
                importance=extracted.importance,
            )
            return {
                "handled": True,
                "success": success,
                "message": msg,
                "item": item.model_dump() if item else None,
            }

        return None
