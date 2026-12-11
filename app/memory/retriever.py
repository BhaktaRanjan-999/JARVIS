"""Memory retrieval and relevance ranking subsystem with embedding abstraction."""

from abc import ABC, abstractmethod
import math
import re
from typing import Optional

from app.logging import get_logger
from app.memory.models import MemoryCategory, MemoryItem
from app.memory.store import BaseMemoryStore

logger = get_logger("memory.retriever")

STOPWORDS = {
    "a", "an", "the", "in", "on", "at", "to", "for", "of", "and", "or",
    "is", "are", "was", "were", "be", "been", "it", "its", "that", "this",
    "what", "where", "when", "how", "who", "which", "my", "your", "i", "you",
    "me", "do", "does", "did", "tell", "show", "can", "please",
}

# Category affinity mappings based on intent keywords in query
CATEGORY_AFFINITIES = {
    MemoryCategory.LOCATION_REFERENCE: {"where", "location", "folder", "path", "directory", "stored", "place"},
    MemoryCategory.PROJECT: {"project", "coding", "code", "repo", "repository", "app", "stack", "framework"},
    MemoryCategory.USER_PREFERENCE: {"prefer", "preference", "like", "favorite", "style", "mode", "concise", "detailed"},
    MemoryCategory.DEVICE: {"device", "monitor", "audio", "mic", "microphone", "speaker", "pc", "laptop", "screen"},
    MemoryCategory.WORKFLOW: {"workflow", "routine", "schedule", "deploy", "build", "process", "steps"},
    MemoryCategory.USER_FACT: {"name", "live", "work", "role", "job", "email", "birthday", "fact"},
}


class BaseEmbeddingProvider(ABC):
    """Abstract provider for computing text vector embeddings."""

    @abstractmethod
    def embed_text(self, text: str) -> list[float]:
        """Generate float vector embedding for a single text."""
        pass


class MockEmbeddingProvider(BaseEmbeddingProvider):
    """Deterministic offline embedding provider using character trigram hashing."""

    def __init__(self, dimension: int = 64):
        self.dimension = dimension

    def embed_text(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        clean = text.lower().strip()
        if not clean:
            return vec

        for i in range(len(clean) - 2):
            trigram = clean[i:i + 3]
            idx = hash(trigram) % self.dimension
            vec[idx] += 1.0

        # Normalize
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec


class MemoryRetriever:
    """Ranks and retrieves relevant memory items for user queries."""

    def __init__(
        self,
        store: BaseMemoryStore,
        embedding_provider: Optional[BaseEmbeddingProvider] = None,
    ):
        self.store = store
        self.embedding_provider = embedding_provider or MockEmbeddingProvider()

    def tokenize(self, text: str) -> set[str]:
        """Extract alphanumeric tokens excluding common stopwords."""
        words = re.findall(r"\b[a-zA-Z0-9_-]{2,}\b", text.lower())
        return {w for w in words if w not in STOPWORDS}

    def compute_relevance(self, query: str, item: MemoryItem) -> float:
        """Compute composite relevance score between query and memory item."""
        q_tokens = self.tokenize(query)
        if not q_tokens:
            return 0.0

        # Memory content and key tokens
        item_text = f"{item.key} {item.content}".lower()
        item_tokens = self.tokenize(item_text)

        # 1. Lexical Token Overlap
        overlap = len(q_tokens.intersection(item_tokens))
        if overlap == 0:
            # Check for exact substring match
            if any(token in item_text for token in q_tokens):
                overlap = 0.5
            else:
                return 0.0

        overlap_score = overlap / len(q_tokens)

        # 2. Phrase matching boost
        phrase_boost = 1.0
        clean_q = query.lower().strip(" .?!\"'")
        if clean_q in item.content.lower() or item.content.lower() in clean_q:
            phrase_boost = 1.8

        # 3. Category affinity boost
        affinity_boost = 1.0
        keywords = CATEGORY_AFFINITIES.get(item.category, set())
        if any(kw in clean_q for kw in keywords):
            affinity_boost = 1.4

        # 4. Importance & Confidence multipliers
        importance_weight = 0.5 + (0.5 * item.importance)
        confidence_weight = 0.6 + (0.4 * item.confidence)

        total_score = overlap_score * phrase_boost * affinity_boost * importance_weight * confidence_weight
        return total_score

    def retrieve_relevant(
        self,
        query: str,
        limit: int = 5,
        min_score: float = 0.15,
        category: Optional[MemoryCategory] = None,
    ) -> list[MemoryItem]:
        """Search and rank active memories relevant to the user query."""
        all_active = self.store.list(category=category, active_only=True, limit=500)
        if not all_active:
            return []

        if not query or not query.strip():
            # Return active user preferences sorted by importance when no query is specified
            prefs = [item for item in all_active if item.category == MemoryCategory.USER_PREFERENCE]
            prefs.sort(key=lambda x: x.importance, reverse=True)
            top_items = prefs[:limit]
            for item in top_items:
                try:
                    self.store.touch(item.id)
                except Exception:
                    pass
            return top_items

        scored_items: list[tuple[float, MemoryItem]] = []
        for item in all_active:
            score = self.compute_relevance(query, item)
            if score >= min_score:
                scored_items.append((score, item))

        # Sort by score descending
        scored_items.sort(key=lambda x: x[0], reverse=True)
        top_items = [item for _, item in scored_items[:limit]]

        # Touch last accessed timestamp
        for item in top_items:
            try:
                self.store.touch(item.id)
            except Exception:
                pass

        logger.info(
            f"Retrieved {len(top_items)} relevant memories for query '{query[:40]}...'",
            event="memories_retrieved",
            count=len(top_items),
        )
        return top_items

    @classmethod
    def format_for_context(cls, memories: list[MemoryItem]) -> str:
        """Format memories into a clean Markdown block for AI context."""
        if not memories:
            return ""

        lines = [
            "### Relevant Stored User Memory & Context (Persistent Knowledge):",
            "The following facts and preferences were explicitly stored or verified by the user across previous interactions:",
        ]
        for item in memories:
            lines.append(f"- [{item.category.value}] {item.content}")

        lines.append("Use these personalized preferences and facts to inform your response.")
        return "\n".join(lines)
