"""Extracts explicit, inferred, and management memory operations from natural language."""

from enum import Enum
import re
from typing import Optional
from pydantic import BaseModel, Field

from app.logging import get_logger
from app.memory.models import MemoryCategory
from app.memory.privacy import MemoryPrivacyFilter

logger = get_logger("memory.extractor")


class MemoryOperationType(str, Enum):
    """Operation intent classified from user message."""
    REMEMBER = "REMEMBER"
    FORGET = "FORGET"
    REVIEW = "REVIEW"
    EDIT = "EDIT"
    INFERRED = "INFERRED"
    NONE = "NONE"


class ExtractedMemory(BaseModel):
    """Normalized payload representing an extracted memory operation."""
    op_type: MemoryOperationType = Field(..., description="Operation type")
    key: Optional[str] = Field(default=None, description="Semantic key")
    content: Optional[str] = Field(default=None, description="Extracted memory content")
    category: MemoryCategory = Field(default=MemoryCategory.USER_FACT, description="Classified category")
    importance: float = Field(default=0.7, ge=0.0, le=1.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    requires_confirmation: bool = Field(default=False)
    confirmation_prompt: Optional[str] = Field(default=None)
    target_query: Optional[str] = Field(default=None, description="Query string for forget or review")


class MemoryExtractor:
    """Parses natural-language commands and dialogue to extract structured memory operations."""

    EXPLICIT_REMEMBER_PREFIXES = [
        "remember that ",
        "remember ",
        "please remember that ",
        "please remember ",
        "don't forget that ",
        "don't forget ",
        "do not forget that ",
        "do not forget ",
        "make note that ",
        "make a note that ",
        "keep in mind that ",
        "note that ",
    ]

    FORGET_PREFIXES = [
        "forget that",
        "forget my preference for ",
        "forget my ",
        "forget about ",
        "forget everything you remember about ",
        "forget everything about ",
        "forget ",
        "delete memory about ",
        "delete the memory about ",
        "delete my memory of ",
        "delete memory ",
        "remove memory about ",
        "remove my preference for ",
    ]

    REVIEW_PHRASES = [
        "what do you remember about me",
        "what do you remember about my projects",
        "what do you remember about my project",
        "what do you remember about",
        "what do you remember",
        "what are my stored preferences",
        "what are my preferences",
        "show my stored preferences",
        "show my preferences",
        "show what you remember",
        "show memories",
        "list memories",
        "list my preferences",
    ]

    EDIT_PREFIXES = [
        "change my preferred response style to ",
        "change my preference for ",
        "update my project location to ",
        "update my project location ",
        "change the name of that project to ",
        "change my ",
        "update my ",
    ]

    @classmethod
    def classify_category(cls, text: str) -> MemoryCategory:
        """Infer MemoryCategory from textual signals."""
        lower = text.lower()

        # Preference signals
        if any(w in lower for w in ["prefer", "preference", "like to", "favorite", "mode", "concise", "detailed", "style", "theme"]):
            return MemoryCategory.USER_PREFERENCE

        # Project signals
        if any(w in lower for w in ["project", "codebase", "repository", "repo", "coding project", "tech stack", "framework"]):
            return MemoryCategory.PROJECT

        # Location signals
        if any(w in lower for w in ["location", "located in", "directory", "folder", "path", "drive", "in d:\\", "in c:\\"]):
            return MemoryCategory.LOCATION_REFERENCE

        # Device signals
        if any(w in lower for w in ["microphone", "mic", "monitor", "speaker", "audio device", "laptop", "desktop", "gpu"]):
            return MemoryCategory.DEVICE

        # Workflow signals
        if any(w in lower for w in ["workflow", "routine", "build step", "deployment", "schedule"]):
            return MemoryCategory.WORKFLOW

        # Important context
        if any(w in lower for w in ["always", "never", "critical", "important context"]):
            return MemoryCategory.IMPORTANT_CONTEXT

        return MemoryCategory.USER_FACT

    @classmethod
    def generate_semantic_key(cls, content: str, category: MemoryCategory) -> str:
        """Construct a stable, deterministic semantic key to prevent duplicate sprawl."""
        clean = content.lower().strip(" .?!\"'")

        # User preferences
        if category == MemoryCategory.USER_PREFERENCE:
            if "concise" in clean or "detailed" in clean or "style" in clean:
                return "preference:response_style"
            if "mode" in clean or "theme" in clean:
                return "preference:ui_theme"
            if "python" in clean:
                return "preference:primary_language"
            words = re.findall(r"\b[a-z]{3,}\b", clean)
            return f"preference:{'_'.join(words[:3])}"

        # Project
        if category in (MemoryCategory.PROJECT, MemoryCategory.LOCATION_REFERENCE):
            if "project" in clean and ("location" in clean or "path" in clean or "in " in clean):
                return "project:main:location"
            if "jarvis" in clean:
                return "project:jarvis:info"
            words = re.findall(r"\b[a-z]{3,}\b", clean)
            return f"project:{'_'.join(words[:3])}"

        # General
        words = re.findall(r"\b[a-z]{3,}\b", clean)
        sub = "_".join(words[:3]) if words else "item"
        return f"{category.value.lower()}:{sub}"

    def extract_from_message(self, user_text: str) -> ExtractedMemory:
        """Parse user message and identify memory operations."""
        clean_text = user_text.strip()
        lower = clean_text.lower()

        # 1. Review Triggers
        for phrase in self.REVIEW_PHRASES:
            if lower.startswith(phrase) or lower == phrase:
                cat = None
                if "project" in lower:
                    cat = MemoryCategory.PROJECT
                elif "preference" in lower:
                    cat = MemoryCategory.USER_PREFERENCE
                return ExtractedMemory(
                    op_type=MemoryOperationType.REVIEW,
                    category=cat or MemoryCategory.USER_FACT,
                    target_query=clean_text,
                )

        # 2. Forget / Deletion Triggers
        for prefix in self.FORGET_PREFIXES:
            if lower.startswith(prefix):
                target = clean_text[len(prefix):].strip(" .?!\"'")
                cat = self.classify_category(target)
                return ExtractedMemory(
                    op_type=MemoryOperationType.FORGET,
                    category=cat,
                    target_query=target or "all",
                )

        # 3. Edit Triggers
        for prefix in self.EDIT_PREFIXES:
            if lower.startswith(prefix):
                rest = clean_text[len(prefix):].strip(" .?!\"'")
                cat = self.classify_category(clean_text)
                key = self.generate_semantic_key(clean_text, cat)
                content = clean_text
                # Privacy check
                is_sensitive, _ = MemoryPrivacyFilter.contains_sensitive_data(clean_text)
                if not is_sensitive:
                    return ExtractedMemory(
                        op_type=MemoryOperationType.EDIT,
                        key=key,
                        content=content,
                        category=cat,
                        importance=0.85,
                        confidence=1.0,
                    )

        # 4. Explicit Remember Triggers
        for prefix in self.EXPLICIT_REMEMBER_PREFIXES:
            if lower.startswith(prefix):
                statement = clean_text[len(prefix):].strip(" .?!\"'")
                if not statement:
                    continue

                # Privacy check
                is_sensitive, reason = MemoryPrivacyFilter.contains_sensitive_data(statement)
                if is_sensitive:
                    logger.warning(f"Explicit memory rejected by privacy filter: {reason}")
                    return ExtractedMemory(
                        op_type=MemoryOperationType.NONE,
                        content=reason,
                    )

                cat = self.classify_category(statement)
                key = self.generate_semantic_key(statement, cat)
                return ExtractedMemory(
                    op_type=MemoryOperationType.REMEMBER,
                    key=key,
                    content=statement,
                    category=cat,
                    importance=0.9,
                    confidence=1.0,
                )

        # 5. Inferred Candidate Triggers (high confidence statements)
        if lower.startswith("i prefer ") or lower.startswith("my main project is in "):
            statement = clean_text
            is_sensitive, _ = MemoryPrivacyFilter.contains_sensitive_data(statement)
            if not is_sensitive:
                cat = self.classify_category(statement)
                key = self.generate_semantic_key(statement, cat)
                return ExtractedMemory(
                    op_type=MemoryOperationType.INFERRED,
                    key=key,
                    content=statement,
                    category=cat,
                    importance=0.7,
                    confidence=0.8,
                    requires_confirmation=True,
                    confirmation_prompt=f"I noticed that '{statement}'. Would you like me to remember that?",
                )

        return ExtractedMemory(op_type=MemoryOperationType.NONE)
