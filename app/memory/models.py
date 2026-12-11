"""Structured models and categories for JARVIS long-term memory."""

from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any, Optional
import uuid
from pydantic import BaseModel, Field


class MemoryCategory(str, Enum):
    """Categorization for structured long-term memory records."""
    USER_PREFERENCE = "USER_PREFERENCE"
    USER_FACT = "USER_FACT"
    PROJECT = "PROJECT"
    DEVICE = "DEVICE"
    LOCATION_REFERENCE = "LOCATION_REFERENCE"
    WORKFLOW = "WORKFLOW"
    IMPORTANT_CONTEXT = "IMPORTANT_CONTEXT"


class MemoryItem(BaseModel):
    """Normalized structured memory entity stored in database and injected into AI context."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique memory ID")
    key: str = Field(..., description="Unique semantic key (e.g. 'pref:response_style', 'project:jarvis')")
    content: str = Field(..., description="Natural language statement or factual information")
    category: MemoryCategory = Field(default=MemoryCategory.USER_FACT, description="Memory classification")
    importance: float = Field(default=0.5, ge=0.0, le=1.0, description="Importance score from 0.0 to 1.0")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence rating (1.0 for explicit, lower for inferred)")
    source: str = Field(default="explicit", description="Origin: explicit | inferred | system")
    is_active: bool = Field(default=True, description="Soft deletion status")
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_accessed_at: Optional[str] = Field(default=None)
    metadata: dict[str, Any] = Field(default_factory=dict, description="Arbitrary structured metadata")

    def to_context_string(self) -> str:
        """Format memory item for AI system instruction context injection."""
        return f"- [{self.category.value}] {self.content}"

    @classmethod
    def from_db_row(cls, row: dict[str, Any]) -> "MemoryItem":
        """Instantiate MemoryItem from a database dictionary representation."""
        cat_str = row.get("category", "USER_FACT")
        try:
            category = MemoryCategory(cat_str)
        except ValueError:
            category = MemoryCategory.USER_FACT

        meta_raw = row.get("metadata_json", "{}")
        meta_dict = {}
        if isinstance(meta_raw, str):
            try:
                meta_dict = json.loads(meta_raw)
            except Exception:
                meta_dict = {}
        elif isinstance(meta_raw, dict):
            meta_dict = meta_raw

        return cls(
            id=row["id"],
            key=row["key"],
            content=row["value"],
            category=category,
            importance=float(row.get("importance", 0.5)),
            confidence=float(row.get("confidence", 1.0)),
            source=row.get("source", "explicit"),
            is_active=bool(row.get("is_active", 1)),
            created_at=row.get("created_at", datetime.now(timezone.utc).isoformat()),
            updated_at=row.get("updated_at", datetime.now(timezone.utc).isoformat()),
            last_accessed_at=row.get("last_accessed_at"),
            metadata=meta_dict,
        )


class ProjectMemory(BaseModel):
    """Specialized structured memory model for development projects."""
    name: str = Field(..., description="Project name")
    description: Optional[str] = Field(default=None, description="Project summary or goal")
    tech_stack: list[str] = Field(default_factory=list, description="Technologies, frameworks, and languages")
    location: Optional[str] = Field(default=None, description="Absolute root directory on disk")
    root_path: Optional[str] = Field(default=None, description="Absolute root directory on disk (alias for location)")
    config: dict[str, Any] = Field(default_factory=dict, description="Configuration parameters")
    status: Optional[str] = Field(default="active", description="Current status: active | archived | planning")
    notes: Optional[str] = Field(default=None, description="Additional context or notes")

    def to_content_string(self) -> str:
        """Format project into readable summary."""
        parts = [f"Project: {self.name}"]
        if self.description:
            parts.append(f"Description: {self.description}")
        loc = self.location or self.root_path
        if loc:
            parts.append(f"Location: {loc}")
        if self.tech_stack:
            parts.append(f"Tech: {', '.join(self.tech_stack)}")
        if self.status:
            parts.append(f"Status: {self.status}")
        if self.notes:
            parts.append(f"Notes: {self.notes}")
        return " | ".join(parts)

    def to_context_string(self) -> str:
        """Alias for to_content_string."""
        return self.to_content_string()

    def to_memory_item(self, importance: float = 0.9) -> MemoryItem:
        """Convert project representation to a canonical MemoryItem."""
        clean_key = f"project:{self.name.lower().replace(' ', '_')}"
        loc = self.location or self.root_path
        return MemoryItem(
            key=clean_key,
            content=self.to_content_string(),
            category=MemoryCategory.PROJECT,
            importance=importance,
            confidence=1.0,
            source="explicit",
            metadata={
                "project_name": self.name,
                "location": loc,
                "root_path": loc,
                "tech_stack": self.tech_stack,
                "status": self.status,
                "notes": self.notes,
                "config": self.config,
            },
        )
